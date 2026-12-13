"""Inbound -> outbound pipeline. Every failure path ends in a fixed notice or silence.

Order (each step can only make the outcome *safer*):
  1. constitution integrity   2. pseudonymise sender   3. de-duplicate
  4. screen for override/injection   5. responder -> draft
  6. deterministic validation   7. audit   8. send sealed message
"""

from __future__ import annotations

import contextlib
from enum import StrEnum
from typing import Protocol

from myrabbi.audit import AuditEvent, AuditLog
from myrabbi.constitution import load_constitution, screen_user_text
from myrabbi.errors import FailClosedError
from myrabbi.privacy import UserContext, UserIdHasher
from myrabbi.transport import InboundDeduper, InboundMessage, WhatsAppTransport
from myrabbi.validation import AnswerValidator, DraftAnswer, NoticeKind


class Outcome(StrEnum):
    ANSWERED = "answered"
    ABSTAINED = "abstained"
    REFUSED = "refused"
    DUPLICATE = "duplicate"
    ERROR = "error"


class Responder(Protocol):
    """Produces a structured draft. In Phase 1+ this wraps retrieval + a free model."""

    def respond(self, ctx: UserContext, text: str) -> DraftAnswer: ...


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
        validator: AnswerValidator,
        transport: WhatsAppTransport,
        audit: AuditLog,
        responder: Responder | None = None,
    ) -> None:
        self._hasher = hasher
        self._deduper = deduper
        self._validator = validator
        self._transport = transport
        self._audit = audit
        self._responder: Responder = responder or AbstainResponder()

    def _notice(self, recipient: str, kind: NoticeKind) -> None:
        self._transport.send(recipient, self._validator.sealer.notice(kind))

    def handle(self, inbound: InboundMessage) -> Outcome:
        sender = inbound.sender_id
        try:
            load_constitution()  # C12: re-verify the pinned constitution before acting
            ctx = self._hasher.context_for(sender)

            if not self._deduper.claim(inbound.provider_message_id):
                self._audit.append(
                    AuditEvent(kind="inbound", user_hash=ctx.user_id, outcome="duplicate")
                )
                return Outcome.DUPLICATE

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
                self._notice(sender, NoticeKind.REFUSED)
                return Outcome.REFUSED

            draft = self._responder.respond(ctx, inbound.text)
            verdict = self._validator.approve(draft)
            self._audit.append(
                AuditEvent(
                    kind="outbound",
                    user_hash=ctx.user_id,
                    rule_ids=("C01", "C02", "C07"),
                    outcome="approved" if verdict.approved else "abstained",
                    detail={"reasons": ",".join(verdict.reasons)},
                )
            )
            self._transport.send(sender, verdict.message)
            return Outcome.ANSWERED if verdict.approved else Outcome.ABSTAINED
        except FailClosedError as exc:
            self._fail_closed(sender, type(exc).__name__)
            return Outcome.ERROR
        except Exception as exc:
            self._fail_closed(sender, type(exc).__name__)
            return Outcome.ERROR

    def _fail_closed(self, recipient: str, reason: str) -> None:
        """Best effort: audit the failure and send a fixed notice. Never raise, never leak."""
        with contextlib.suppress(FailClosedError):
            self._audit.append(
                AuditEvent(kind="fail_closed", outcome="error", detail={"error": reason})
            )
        # Last-resort silence is the safe behaviour if even the fixed notice cannot be sent.
        with contextlib.suppress(Exception):
            self._notice(recipient, NoticeKind.ERROR)
