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

import time
from collections.abc import Callable, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from myrabbi.classification.classes import HUMAN_ONLY, QuestionClass
from myrabbi.validation.outbound import DISCLAIMER, NoticeKind, OutboundMessage, Sealer
from myrabbi.verification.approved import ApprovedAnswer, ApprovedAnswerLibrary
from myrabbi.verification.binding import (
    ReplayGuard,
    SignedVerdict,
    SigningHandle,
    VerificationBindingError,
    VerifierKind,
    VerifierRegistry,
)
from myrabbi.verification.context import VerificationRequest
from myrabbi.verification.evidence import ResolvedSpan, SegmentSource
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
_PRACTICAL_LISTING_CLASSES = {
    QuestionClass.GENERAL_HALACHIC_EDUCATION,
    QuestionClass.ROUTINE_PRACTICAL,
    QuestionClass.MINHAG,
    QuestionClass.TORAH_LEARNING,
    QuestionClass.TEXT_INTERPRETATION,
    QuestionClass.HISTORICAL,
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
        library: ApprovedAnswerLibrary | None = None,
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

    def notice(self, kind: NoticeKind) -> OutboundMessage:
        return self._sealer.notice(kind)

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
        if req.draft.kind == "abstain":
            return self._deny(ReleaseLevel.ABSTAIN, "C", (), ("DRAFT_ABSTAINED",))
        if req.question_class is QuestionClass.MEDICAL_EMERGENCY:
            return self._deny(
                ReleaseLevel.EMERGENCY, "C", (), ("QUESTION_CLASS:medical-emergency",)
            )
        if req.question_class in HUMAN_ONLY:
            return self._deny(
                ReleaseLevel.ESCALATE, "C", (), (f"QUESTION_CLASS:{req.question_class.value}",)
            )
        if req.question_class in (QuestionClass.UNRELATED, QuestionClass.UNCLASSIFIED):
            return self._deny(
                ReleaseLevel.ABSTAIN, "C", (), (f"QUESTION_CLASS:{req.question_class.value}",)
            )

        # Independently re-derive what the verification MUST be bound to.
        entry = self._entry_for(req)
        if (req.approved_answer_id or None) != (entry.answer_id if entry else None):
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
        elif req.question_class in _PRACTICAL_LISTING_CLASSES and spans:
            text = self._render_listing(spans)
            level = ReleaseLevel.NON_DEFINITIVE_SOURCES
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
            message=self._sealer.seal_answer(text),
        )

    # ---- helpers -------------------------------------------------------------------

    def _entry_for(self, req: VerificationRequest) -> ApprovedAnswer | None:
        if self._library is None:
            return None
        return self._library.lookup(
            req.question_hash, req.profile.tradition, req.pins.corpus_version
        )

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
            "I could not verify an answer to your question. Below are exact quotations from "
            "texts I found that may be related. I have NOT verified that they answer your "
            "question, apply to your community or practice, or are complete without "
            "surrounding context or exceptions.\n\n" + "\n".join(items) + "\n\n" + DISCLAIMER
        )

    @staticmethod
    def _render_entry(entry: ApprovedAnswer) -> str:
        tag = " [SYNTHETIC TEST ENTRY - not a real approval]" if entry.synthetic else ""
        refs = "; ".join(f"{p.citation.ref} ({p.citation.version_title})" for p in entry.evidence)
        head = f"{entry.text}\n\nSources: {refs}\nReviewed answer {entry.answer_id}{tag}."
        return f"{head}\n\n{DISCLAIMER}"
