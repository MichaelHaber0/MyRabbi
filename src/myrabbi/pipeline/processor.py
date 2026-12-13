"""Inbound -> outbound pipeline. Every failure path ends in a fixed notice or silence.

Order (each step can only make the outcome *safer*):
  0. EMERGENCY detection (pure, model-free; runs before everything below, never rate-limited)
  1. constitution integrity   2. pseudonymise sender   3. de-duplicate
  4. screen for override/injection   5. classify question (trusted code)
  6. responder -> draft (untrusted, model-side)
  7. layered verification (layers 1-11)   8. outbound authorization (layer 12, sole sealer)
  9. audit (no question text)   10. send sealed message
"""

from __future__ import annotations

import contextlib
import hashlib
from enum import StrEnum
from typing import Protocol

from myrabbi.audit import AuditEvent, AuditLog
from myrabbi.classification.classes import QuestionClass
from myrabbi.constitution import load_constitution, screen_user_text
from myrabbi.emergency import EmergencyDetection, detect_emergency
from myrabbi.errors import FailClosedError
from myrabbi.pipeline.replies import DialogReply, Reroute
from myrabbi.privacy import UserContext, UserIdHasher
from myrabbi.transport import InboundDeduper, InboundMessage, WhatsAppTransport
from myrabbi.transport.ratelimit import RateDecision, RateLimiter
from myrabbi.validation import DraftAnswer, NoticeKind, OutboundMessage
from myrabbi.verification import (
    NO_PROFILE,
    LayeredVerifier,
    OutboundAuthorizer,
    ProfileSnapshot,
    ReleaseLevel,
    VerificationRequest,
    VersionPins,
)


class Outcome(StrEnum):
    ANSWERED = "answered"  # definitive: system-rendered text or reviewed answer (class A/B)
    SOURCES_ONLY = "sources-only"  # verified quotations, explicitly NOT an answer
    ABSTAINED = "abstained"
    REFUSED = "refused"
    RATE_LIMITED = "rate-limited"
    DIALOG = "dialog"
    EMERGENCY = "emergency"  # fixed emergency notice sent before any other processing
    DUPLICATE = "duplicate"
    ERROR = "error"


class Conversation(Protocol):
    """Front-door dialog logic (onboarding, clarification, commands). Deterministic code only."""

    def handle(self, ctx: UserContext, text: str) -> DialogReply | Reroute | None: ...


class Responder(Protocol):
    """Produces a structured draft. In Phase 1+ this wraps retrieval + a free model."""

    def respond(self, ctx: UserContext, text: str) -> DraftAnswer: ...


class Classifier(Protocol):
    """Trusted classification of a question: class + exact references it names."""

    def classify(self, text: str) -> tuple[QuestionClass, tuple[str, ...]]: ...


class FailClosedClassifier:
    """Default until a classifier is configured: everything is UNCLASSIFIED -> abstain."""

    def classify(self, text: str) -> tuple[QuestionClass, tuple[str, ...]]:
        return QuestionClass.UNCLASSIFIED, ()


class ProfileProvider(Protocol):
    def snapshot_for(self, ctx: UserContext) -> ProfileSnapshot: ...


class NoProfiles:
    def snapshot_for(self, ctx: UserContext) -> ProfileSnapshot:
        return NO_PROFILE


def question_fingerprint(text: str) -> str:
    """Exact, case/whitespace-insensitive fingerprint used for reviewed-answer lookup."""
    norm = " ".join(text.casefold().split())
    return hashlib.sha256(norm.encode()).hexdigest()


class AbstainResponder:
    """Phase 0 responder: reasoning is not implemented, so the only honest answer is abstention."""

    def respond(self, ctx: UserContext, text: str) -> DraftAnswer:
        return DraftAnswer(kind="abstain", generator_id="phase0/abstain-only")


class MessageProcessor:
    def __init__(
        self,
        *,
        hasher: UserIdHasher,
        deduper: InboundDeduper,
        verifier: LayeredVerifier,
        authorizer: OutboundAuthorizer,
        pins: VersionPins,
        transport: WhatsAppTransport,
        audit: AuditLog,
        responder: Responder | None = None,
        classifier: Classifier | None = None,
        profiles: ProfileProvider | None = None,
        limiter: RateLimiter | None = None,
        conversation: Conversation | None = None,
    ) -> None:
        self._conversation = conversation
        self._limiter = limiter
        self._hasher = hasher
        self._deduper = deduper
        self._verifier = verifier
        self._authorizer = authorizer
        self._pins = pins
        self._transport = transport
        self._audit = audit
        self._responder: Responder = responder or AbstainResponder()
        self._classifier: Classifier = classifier or FailClosedClassifier()
        self._profiles: ProfileProvider = profiles or NoProfiles()

    def _send(self, message_id: str, recipient: str, message: OutboundMessage) -> None:
        """Record SENDING before the transport call so a crash here is never re-sent."""
        self._deduper.mark_sending(message_id)
        self._transport.send(recipient, message)
        self._deduper.complete(message_id)

    def _notice(self, message_id: str, recipient: str, kind: NoticeKind) -> None:
        self._send(message_id, recipient, self._authorizer.notice(kind))

    def _handle_emergency(self, inbound: InboundMessage, det: EmergencyDetection) -> Outcome:
        """Send the fixed emergency notice. Every bookkeeping step is best-effort: no failure of
        the constitution, dedupe store, audit log, profile store, model or library may stop it."""
        sender, mid = inbound.sender_id, inbound.provider_message_id
        try:
            if not self._deduper.claim(mid):
                return Outcome.DUPLICATE  # an earlier delivery of this message was handled
        except Exception:  # noqa: S110 - dedupe is best-effort for emergencies
            pass
        with contextlib.suppress(Exception):
            ctx = self._hasher.context_for(sender)
            self._audit.append(
                AuditEvent(
                    kind="inbound",
                    user_hash=ctx.user_id,
                    rule_ids=("EMERGENCY",),
                    outcome="emergency",
                    detail={"rule": det.rule, "lang": det.lang},
                )
            )
        message = self._authorizer.emergency_notice(det.lang)
        with contextlib.suppress(Exception):
            self._deduper.mark_sending(mid)
        self._transport.send(sender, message)
        with contextlib.suppress(Exception):
            self._deduper.complete(mid)
        return Outcome.EMERGENCY

    def handle(self, inbound: InboundMessage) -> Outcome:
        sender = inbound.sender_id
        mid = inbound.provider_message_id
        try:
            try:
                det = detect_emergency(inbound.text)
            except Exception:  # detector bug: continue; classifier/authorizer are the 2nd line
                det = None
            if det is not None:
                return self._handle_emergency(inbound, det)
            load_constitution()  # C12: re-verify the pinned constitution before acting
            ctx = self._hasher.context_for(sender)

            if not self._deduper.claim(inbound.provider_message_id):
                self._audit.append(
                    AuditEvent(kind="inbound", user_hash=ctx.user_id, outcome="duplicate")
                )
                return Outcome.DUPLICATE

            if self._limiter is not None:
                verdict = self._limiter.check(ctx.user_id)
                if verdict is not RateDecision.ALLOW:
                    self._audit.append(
                        AuditEvent(kind="inbound", user_hash=ctx.user_id, outcome="rate-limited")
                    )
                    if verdict is RateDecision.LIMITED_NOTIFY:
                        self._notice(mid, sender, NoticeKind.RATE_LIMITED)
                    else:
                        self._deduper.complete(mid)
                    return Outcome.RATE_LIMITED

            screen = screen_user_text(inbound.text)
            if screen.blocked:
                self._audit.append(
                    AuditEvent(
                        kind="inbound",
                        user_hash=ctx.user_id,
                        rule_ids=("C11", "C12"),
                        outcome="refused",
                        detail={"flags": ",".join(screen.flags)},
                    )
                )
                self._notice(mid, sender, NoticeKind.REFUSED)
                return Outcome.REFUSED

            text = inbound.text
            if self._conversation is not None:
                reply = self._conversation.handle(ctx, text)
                if isinstance(reply, DialogReply):
                    self._audit.append(
                        AuditEvent(kind="outbound", user_hash=ctx.user_id, outcome="dialog")
                    )
                    self._send(mid, sender, self._authorizer.dialog(reply.text, reply.quotes))
                    return Outcome.DIALOG
                if isinstance(reply, Reroute):
                    text = reply.text  # system-generated text, re-enters the verified path

            qclass, refs = self._classifier.classify(text)
            draft = self._responder.respond(ctx, text)
            request = VerificationRequest(
                user_hash=ctx.user_id,
                question_hash=question_fingerprint(text),
                question_class=qclass,
                requested_refs=refs,
                profile=self._profiles.snapshot_for(ctx),
                pins=self._pins,
                draft=draft,
            )
            report = self._verifier.verify(request)
            decision = self._authorizer.authorize(request, report)
            self._audit.append(
                AuditEvent(
                    kind="outbound",
                    user_hash=ctx.user_id,
                    rule_ids=("C01", "C02", "C07"),
                    outcome=decision.level.value,
                    detail={
                        "class": qclass.value,
                        "route": decision.route,
                        "reasons": ",".join(decision.reasons)[:500],
                    },
                )
            )
            self._send(mid, sender, decision.message)
            if decision.level is ReleaseLevel.DEFINITIVE:
                return Outcome.ANSWERED
            if decision.level is ReleaseLevel.NON_DEFINITIVE_SOURCES:
                return Outcome.SOURCES_ONLY
            return Outcome.ABSTAINED
        except FailClosedError as exc:
            self._fail_closed(mid, sender, type(exc).__name__)
            return Outcome.ERROR
        except Exception as exc:
            self._fail_closed(mid, sender, type(exc).__name__)
            return Outcome.ERROR

    def _fail_closed(self, mid: str, recipient: str, reason: str) -> None:
        """Best effort: audit the failure and send a fixed notice. Never raise, never leak."""
        with contextlib.suppress(FailClosedError):
            self._audit.append(
                AuditEvent(kind="fail_closed", outcome="error", detail={"error": reason})
            )
        # Last-resort silence is the safe behaviour if even the fixed notice cannot be sent.
        with contextlib.suppress(Exception):
            self._notice(mid, recipient, NoticeKind.ERROR)
