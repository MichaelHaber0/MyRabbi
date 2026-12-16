"""Layer 12: the isolated outbound authorization boundary.

``OutboundAuthorizer`` is the ONLY object that holds the ``Sealer``. It does not trust the
verifier's report beyond its signed verdicts: it recomputes the expected binding from the
request and from its own re-resolution of the evidence, checks every MAC against the
trusted registry, consumes the single-use nonce, decides the release level and *renders
the outgoing text itself* from verified spans (or a reviewed entry). Model prose is never
sent. A reasoning component given a verifier/orchestrator has no path to a sealed message.

Release levels:
  DEFINITIVE            every layer 1-11 PASS or rule-justified NOT_APPLICABLE
                        (class A: system-rendered whole-segment text of the requested
                        reference; class B: reviewed answer)
  NON_DEFINITIVE_SOURCES layers 1-3 PASS, nothing FAILED: verified quotations are shown
                        under an honest "not verified to answer your question" label
  ABSTAIN               anything else (the fixed notice is sent)
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterable, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from myrabbi.classification.classes import HUMAN_ONLY, QuestionClass
from myrabbi.reviewed import LookupOutcome, LookupStatus, ReviewedAnswer, ReviewedAnswerLibrary
from myrabbi.validation.answer import has_authority_claim
from myrabbi.validation.dialog import (
    DIALOG_ALLOWED,
    TEMPLATES,
    DialogCategory,
    DialogError,
    DialogReply,
    Slot,
    render,
)
from myrabbi.validation.outbound import DISCLAIMER, NoticeKind, OutboundMessage, Sealer
from myrabbi.verification.binding import (
    ReplayGuard,
    SignedVerdict,
    SigningHandle,
    VerificationBindingError,
    VerifierKind,
    VerifierRegistry,
)
from myrabbi.verification.context import VerificationRequest
from myrabbi.verification.evidence import ResolvedSpan, SegmentSource, resolve
from myrabbi.verification.layers import (
    CHECKED_LAYERS,
    FOUNDATION_LAYERS,
    Layer,
    LayerVerdict,
    Status,
    verdict,
)
from myrabbi.verification.verifier import (
    VerificationReport,
    claims_for,
    expected_binding,
    resolve_all,
)

AUTHORIZER_ID = "det/L12-outbound-authorizer@1"
# Research listings ("here are texts that may be related") are shown ONLY for study-type
# questions. For practical/minhag questions a pile of verified-but-possibly-misleading
# quotations is worse than a clear escalation (Phase 2, 3E), so those never get a listing.
_RESEARCH_LISTING_CLASSES = {
    QuestionClass.GENERAL_HALACHIC_EDUCATION,
    QuestionClass.TORAH_LEARNING,
    QuestionClass.TEXT_INTERPRETATION,
    QuestionClass.HISTORICAL,
}
_PRACTICAL_NO_LISTING = {QuestionClass.ROUTINE_PRACTICAL, QuestionClass.MINHAG}
_REVIEWED_ESCALATE = {
    LookupStatus.CONFLICT,
    LookupStatus.NOT_APPLICABLE,
    LookupStatus.INELIGIBLE,
}


class ReleaseLevel(StrEnum):
    DEFINITIVE = "definitive"
    NON_DEFINITIVE_SOURCES = "non-definitive-sources"
    ABSTAIN = "abstain"
    ESCALATE = "escalate"
    EMERGENCY = "emergency"


class ReleaseDecision(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    level: ReleaseLevel
    route: str
    verdicts: tuple[LayerVerdict, ...]
    reasons: tuple[str, ...]
    message: OutboundMessage

    @property
    def released_text(self) -> bool:
        return self.message.kind == "answer"


def _worst_reasons(vs: Sequence[LayerVerdict]) -> tuple[str, ...]:
    return tuple(
        f"L{int(v.layer):02d}:{v.status.value}:{v.reason_code}" for v in vs if not v.passes
    )


class OutboundAuthorizer:
    def __init__(
        self,
        *,
        sealer: Sealer,
        registry: VerifierRegistry,
        replay_guard: ReplayGuard,
        source: SegmentSource,
        library: ReviewedAnswerLibrary | None = None,
        handle: SigningHandle,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if handle.verifier_id != AUTHORIZER_ID:
            raise ValueError("authorizer handle must be the layer-12 identity")
        self._sealer = sealer
        self._registry = registry
        self._replay = replay_guard
        self._source = source
        self._library = library
        self._handle = handle
        self._clock = clock
        self._prompts: frozenset[str] = frozenset()

    def notice(self, kind: NoticeKind) -> OutboundMessage:
        return self._sealer.notice(kind)

    def emergency_notice(self, lang: str) -> OutboundMessage:
        return self._sealer.emergency_notice(lang)

    def register_prompts(self, prompts: Iterable[str]) -> None:
        """Register clarifying questions the conversation may ask (code-defined fact needs,
        later rabbi-reviewed). A PROMPT slot is refused unless it is exactly one of these."""
        self._prompts = self._prompts | frozenset(prompts)

    def dialog(self, reply: DialogReply, *, recipient: str = "") -> OutboundMessage:
        """Seal a TYPED conversation reply (Phase 3). The text is rendered HERE from the trusted
        template registry; the caller supplies only a template id, bounded slot values and the
        quotations to verify. There is no way to submit free text, and the categories that carry
        religious substance (explanations, reviewed answers, emergency notices) cannot be sealed
        through this method at all.

        ``recipient`` (the user's pseudonymous id) binds the sealed text to that user so it cannot
        be delivered to anyone else (B-028 item 1); the conversation pipeline always passes it.
        """
        if not isinstance(reply, DialogReply):
            raise VerificationBindingError("dialog accepts only a typed DialogReply")
        tmpl = TEMPLATES.get(reply.template)
        if tmpl is None:
            raise VerificationBindingError(f"unknown dialog template {reply.template!r}")
        if tmpl.category not in DIALOG_ALLOWED:
            raise VerificationBindingError(
                f"dialog category {tmpl.category.value!r} cannot be sealed through dialog()"
            )
        wants_quote = any(k is Slot.QUOTE for k in tmpl.slots.values())
        if wants_quote != (tmpl.category is DialogCategory.QUOTATION):
            raise VerificationBindingError("only quotation templates may carry a quote")
        if wants_quote and len(reply.quotes) != 1:
            raise VerificationBindingError("a quotation template needs exactly one verified quote")
        if not wants_quote and reply.quotes:
            raise VerificationBindingError("this template cannot carry a quotation")
        quote: str | None = None
        for c in reply.quotes:
            res = resolve(self._source, c)
            if res.span is None:
                raise VerificationBindingError(f"dialog quote failed verification: {res.failure}")
            quote = c.quote
        try:
            text = render(reply.template, reply.params, quote=quote, trusted_prompts=self._prompts)
        except DialogError as exc:
            raise VerificationBindingError(f"dialog reply rejected: {exc}") from exc
        if not text.strip() or len(text) > 3500:
            raise VerificationBindingError("dialog text empty or too long")
        if has_authority_claim(re.sub(r"“[^”]*”", "", text)):
            raise VerificationBindingError("dialog text claims rabbinic authority")
        return self._sealer.dialog(text, recipient=recipient, purpose=f"dialog:{reply.template}")

    # ---- decision ---------------------------------------------------------------

    def authorize(
        self,
        req: VerificationRequest,
        report: VerificationReport,
        advisories: Sequence[SignedVerdict] = (),
    ) -> ReleaseDecision:
        try:
            return self._authorize(req, report, advisories)
        except VerificationBindingError as exc:
            return self._deny(ReleaseLevel.ABSTAIN, report.route, (), (f"L12:BINDING:{exc}",))
        except Exception as exc:  # fail closed on any bug
            return self._deny(
                ReleaseLevel.ABSTAIN, report.route, (), (f"L12:ERROR:{type(exc).__name__}",)
            )

    def _deny(
        self,
        level: ReleaseLevel,
        route: str,
        verdicts: tuple[LayerVerdict, ...],
        reasons: tuple[str, ...],
    ) -> ReleaseDecision:
        kind = {
            ReleaseLevel.ESCALATE: NoticeKind.ESCALATE,
            ReleaseLevel.EMERGENCY: NoticeKind.EMERGENCY,
        }.get(level, NoticeKind.ABSTAIN)
        return ReleaseDecision(
            level=level,
            route=route,
            verdicts=verdicts,
            reasons=reasons,
            message=self._sealer.notice(kind),
        )

    def _authorize(
        self,
        req: VerificationRequest,
        report: VerificationReport,
        advisories: Sequence[SignedVerdict],
    ) -> ReleaseDecision:
        # An emergency outranks EVERYTHING, including an abstaining draft (Phase 3): the model's
        # decision to abstain must never turn emergency guidance into a generic abstention.
        if req.question_class is QuestionClass.MEDICAL_EMERGENCY:
            return self._deny(
                ReleaseLevel.EMERGENCY, "C", (), ("QUESTION_CLASS:medical-emergency",)
            )
        if req.draft.kind == "abstain":
            return self._deny(ReleaseLevel.ABSTAIN, "C", (), ("DRAFT_ABSTAINED",))
        if req.question_class in HUMAN_ONLY:
            return self._deny(
                ReleaseLevel.ESCALATE, "C", (), (f"QUESTION_CLASS:{req.question_class.value}",)
            )
        if req.question_class in (QuestionClass.UNRELATED, QuestionClass.UNCLASSIFIED):
            return self._deny(
                ReleaseLevel.ABSTAIN, "C", (), (f"QUESTION_CLASS:{req.question_class.value}",)
            )

        # Independently re-derive what the verification MUST be bound to.
        outcome = self._outcome_for(req)
        if outcome is not None and outcome.status in _REVIEWED_ESCALATE:
            # A reviewed answer exists for this question but it does not apply to this user
            # (conflict / revoked / out of scope): never fall back to listing or paraphrase.
            return self._deny(
                ReleaseLevel.ESCALATE,
                "C",
                (),
                (f"REVIEWED:{outcome.status.value}", *outcome.reasons[:6]),
            )
        if outcome is not None and outcome.status is LookupStatus.NEEDS_INFO:
            return self._deny(
                ReleaseLevel.ABSTAIN,
                "C",
                (),
                ("REVIEWED:needs-info", *(f"NEEDS:{n}" for n in outcome.needs[:6])),
            )
        entry = outcome.entry if outcome and outcome.status is LookupStatus.MATCH else None
        # The reviewed entry is ALWAYS taken from the trusted lookup; a request may not claim a
        # different one (it may also simply omit the claim - the pipeline never supplies it).
        if req.approved_answer_id is not None and req.approved_answer_id != (
            entry.answer_id if entry else None
        ):
            raise VerificationBindingError("approved-answer claim does not match trusted lookup")
        claims = claims_for(req, entry)
        resolved = resolve_all(self._source, claims)
        binding_req = (
            req if entry is None else req.model_copy(update={"approved_answer_id": entry.answer_id})
        )
        want = expected_binding(
            binding_req,
            resolved,
            nonce=report.binding.nonce,
            issued_at=report.binding.issued_at,
            ttl_seconds=report.binding.ttl_seconds,
        )
        if (
            not want.same_subject_as(report.binding)
            or want.binding_digest() != report.binding.binding_digest()
        ):
            raise VerificationBindingError(
                "report binding does not match this answer/user/profile/versions"
            )
        now = self._clock()
        if (
            now > report.binding.issued_at + report.binding.ttl_seconds
            or now < report.binding.issued_at - 5
        ):
            raise VerificationBindingError("verification record expired or from the future")

        bd = report.binding.binding_digest()
        by_layer: dict[Layer, LayerVerdict] = {}
        for sv in report.signed:
            v = self._registry.check(sv, bd)
            kind = self._registry.kind_of(v.verifier_id)
            if kind is VerifierKind.MODEL:
                raise VerificationBindingError("a model verifier cannot supply a layer verdict")
            if v.layer in by_layer:
                raise VerificationBindingError(f"duplicate verdict for layer {v.layer.name}")
            by_layer[v.layer] = v
        missing = [lyr for lyr in CHECKED_LAYERS if lyr not in by_layer]
        if missing:
            raise VerificationBindingError(
                f"missing verdicts for layers {[m.name for m in missing]}"
            )

        # Advisory model verdicts may only make things stricter.
        advisory_fail: list[str] = []
        advisory_unknown: list[str] = []
        for sv in advisories:
            v = self._registry.check(sv, bd)
            if self._registry.kind_of(v.verifier_id) is not VerifierKind.MODEL:
                raise VerificationBindingError("advisory must come from an enrolled model verifier")
            if v.verifier_id == report.binding.generator_id:
                raise VerificationBindingError("self-verification is not accepted")
            tag = f"ADVISORY:{v.verifier_id}:{v.status.value}:{v.reason_code}"
            if v.status is Status.FAIL:
                advisory_fail.append(tag)
            elif v.status is Status.UNKNOWN:
                advisory_unknown.append(tag)

        if not self._replay.consume(report.binding.nonce):
            raise VerificationBindingError("verification record already used (replay)")

        ordered = tuple(by_layer[lyr] for lyr in CHECKED_LAYERS)
        failed = [v for v in ordered if v.status is Status.FAIL]
        unknown = [v for v in ordered if v.status is Status.UNKNOWN]
        foundation_bad = [v for v in ordered if v.layer in FOUNDATION_LAYERS and not v.passes]
        reasons = _worst_reasons(ordered) + tuple(advisory_fail) + tuple(advisory_unknown)

        if failed or foundation_bad or advisory_fail:
            return self._deny(ReleaseLevel.ABSTAIN, report.route, ordered, reasons)

        definitive = (
            not unknown and not advisory_unknown and (entry is not None or report.route == "A")
        )
        spans = [r.span for per in resolved for r in per if r.span]
        if definitive:
            text = self._render_entry(entry) if entry else self._render_extractive(spans)
            level = ReleaseLevel.DEFINITIVE
        elif req.question_class in _RESEARCH_LISTING_CLASSES and spans:
            text = self._render_listing(spans)
            level = ReleaseLevel.NON_DEFINITIVE_SOURCES
        elif req.question_class in _PRACTICAL_NO_LISTING:
            return self._deny(
                ReleaseLevel.ESCALATE,
                report.route,
                ordered,
                ("NO_REVIEWED_ANSWER_FOR_PRACTICAL_QUESTION", *reasons),
            )
        else:
            return self._deny(ReleaseLevel.ABSTAIN, report.route, ordered, reasons)

        l12 = verdict(
            Layer.OUTBOUND_AUTHORIZATION, Status.PASS, f"RELEASED_{level.name}", AUTHORIZER_ID
        )
        self._handle.sign(l12, report.binding)  # signed record of the decision (audit use)
        return ReleaseDecision(
            level=level,
            route=report.route,
            verdicts=(*ordered, l12),
            reasons=reasons,
            message=self._sealer.seal_answer(
                text, recipient=req.user_hash, purpose=f"release:{level.value}"
            ),
        )

    # ---- helpers -------------------------------------------------------------------

    def _outcome_for(self, req: VerificationRequest) -> LookupOutcome | None:
        if self._library is None:
            return None
        out = self._library.resolve(
            req.question_hash,
            req.profile,
            corpus_version=req.pins.corpus_version,
            policy_version=req.pins.authority_policy_version,
        )
        return None if out.status is LookupStatus.NO_ENTRY else out

    @staticmethod
    def _render_extractive(spans: list[ResolvedSpan]) -> str:
        blocks = [f"{s.ref} — {s.version_title} ({s.license}):\n“{s.text}”" for s in spans]
        return (
            "\n\n".join(blocks)
            + "\n\nThis is the text of the reference you asked for, quoted exactly from the "
            "stored edition. It is not a ruling, an interpretation, or an answer to a "
            "practical question.\n\n" + DISCLAIMER
        )

    @staticmethod
    def _render_listing(spans: list[ResolvedSpan]) -> str:
        items = [f"• {s.ref} ({s.version_title}, {s.license}): “{s.text}”" for s in spans]
        return (
            "RESEARCH RESULTS - NOT GUIDANCE. I could not verify an answer to your question. "
            "Below are exact quotations from texts I found that may be related. "
            "I have NOT verified that they answer your "
            "question, apply to your community or practice, or are complete without "
            "surrounding context or exceptions.\n\n" + "\n".join(items) + "\n\n" + DISCLAIMER
        )

    @staticmethod
    def _render_entry(entry: ReviewedAnswer) -> str:
        tag = " [SYNTHETIC TEST ENTRY - not a real approval]" if entry.synthetic else ""
        refs = "; ".join(f"{p.citation.ref} ({p.citation.version_title})" for p in entry.evidence)
        head = (
            f"{entry.text}\n\nSources: {refs}\n"
            f"Reviewed answer {entry.answer_id} (version {entry.version}, reviewed "
            f"{entry.review_date}){tag}. It applies to the practice and circumstances you "
            "declared; if any of them change, please ask again."
        )
        return f"{head}\n\n{DISCLAIMER}"
