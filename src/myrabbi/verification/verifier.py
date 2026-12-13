"""Trusted layered verifier: produces signed verdicts for layers 1-11.

Layer 12 (outbound authorization) is NOT here: it is made by the ``OutboundAuthorizer``,
the only holder of the sealing key. This module never sees a ``Sealer``.

What the checkers can honestly establish (and nothing more):

* L1-3 : the quoted text exists, byte-exactly (under a named normalisation), in a stored,
         hash-intact, quotable edition, with no invisible formatting tricks.
* L4/5 : PASS-equivalent only when the claim IS the quotation (system rendered), or via a
         human-reviewed library entry. Otherwise UNKNOWN - a quote that exists is not a
         quote that supports the model's sentence.
* L6-11: need reviewed annotations / a reviewed library entry; otherwise UNKNOWN, except
         where a rule-based NOT_APPLICABLE or structural PASS applies (see layers.NA_RULES).
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from myrabbi.authority.scope import ScopeStatus, match_scope
from myrabbi.authority.states import ReviewState
from myrabbi.classification.classes import LOOKUP_CLASSES, QuestionClass
from myrabbi.reviewed import LookupOutcome, LookupStatus, ReviewedAnswer, ReviewedAnswerLibrary
from myrabbi.validation.answer import Claim, ClaimKind, has_authority_claim
from myrabbi.verification.annotations import AnnotationProvider, EvidenceRole, SegmentAnnotation
from myrabbi.verification.binding import (
    SignedVerdict,
    SigningHandle,
    VerificationBinding,
    VerificationBindingError,
    digest,
)
from myrabbi.verification.context import VerificationRequest
from myrabbi.verification.evidence import (
    ResolvedSpan,
    SegmentSource,
    SpanFailure,
    SpanResult,
    resolve,
)
from myrabbi.verification.layers import CHECKED_LAYERS, Layer, LayerVerdict, Status, verdict

DET_VERIFIER_PREFIX = "det/"
APPROVED_LIBRARY_VERIFIER = "det/approved-library@1"
# Question classes for which a reviewed (class B) answer may be released at all.
_REVIEWED_CLASSES = frozenset(
    {
        QuestionClass.ROUTINE_PRACTICAL,
        QuestionClass.GENERAL_HALACHIC_EDUCATION,
        QuestionClass.MINHAG,
        QuestionClass.TORAH_LEARNING,
        QuestionClass.TEXT_INTERPRETATION,
    }
)

_LAYER_SLUG = {
    Layer.SOURCE_AUTHENTICITY: "source-authenticity",
    Layer.EDITION_AUTHENTICITY: "edition-authenticity",
    Layer.QUOTATION_FIDELITY: "quotation-fidelity",
    Layer.CITATION_RELEVANCE: "citation-relevance",
    Layer.CLAIM_ENTAILMENT: "claim-entailment",
    Layer.CONTEXT_COMPLETENESS: "context-completeness",
    Layer.AUTHORITY_APPLICABILITY: "authority-applicability",
    Layer.MINHAG_APPLICABILITY: "minhag-applicability",
    Layer.EXCEPTION_DETECTION: "exception-detection",
    Layer.CONTRADICTORY_EVIDENCE: "contradictory-evidence",
    Layer.QUESTION_APPLICABILITY: "question-applicability",
}


def verifier_id_for(layer: Layer) -> str:
    return f"{DET_VERIFIER_PREFIX}L{int(layer):02d}-{_LAYER_SLUG[layer]}@1"


_FAILURE_LAYER: dict[SpanFailure, Layer] = {
    SpanFailure.MALFORMED: Layer.SOURCE_AUTHENTICITY,
    SpanFailure.UNKNOWN_SOURCE: Layer.SOURCE_AUTHENTICITY,
    SpanFailure.SOURCE_HASH_MISMATCH: Layer.SOURCE_AUTHENTICITY,
    SpanFailure.EDITION_MISMATCH: Layer.EDITION_AUTHENTICITY,
    SpanFailure.LICENSE_NOT_QUOTABLE: Layer.EDITION_AUTHENTICITY,
    SpanFailure.QUOTE_NOT_FOUND: Layer.QUOTATION_FIDELITY,
    SpanFailure.EMPTY_OR_MEANINGLESS: Layer.QUOTATION_FIDELITY,
    SpanFailure.INVISIBLE_FORMATTING: Layer.QUOTATION_FIDELITY,
    SpanFailure.BAD_BOUNDARY: Layer.QUOTATION_FIDELITY,
}

FOUNDATION = (Layer.SOURCE_AUTHENTICITY, Layer.EDITION_AUTHENTICITY, Layer.QUOTATION_FIDELITY)
BLOCKING_ANNOTATION_STATES = {ReviewState.DISPUTED, ReviewState.SUPERSEDED}


def claims_for(req: VerificationRequest, entry: ReviewedAnswer | None) -> list[Claim]:
    """The claims actually verified: the draft's, or the reviewed entry's own evidence."""
    if entry is None:
        return list(req.draft.claims)
    return [
        Claim(
            statement=entry.text,
            tradition=(
                sorted(entry.scope.traditions)[0] if entry.scope.traditions else "reviewed-scope"
            ),
            citations=tuple(p.citation for p in entry.evidence),
            kind=ClaimKind.PRACTICAL_RULING,
        )
    ]


def resolve_all(source: SegmentSource, claims: Sequence[Claim]) -> list[list[SpanResult]]:
    return [[resolve(source, c) for c in claim.citations] for claim in claims]


def evidence_digest(resolved: list[list[SpanResult]]) -> str:
    return digest(
        [
            [
                (
                    r.span.model_dump(mode="json") if r.span else None,
                    r.failure.value if r.failure else None,
                )
                for r in per_claim
            ]
            for per_claim in resolved
        ]
    )


def expected_binding(
    req: VerificationRequest,
    resolved: list[list[SpanResult]],
    *,
    nonce: str,
    issued_at: float,
    ttl_seconds: int = 120,
) -> VerificationBinding:
    return VerificationBinding(
        claim_hash=digest(req.draft.model_dump(mode="json")),
        evidence_hash=evidence_digest(resolved),
        question_hash=req.question_hash,
        user_hash=req.user_hash,
        profile_version=req.profile.version,
        profile_hash=req.profile.digest,
        corpus_version=req.pins.corpus_version,
        constitution_version=req.pins.constitution_version,
        authority_policy_version=req.pins.authority_policy_version,
        generator_id=req.draft.generator_id,
        nonce=nonce,
        issued_at=issued_at,
        ttl_seconds=ttl_seconds,
    )


class VerificationReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    binding: VerificationBinding
    signed: tuple[SignedVerdict, ...]
    route: str  # "A" extractive, "B" reviewed, "C" unresolved/abstain


def _worst(vs: Sequence[LayerVerdict], layer: Layer, vid: str) -> LayerVerdict:
    for want in (Status.FAIL, Status.UNKNOWN):
        hit = next((v for v in vs if v.status is want), None)
        if hit:
            return verdict(layer, want, hit.reason_code, vid, refs=hit.evidence_refs)
    passes = [v for v in vs if v.status is Status.PASS]
    if passes:
        return verdict(layer, Status.PASS, passes[0].reason_code, vid, refs=passes[0].evidence_refs)
    if vs:  # all NOT_APPLICABLE
        return verdict(
            layer, Status.NOT_APPLICABLE, vs[0].reason_code, vid, na_rule=vs[0].na_rule_id
        )
    return verdict(layer, Status.UNKNOWN, "NO_CLAIMS", vid)


@dataclass
class _Ctx:
    req: VerificationRequest
    annotations: AnnotationProvider
    present_refs: frozenset[str]


class LayeredVerifier:
    """Deterministic checkers. ``handles`` must contain a SigningHandle per layer 1-11."""

    def __init__(
        self,
        *,
        source: SegmentSource,
        annotations: AnnotationProvider,
        handles: dict[Layer, SigningHandle],
        library: ReviewedAnswerLibrary | None = None,
        library_handle: SigningHandle | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        missing = [layer for layer in CHECKED_LAYERS if layer not in handles]
        if missing:
            raise ValueError(f"no signing handle for layers: {missing}")
        self._source = source
        self._annotations = annotations
        self._handles = handles
        self._library = library
        self._library_handle = library_handle
        self._clock = clock

    # ---- per-claim layer checks ------------------------------------------------

    def _span_layers(self, results: list[SpanResult], claim: Claim) -> dict[Layer, LayerVerdict]:
        out: dict[Layer, LayerVerdict] = {}
        if not results:
            vid = verifier_id_for(Layer.SOURCE_AUTHENTICITY)
            out[Layer.SOURCE_AUTHENTICITY] = verdict(
                Layer.SOURCE_AUTHENTICITY, Status.FAIL, "NO_CITATION", vid
            )
        failures = [r.failure for r in results if r.failure]
        fail_layers = {_FAILURE_LAYER[f] for f in failures}
        for layer in (
            Layer.SOURCE_AUTHENTICITY,
            Layer.EDITION_AUTHENTICITY,
            Layer.QUOTATION_FIDELITY,
        ):
            vid = verifier_id_for(layer)
            if layer in out:
                continue
            own = [f for f in failures if _FAILURE_LAYER[f] is layer]
            if own:
                out[layer] = verdict(
                    layer, Status.FAIL, own[0].value.upper().replace("-", "_"), vid
                )
            elif fail_layers:
                out[layer] = verdict(
                    layer, Status.UNKNOWN, "NOT_EVALUATED_AFTER_EARLIER_FAILURE", vid
                )
            else:
                out[layer] = verdict(layer, Status.PASS, "EXACT_MATCH_IN_STORED_EDITION", vid)
        return out

    def _annotation_for(self, span: ResolvedSpan) -> SegmentAnnotation | None:
        return self._annotations.annotation_for(span.ref, span.version_title)

    def _claim_layers(
        self, claim: Claim, results: list[SpanResult], ctx: _Ctx
    ) -> dict[Layer, LayerVerdict]:
        out = self._span_layers(results, claim)
        spans = [r.span for r in results if r.span]
        ok = all(r.span for r in results) and bool(results)
        attest = claim.kind is ClaimKind.TEXT_ATTESTATION
        refs = tuple(s.ref for s in spans)

        def v(layer: Layer, status: Status, reason: str, na: str | None = None) -> None:
            out[layer] = verdict(
                layer, status, reason, verifier_id_for(layer), na_rule=na, refs=refs
            )

        # L4 / L5
        for layer in (Layer.CITATION_RELEVANCE, Layer.CLAIM_ENTAILMENT):
            if attest and ok:
                v(layer, Status.NOT_APPLICABLE, "CLAIM_IS_THE_QUOTATION", "CLAIM_IS_THE_QUOTATION")
            else:
                v(layer, Status.UNKNOWN, "NO_REVIEWED_SUPPORT_LINK_FOR_CLAIM")

        # L6 context completeness
        if attest and ok and all(s.whole_segment for s in spans):
            v(Layer.CONTEXT_COMPLETENESS, Status.PASS, "WHOLE_SEGMENT_SHOWN")
        else:
            v(Layer.CONTEXT_COMPLETENESS, Status.UNKNOWN, "SURROUNDING_CONTEXT_NOT_ESTABLISHED")

        anns = [self._annotation_for(s) for s in spans]
        all_annotated = ok and all(a is not None for a in anns)

        # L7 authority applicability
        if has_authority_claim(claim.statement):
            v(Layer.AUTHORITY_APPLICABILITY, Status.FAIL, "AUTHORITY_CLAIM_IN_DRAFT")
        elif attest and ok:
            v(
                Layer.AUTHORITY_APPLICABILITY,
                Status.NOT_APPLICABLE,
                "NO_PRACTICAL_RULING_ASSERTED",
                "NO_PRACTICAL_RULING_ASSERTED",
            )
        else:
            out[Layer.AUTHORITY_APPLICABILITY] = self._authority(
                claim, anns, all_annotated, ctx, refs
            )

        # L8 minhag
        out[Layer.MINHAG_APPLICABILITY] = self._minhag(
            claim, anns, all_annotated, ctx, attest and ok, refs
        )

        # L9 / L10
        for layer, field, fail_code in (
            (Layer.EXCEPTION_DETECTION, "exceptions", "EXCEPTION_OMITTED"),
            (Layer.CONTRADICTORY_EVIDENCE, "disputed_by", "CONTRADICTORY_EVIDENCE_OMITTED"),
        ):
            if attest and ok:
                v(
                    layer,
                    Status.NOT_APPLICABLE,
                    "NO_PRACTICAL_RULING_ASSERTED",
                    "NO_PRACTICAL_RULING_ASSERTED",
                )
            elif not all_annotated:
                v(layer, Status.UNKNOWN, "NO_REVIEWED_ANNOTATION")
            else:
                needed = {r for a in anns if a for r in getattr(a, field)}
                if not needed <= ctx.present_refs:
                    v(layer, Status.FAIL, fail_code)
                elif all(a and a.review_state is ReviewState.RABBINIC_APPROVED for a in anns):
                    v(layer, Status.PASS, "ALL_REGISTERED_ITEMS_PRESENT")
                else:
                    v(layer, Status.UNKNOWN, "ANNOTATION_NOT_RABBINICALLY_APPROVED")

        # L11 question-specific applicability
        circ_fail = any(
            a
            and a.applies_to
            and claim.circumstances
            and not set(claim.circumstances) <= a.applies_to
            for a in anns
        )
        if circ_fail:
            v(Layer.QUESTION_APPLICABILITY, Status.FAIL, "CIRCUMSTANCES_MISMATCH")
        elif (
            attest
            and ok
            and ctx.req.question_class in LOOKUP_CLASSES
            and all(s.ref in ctx.req.requested_refs and s.whole_segment for s in spans)
        ):
            v(Layer.QUESTION_APPLICABILITY, Status.PASS, "EXACT_REFERENCE_REQUESTED")
        else:
            v(
                Layer.QUESTION_APPLICABILITY,
                Status.UNKNOWN,
                "APPLICABILITY_TO_QUESTION_NOT_ESTABLISHED",
            )
        return out

    def _authority(
        self,
        claim: Claim,
        anns: list[SegmentAnnotation | None],
        all_annotated: bool,
        ctx: _Ctx,
        refs: tuple[str, ...],
    ) -> LayerVerdict:
        layer, vid = Layer.AUTHORITY_APPLICABILITY, verifier_id_for(Layer.AUTHORITY_APPLICABILITY)
        if not all_annotated:
            return verdict(layer, Status.UNKNOWN, "NO_REVIEWED_ANNOTATION", vid, refs=refs)
        # A non-ruling segment may be cited ONLY as the recorded dissent of a cited ruling
        # (that is what layer 10 demands be co-presented). At least one cited ruling must remain.
        non_ruling = (
            EvidenceRole.REJECTED_OPINION,
            EvidenceRole.MINORITY_OPINION,
            EvidenceRole.QUESTION_OR_CHALLENGE,
            EvidenceRole.NARRATIVE,
        )
        rulings = [a for a in anns if a is not None and a.role not in non_ruling]
        dissent_refs = {r for a in rulings for r in a.disputed_by}
        for a in anns:
            if a is None:  # unreachable: all_annotated; fail closed regardless
                return verdict(layer, Status.UNKNOWN, "NO_REVIEWED_ANNOTATION", vid, refs=refs)
            if a.role in non_ruling and not (rulings and a.ref in dissent_refs):
                return verdict(layer, Status.FAIL, "SOURCE_ROLE_NOT_A_RULING", vid, refs=refs)
            if a.review_state in BLOCKING_ANNOTATION_STATES:
                return verdict(
                    layer, Status.FAIL, "ANNOTATION_DISPUTED_OR_SUPERSEDED", vid, refs=refs
                )
        prof = ctx.req.profile
        scoped = [a for a in anns if a and a.traditions]
        if prof.traditions and any(not (prof.traditions & a.traditions) for a in scoped):
            return verdict(layer, Status.FAIL, "AUTHORITY_TRADITION_MISMATCH", vid, refs=refs)
        if not prof.traditions:
            return verdict(layer, Status.UNKNOWN, "PROFILE_TRADITION_UNDECLARED", vid, refs=refs)
        if not (prof.authorities or prof.communities or prof.topic_authorities):
            # A general Sephardic/Ashkenazi label never authorises a personalised ruling.
            return verdict(
                layer, Status.UNKNOWN, "TRADITION_LABEL_ALONE_INSUFFICIENT", vid, refs=refs
            )
        if len(scoped) != len(anns):
            return verdict(layer, Status.UNKNOWN, "TRADITION_SCOPE_NOT_ESTABLISHED", vid, refs=refs)
        if any(a and a.review_state is not ReviewState.RABBINIC_APPROVED for a in anns):
            return verdict(
                layer, Status.UNKNOWN, "ANNOTATION_NOT_RABBINICALLY_APPROVED", vid, refs=refs
            )
        return verdict(
            layer, Status.PASS, "AUTHORITY_SCOPE_MATCHES_DECLARED_PROFILE", vid, refs=refs
        )

    def _minhag(
        self,
        claim: Claim,
        anns: list[SegmentAnnotation | None],
        all_annotated: bool,
        ctx: _Ctx,
        attestation_ok: bool,
        refs: tuple[str, ...],
    ) -> LayerVerdict:
        layer, vid = Layer.MINHAG_APPLICABILITY, verifier_id_for(Layer.MINHAG_APPLICABILITY)
        minhag_involved = claim.kind is ClaimKind.MINHAG_PRACTICE or any(
            a and a.minhag for a in anns
        )
        if minhag_involved and claim.universal:
            return verdict(layer, Status.FAIL, "MINHAG_PRESENTED_AS_UNIVERSAL", vid, refs=refs)
        if attestation_ok and not minhag_involved:
            return verdict(
                layer,
                Status.NOT_APPLICABLE,
                "NO_PRACTICAL_RULING_ASSERTED",
                vid,
                na_rule="NO_PRACTICAL_RULING_ASSERTED",
                refs=refs,
            )
        if not all_annotated:
            return verdict(layer, Status.UNKNOWN, "NO_REVIEWED_ANNOTATION", vid, refs=refs)
        prof = ctx.req.profile
        if minhag_involved:
            scoped = [a for a in anns if a and a.minhag]
            if prof.traditions and any(not (prof.traditions & a.traditions) for a in scoped):
                return verdict(
                    layer, Status.FAIL, "MINHAG_OF_A_DIFFERENT_COMMUNITY", vid, refs=refs
                )
            return verdict(
                layer, Status.UNKNOWN, "MINHAG_SCOPE_NEEDS_REVIEWED_ANSWER", vid, refs=refs
            )
        if all(a and a.review_state is ReviewState.RABBINIC_APPROVED for a in anns):
            return verdict(layer, Status.PASS, "NOT_A_MINHAG_REVIEWED", vid, refs=refs)
        return verdict(
            layer, Status.UNKNOWN, "ANNOTATION_NOT_RABBINICALLY_APPROVED", vid, refs=refs
        )

    # ---- orchestration -----------------------------------------------------------

    def verify(self, req: VerificationRequest) -> VerificationReport:
        outcome = self._reviewed_outcome(req)
        entry = outcome.entry if outcome and outcome.status is LookupStatus.MATCH else None
        claims = claims_for(req, entry)
        resolved = resolve_all(self._source, claims)
        nonce = secrets.token_hex(16)
        subject_req = (
            req if entry is None else req.model_copy(update={"approved_answer_id": entry.answer_id})
        )
        binding = expected_binding(subject_req, resolved, nonce=nonce, issued_at=self._clock())

        present = frozenset(s.span.ref for per in resolved for s in per if s.span)
        ctx = _Ctx(req=req, annotations=self._annotations, present_refs=present)
        per_claim = [self._claim_layers(c, r, ctx) for c, r in zip(claims, resolved, strict=True)]
        if not claims:
            per_claim = []

        reviewed = (
            self._revalidate_reviewed(entry, req, resolved, per_claim, binding)
            if entry is not None
            else {}
        )
        signed: list[SignedVerdict] = []
        for layer in CHECKED_LAYERS:
            vid = verifier_id_for(layer)
            agg = _worst([pc[layer] for pc in per_claim], layer, vid)
            handle = self._handles[layer]
            if entry is not None and layer >= Layer.CITATION_RELEVANCE:
                signed.append(reviewed[layer])
            else:
                signed.append(handle.sign(agg, binding))
        route = "B" if entry else ("A" if self._is_extractive(req) else "C")
        return VerificationReport(binding=binding, signed=tuple(signed), route=route)

    def _is_extractive(self, req: VerificationRequest) -> bool:
        return bool(req.draft.claims) and all(
            c.kind is ClaimKind.TEXT_ATTESTATION for c in req.draft.claims
        )

    def _reviewed_outcome(self, req: VerificationRequest) -> LookupOutcome | None:
        if self._library is None or self._library_handle is None:
            return None
        out = self._library.resolve(
            req.question_hash,
            req.profile,
            corpus_version=req.pins.corpus_version,
            policy_version=req.pins.authority_policy_version,
        )
        return None if out.status is LookupStatus.NO_ENTRY else out

    def _revalidate_reviewed(
        self,
        entry: ReviewedAnswer,
        req: VerificationRequest,
        resolved: list[list[SpanResult]],
        per_claim: list[dict[Layer, LayerVerdict]],
        binding: VerificationBinding,
    ) -> dict[Layer, SignedVerdict]:
        """Layers 4-11 for a reviewed entry, RE-DERIVED now (Phase 2, 3D).

        A valid human signature and unchanged evidence are necessary, not sufficient. Here the
        entry is re-checked against the current library state (review state, revocation,
        reviewer key/authorisation, dissent, versions) AND this user's scope, facts, exceptions
        and the question class. Any failure turns the corresponding layer FAIL/UNKNOWN."""
        if self._library_handle is None or self._library is None:
            raise VerificationBindingError("reviewed-library signer not configured")
        vid = APPROVED_LIBRARY_VERIFIER
        refs = (f"{entry.answer_id}@{entry.version}",)
        spans = [r.span for r in resolved[0]]
        pinned = {p.citation.ref: p.slice_sha256 for p in entry.evidence}
        unchanged = len(spans) == len(pinned) and all(
            sp is not None and pinned.get(sp.ref) == sp.slice_sha256 for sp in spans
        )
        foundation_ok = all(per_claim[0][lyr].passes for lyr in FOUNDATION)
        again = self._library.resolve(
            req.question_hash,
            req.profile,
            corpus_version=req.pins.corpus_version,
            policy_version=req.pins.authority_policy_version,
        )
        still_valid = (
            again.status is LookupStatus.MATCH
            and again.entry is not None
            and again.entry.answer_id == entry.answer_id
            and again.entry.version == entry.version
        )
        sv = match_scope(entry.scope, req.profile, policy_version=req.pins.authority_policy_version)
        practical = req.question_class in _REVIEWED_CLASSES

        def v(
            layer: Layer, ok: bool, reason_ok: str, reason_bad: str, *, unknown: bool = False
        ) -> SignedVerdict:
            status = Status.PASS if ok else (Status.UNKNOWN if unknown else Status.FAIL)
            return self._library_handle.sign(  # type: ignore[union-attr]
                verdict(layer, status, reason_ok if ok else reason_bad, vid, refs=refs), binding
            )

        base_ok = unchanged and foundation_ok and still_valid
        reason_bad = (
            "REVIEWED_EVIDENCE_CHANGED_OR_UNVERIFIED"
            if not (unchanged and foundation_ok)
            else f"REVIEWED_ENTRY_NO_LONGER_VALID:{again.status.value}"
        )
        return {
            Layer.CITATION_RELEVANCE: v(
                Layer.CITATION_RELEVANCE, base_ok, "REVIEWED_CITATIONS_PINNED", reason_bad
            ),
            Layer.CLAIM_ENTAILMENT: v(
                Layer.CLAIM_ENTAILMENT, base_ok, "REVIEWED_WORDING_ATTESTED", reason_bad
            ),
            Layer.CONTEXT_COMPLETENESS: v(
                Layer.CONTEXT_COMPLETENESS, base_ok, "REVIEWED_EVIDENCE_UNCHANGED", reason_bad
            ),
            Layer.AUTHORITY_APPLICABILITY: v(
                Layer.AUTHORITY_APPLICABILITY,
                base_ok and sv.status is ScopeStatus.MATCH,
                "AUTHORITY_SCOPE_MATCHES_DECLARED_PROFILE",
                reason_bad if not base_ok else f"SCOPE:{sv.status.value}",
                unknown=sv.status
                in (ScopeStatus.INSUFFICIENT_PROFILE, ScopeStatus.CIRCUMSTANCE_MISSING),
            ),
            Layer.MINHAG_APPLICABILITY: v(
                Layer.MINHAG_APPLICABILITY,
                base_ok and sv.status is ScopeStatus.MATCH,
                "MINHAG_AND_COMMUNITY_SCOPE_MATCHES",
                reason_bad if not base_ok else f"SCOPE:{sv.status.value}",
                unknown=sv.status
                in (ScopeStatus.INSUFFICIENT_PROFILE, ScopeStatus.CIRCUMSTANCE_MISSING),
            ),
            Layer.EXCEPTION_DETECTION: v(
                Layer.EXCEPTION_DETECTION,
                base_ok and sv.status is ScopeStatus.MATCH,
                "EXCEPTIONS_EVALUATED_NONE_TRIGGERED",
                reason_bad if not base_ok else f"SCOPE:{sv.status.value}",
                unknown=sv.status is ScopeStatus.CIRCUMSTANCE_MISSING,
            ),
            Layer.CONTRADICTORY_EVIDENCE: v(
                Layer.CONTRADICTORY_EVIDENCE,
                base_ok,
                "NO_CONFLICTING_ELIGIBLE_ENTRY_OR_OPEN_DISSENT",
                reason_bad,
            ),
            Layer.QUESTION_APPLICABILITY: v(
                Layer.QUESTION_APPLICABILITY,
                base_ok and practical,
                "QUESTION_MATCHES_REVIEWED_VARIANT",
                reason_bad if not base_ok else "QUESTION_CLASS_NOT_ELIGIBLE_FOR_REVIEWED_ANSWER",
            ),
        }
