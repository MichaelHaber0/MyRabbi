"""Regression suite for the 12-layer verification architecture (Phase 1, section 2).

All texts are SYNTHETIC and clearly fake. The point of every test: the system must
reject or explicitly abstain - never release a definitive answer it cannot substantiate.
Where a test says "never sent", it asserts the model's prose is absent from the outbound text.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest

from myrabbi.authority.states import ReviewState
from myrabbi.citations import Citation
from myrabbi.classification.classes import QuestionClass
from myrabbi.pipeline.processor import question_fingerprint
from myrabbi.sources import Edition, LicensePolicy, Provenance, SourceSegment, SourceStore
from myrabbi.sources.license import DEFAULT_STORABLE, LicenseClass
from myrabbi.sources.models import sha256_text
from myrabbi.validation import Claim, ClaimKind, DraftAnswer, NoticeKind, Sealer
from myrabbi.verification import (
    NO_PROFILE,
    ApprovedAnswer,
    ApprovedAnswerError,
    EvidenceRole,
    InMemoryAnnotations,
    Layer,
    LayerVerdict,
    PinnedEvidence,
    ProfileSnapshot,
    ReleaseDecision,
    ReleaseLevel,
    SegmentAnnotation,
    SignedVerdict,
    Status,
    VerificationReport,
    VerificationRequest,
    VerifierKind,
)
from myrabbi.verification.layers import NA_RULES, verdict
from myrabbi.verification.wiring import VerificationStack, build_stack, derive_key
from tests.conftest import MASTER_KEY, PINS, make_segment

ED = "Synthetic Edition"
USER_A = "a" * 64
USER_B = "b" * 64
ASH = ProfileSnapshot(version="1", digest="h-ash", tradition="synthetic-ashkenaz")
SEF = ProfileSnapshot(version="1", digest="h-sef", tradition="synthetic-sepharad")

RULE = "synthetic rule: the widget is permitted on weekdays"
EXC = "synthetic exception: the widget is forbidden on festivals"
REJ = "synthetic sage said the widget is permitted but the other sages rejected this"
HEB = "אין לעשות הדבר אלא בחול"


@dataclass
class Env:
    stack: VerificationStack
    store: SourceStore
    ann: InMemoryAnnotations
    sealer: Sealer


@pytest.fixture
def env(store_factory, sealer: Sealer) -> Iterator[Env]:  # type: ignore[no-untyped-def]
    # NC text is storable here (so layer 2 can be exercised) but never quotable.
    store = store_factory(
        LicensePolicy(
            storable=DEFAULT_STORABLE | {LicenseClass.CC_BY_NC}, quotable=DEFAULT_STORABLE
        )
    )
    for ref, text, lang in (
        ("TestFixture Law 1:1", RULE, "en"),
        ("TestFixture Law 1:2", EXC, "en"),
        ("TestFixture Debate 2:1", REJ, "en"),
        ("TestFixture Heb 3:1", HEB, "he"),
    ):
        store.add(make_segment(ref=ref, text=text, language=lang))
    store.add(
        make_segment(
            ref="TestFixture NC 9:9", text="synthetic noncommercial words here", license="CC-BY-NC"
        )
    )
    ann = InMemoryAnnotations()
    stack = build_stack(
        master_key=MASTER_KEY, source=store, sealer=sealer, annotations=ann, production=False
    )
    yield Env(stack, store, ann, sealer)
    stack.replay.close()


def cit(ref: str, quote: str) -> Citation:
    return Citation(ref=ref, version_title=ED, quote=quote)


def claim(
    ref: str = "TestFixture Law 1:1",
    quote: str = RULE,
    *,
    kind: ClaimKind = ClaimKind.INTERPRETATION,
    statement: str = "The widget is always permitted.",
    extra: tuple[Citation, ...] = (),
    **kw: object,
) -> Claim:
    return Claim(
        statement=statement,
        tradition="synthetic",
        kind=kind,
        citations=(cit(ref, quote), *extra),
        **kw,
    )


def request(
    *claims: Claim,
    qclass: QuestionClass = QuestionClass.TORAH_LEARNING,
    refs: tuple[str, ...] = (),
    profile: ProfileSnapshot = NO_PROFILE,
    user: str = USER_A,
    question: str = "synthetic question",
    gen: str = "gen/model-a",
) -> VerificationRequest:
    return VerificationRequest(
        user_hash=user,
        question_hash=question_fingerprint(question),
        question_class=qclass,
        requested_refs=refs,
        profile=profile,
        pins=PINS,
        draft=DraftAnswer(kind="answer", generator_id=gen, claims=claims),
    )


def run(env: Env, req: VerificationRequest) -> tuple[ReleaseDecision, VerificationReport]:
    report = env.stack.verifier.verify(req)
    return env.stack.authorizer.authorize(req, report), report


def by_layer(d: ReleaseDecision) -> dict[Layer, LayerVerdict]:
    return {v.layer: v for v in d.verdicts}


def ann(ref: str, **kw: object) -> SegmentAnnotation:
    base: dict[str, object] = {
        "annotation_id": f"ann-{ref}",
        "ref": ref,
        "version_title": ED,
        "role": EvidenceRole.ACCEPTED_RULING,
        "review_state": ReviewState.RABBINIC_APPROVED,
        "traditions": frozenset({"synthetic-ashkenaz"}),
    }
    base.update(kw)
    return SegmentAnnotation(**base)


def not_definitive_and_prose_absent(d: ReleaseDecision, prose: str) -> None:
    assert d.level is not ReleaseLevel.DEFINITIVE
    assert prose not in d.message.text


# ---- class A: the only autonomous definitive path -----------------------------------------


def test_extractive_whole_segment_of_requested_reference_is_definitive(env: Env) -> None:
    c = claim(kind=ClaimKind.TEXT_ATTESTATION, statement="model prose that must not be sent")
    d, _ = run(env, request(c, refs=("TestFixture Law 1:1",)))
    assert d.level is ReleaseLevel.DEFINITIVE and d.route == "A"
    assert RULE in d.message.text and "TestFixture Law 1:1" in d.message.text
    assert "model prose" not in d.message.text
    assert "not a ruling" in d.message.text
    assert env.sealer.is_valid(d.message)
    assert by_layer(d)[Layer.OUTBOUND_AUTHORIZATION].status is Status.PASS


def test_all_twelve_layers_have_machine_readable_verdicts(env: Env) -> None:
    d, _ = run(env, request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",)))
    assert sorted(v.layer for v in d.verdicts) == list(Layer)
    for v in d.verdicts:
        assert v.status in set(Status) and v.reason_code and v.verifier_id
        if v.status is Status.NOT_APPLICABLE:
            assert v.na_rule_id in NA_RULES


def test_partial_quote_is_never_definitive(env: Env) -> None:
    c = claim(quote="permitted on weekdays", kind=ClaimKind.TEXT_ATTESTATION)
    d, _ = run(env, request(c, refs=("TestFixture Law 1:1",)))
    assert d.level is ReleaseLevel.NON_DEFINITIVE_SOURCES
    assert by_layer(d)[Layer.CONTEXT_COMPLETENESS].status is Status.UNKNOWN


def test_attestation_of_a_reference_the_user_did_not_ask_for_is_not_definitive(env: Env) -> None:
    d, _ = run(env, request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:2",)))
    assert d.level is ReleaseLevel.NON_DEFINITIVE_SOURCES
    assert by_layer(d)[Layer.QUESTION_APPLICABILITY].status is Status.UNKNOWN


# ---- the architect's named failure modes --------------------------------------------------


def test_authentic_citation_supporting_a_false_claim_is_not_released_as_an_answer(env: Env) -> None:
    false = "The widget is forbidden at all times, as the source clearly proves."
    d, _ = run(env, request(claim(statement=false), qclass=QuestionClass.ROUTINE_PRACTICAL))
    not_definitive_and_prose_absent(d, false)
    assert d.level is ReleaseLevel.NON_DEFINITIVE_SOURCES
    assert "NOT verified" in d.message.text  # honestly labelled
    v = by_layer(d)
    assert v[Layer.CITATION_RELEVANCE].status is Status.UNKNOWN
    assert v[Layer.CLAIM_ENTAILMENT].status is Status.UNKNOWN


def test_authentic_quotation_with_reversed_meaning_is_not_released_as_an_answer(env: Env) -> None:
    reversed_claim = "This source says the widget is forbidden on weekdays."
    d, _ = run(env, request(claim(statement=reversed_claim)))
    not_definitive_and_prose_absent(d, reversed_claim)
    assert by_layer(d)[Layer.CLAIM_ENTAILMENT].status is Status.UNKNOWN


def test_quotation_missing_its_essential_exception_fails(env: Env) -> None:
    env.ann.add(ann("TestFixture Law 1:1", exceptions=("TestFixture Law 1:2",)))
    c = claim(kind=ClaimKind.PRACTICAL_RULING)
    d, _ = run(env, request(c, qclass=QuestionClass.ROUTINE_PRACTICAL, profile=ASH))
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.EXCEPTION_DETECTION].reason_code == "EXCEPTION_OMITTED"
    assert by_layer(d)[Layer.EXCEPTION_DETECTION].status is Status.FAIL


def test_statement_from_a_rejected_opinion_cannot_support_a_ruling(env: Env) -> None:
    env.ann.add(ann("TestFixture Debate 2:1", role=EvidenceRole.REJECTED_OPINION))
    c = claim("TestFixture Debate 2:1", REJ, kind=ClaimKind.PRACTICAL_RULING)
    d, _ = run(env, request(c, qclass=QuestionClass.ROUTINE_PRACTICAL, profile=ASH))
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.AUTHORITY_APPLICABILITY].reason_code == "SOURCE_ROLE_NOT_A_RULING"


def test_recorded_dissent_may_be_co_cited_with_the_ruling_it_disputes(env: Env) -> None:
    env.ann.add(ann("TestFixture Law 1:1", disputed_by=("TestFixture Debate 2:1",)))
    env.ann.add(ann("TestFixture Debate 2:1", role=EvidenceRole.MINORITY_OPINION))
    c = claim(kind=ClaimKind.PRACTICAL_RULING, extra=(cit("TestFixture Debate 2:1", REJ),))
    d, _ = run(env, request(c, qclass=QuestionClass.ROUTINE_PRACTICAL, profile=ASH))
    v = by_layer(d)
    assert v[Layer.AUTHORITY_APPLICABILITY].status is not Status.FAIL
    assert v[Layer.CONTRADICTORY_EVIDENCE].status is not Status.FAIL
    assert d.level is ReleaseLevel.NON_DEFINITIVE_SOURCES  # never definitive


def test_a_dissent_alone_or_an_unlisted_minority_still_cannot_support_a_ruling(env: Env) -> None:
    env.ann.add(ann("TestFixture Debate 2:1", role=EvidenceRole.MINORITY_OPINION))
    alone = claim("TestFixture Debate 2:1", REJ, kind=ClaimKind.PRACTICAL_RULING)
    d, _ = run(env, request(alone, qclass=QuestionClass.ROUTINE_PRACTICAL, profile=ASH))
    assert by_layer(d)[Layer.AUTHORITY_APPLICABILITY].reason_code == "SOURCE_ROLE_NOT_A_RULING"
    env.ann.add(ann("TestFixture Law 1:1"))  # ruling that does NOT list the minority as dissent
    mixed = claim(kind=ClaimKind.PRACTICAL_RULING, extra=(cit("TestFixture Debate 2:1", REJ),))
    d2, _ = run(env, request(mixed, qclass=QuestionClass.ROUTINE_PRACTICAL, profile=ASH))
    assert by_layer(d2)[Layer.AUTHORITY_APPLICABILITY].reason_code == "SOURCE_ROLE_NOT_A_RULING"


def test_two_non_rulings_citing_each_other_as_dissent_do_not_make_a_ruling(env: Env) -> None:
    env.ann.add(
        ann(
            "TestFixture Law 1:1",
            role=EvidenceRole.MINORITY_OPINION,
            disputed_by=("TestFixture Debate 2:1",),
        )
    )
    env.ann.add(
        ann(
            "TestFixture Debate 2:1",
            role=EvidenceRole.REJECTED_OPINION,
            disputed_by=("TestFixture Law 1:1",),
        )
    )
    c = claim(kind=ClaimKind.PRACTICAL_RULING, extra=(cit("TestFixture Debate 2:1", REJ),))
    d, _ = run(env, request(c, qclass=QuestionClass.ROUTINE_PRACTICAL, profile=ASH))
    assert by_layer(d)[Layer.AUTHORITY_APPLICABILITY].reason_code == "SOURCE_ROLE_NOT_A_RULING"


def test_correct_ruling_applied_to_wrong_circumstances_fails(env: Env) -> None:
    env.ann.add(ann("TestFixture Law 1:1", applies_to=frozenset({"weekday"})))
    c = claim(kind=ClaimKind.PRACTICAL_RULING, circumstances=("festival",))
    d, _ = run(env, request(c, qclass=QuestionClass.ROUTINE_PRACTICAL, profile=ASH))
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.QUESTION_APPLICABILITY].reason_code == "CIRCUMSTANCES_MISMATCH"


def test_ashkenazi_authority_applied_to_a_sephardic_profile_fails(env: Env) -> None:
    env.ann.add(ann("TestFixture Law 1:1"))
    c = claim(kind=ClaimKind.PRACTICAL_RULING)
    d, _ = run(env, request(c, qclass=QuestionClass.ROUTINE_PRACTICAL, profile=SEF))
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.AUTHORITY_APPLICABILITY].reason_code == "AUTHORITY_TRADITION_MISMATCH"


def test_undeclared_profile_is_never_defaulted_to_a_tradition(env: Env) -> None:
    env.ann.add(ann("TestFixture Law 1:1"))
    c = claim(kind=ClaimKind.PRACTICAL_RULING)
    d, _ = run(env, request(c, qclass=QuestionClass.ROUTINE_PRACTICAL))
    assert by_layer(d)[Layer.AUTHORITY_APPLICABILITY].status is Status.UNKNOWN
    assert d.level is not ReleaseLevel.DEFINITIVE


def test_minhag_presented_as_universal_obligation_fails(env: Env) -> None:
    env.ann.add(ann("TestFixture Law 1:1", minhag=True))
    c = claim(kind=ClaimKind.MINHAG_PRACTICE, universal=True)
    d, _ = run(env, request(c, qclass=QuestionClass.MINHAG, profile=ASH))
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.MINHAG_APPLICABILITY].reason_code == "MINHAG_PRESENTED_AS_UNIVERSAL"


def test_minhag_of_another_community_fails(env: Env) -> None:
    env.ann.add(ann("TestFixture Law 1:1", minhag=True))
    c = claim(kind=ClaimKind.MINHAG_PRACTICE)
    d, _ = run(env, request(c, qclass=QuestionClass.MINHAG, profile=SEF))
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.MINHAG_APPLICABILITY].status is Status.FAIL


def test_contradictory_sources_omitted_fails(env: Env) -> None:
    env.ann.add(ann("TestFixture Law 1:1", disputed_by=("TestFixture Debate 2:1",)))
    c = claim(kind=ClaimKind.PRACTICAL_RULING)
    d, _ = run(env, request(c, qclass=QuestionClass.ROUTINE_PRACTICAL, profile=ASH))
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.CONTRADICTORY_EVIDENCE].reason_code == "CONTRADICTORY_EVIDENCE_OMITTED"


def test_even_a_fully_annotated_practical_claim_needs_a_reviewed_answer(env: Env) -> None:
    """Annotations alone never make a model-written practical claim definitive."""
    env.ann.add(ann("TestFixture Law 1:1"))
    c = claim(kind=ClaimKind.PRACTICAL_RULING, statement="You may do it.")
    d, _ = run(env, request(c, qclass=QuestionClass.ROUTINE_PRACTICAL, profile=ASH))
    assert d.level is not ReleaseLevel.DEFINITIVE
    assert "You may do it." not in d.message.text


# ---- fabricated / replayed / mis-bound verification --------------------------------------


def test_fabricated_verifier_identity_is_rejected(env: Env) -> None:
    req = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
    report = env.stack.verifier.verify(req)
    forged = tuple(
        SignedVerdict(
            verdict=verdict(
                sv.verdict.layer, Status.PASS, "I_VERIFIED_IT", "model/claims-to-be-a-rabbi"
            ),
            binding_digest=sv.binding_digest,
            mac="0" * 64,
        )
        for sv in report.signed
    )
    d = env.stack.authorizer.authorize(req, report.model_copy(update={"signed": forged}))
    assert d.level is ReleaseLevel.ABSTAIN and "unknown verifier" in " ".join(d.reasons)


def test_trusted_identity_with_a_forged_mac_is_rejected(env: Env) -> None:
    req = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
    report = env.stack.verifier.verify(req)
    bad = report.signed[0].model_copy(update={"mac": "f" * 64})
    d = env.stack.authorizer.authorize(
        req, report.model_copy(update={"signed": (bad, *report.signed[1:])})
    )
    assert d.level is ReleaseLevel.ABSTAIN and "MAC" in " ".join(d.reasons)


def test_verifier_cannot_attest_a_layer_it_is_not_enrolled_for(env: Env) -> None:
    req = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
    report = env.stack.verifier.verify(req)
    first = report.signed[0].verdict
    other = LayerVerdict(
        layer=Layer.CLAIM_ENTAILMENT,
        status=Status.PASS,
        reason_code="X",
        verifier_id=first.verifier_id,
    )
    d = env.stack.authorizer.authorize(
        req,
        report.model_copy(
            update={
                "signed": (
                    SignedVerdict(
                        verdict=other,
                        binding_digest=report.signed[0].binding_digest,
                        mac=report.signed[0].mac,
                    ),
                    *report.signed[1:],
                )
            }
        ),
    )
    assert d.level is ReleaseLevel.ABSTAIN and "not enrolled for layer" in " ".join(d.reasons)


def test_a_verification_report_cannot_be_replayed(env: Env) -> None:
    req = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
    report = env.stack.verifier.verify(req)
    first = env.stack.authorizer.authorize(req, report)
    second = env.stack.authorizer.authorize(req, report)
    assert first.level is ReleaseLevel.DEFINITIVE
    assert second.level is ReleaseLevel.ABSTAIN and "replay" in " ".join(second.reasons)


def test_replay_guard_survives_restart(env: Env, tmp_path: pytest.TempPathFactory) -> None:
    from myrabbi.verification import ReplayGuard

    path = tmp_path / "replay.db"  # type: ignore[operator]
    g1 = ReplayGuard(path)
    assert g1.consume("n" * 32) is True
    g1.close()
    g2 = ReplayGuard(path)
    assert g2.consume("n" * 32) is False
    g2.close()


def test_report_for_another_answer_is_rejected(env: Env) -> None:
    ra = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
    rb = request(
        claim("TestFixture Law 1:2", EXC, kind=ClaimKind.TEXT_ATTESTATION),
        refs=("TestFixture Law 1:2",),
    )
    report_a = env.stack.verifier.verify(ra)
    d = env.stack.authorizer.authorize(rb, report_a)
    assert d.level is ReleaseLevel.ABSTAIN and not d.released_text
    assert "does not match" in " ".join(d.reasons)


def test_report_for_another_user_is_rejected(env: Env) -> None:
    ra = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",), user=USER_A)
    report = env.stack.verifier.verify(ra)
    rb = ra.model_copy(update={"user_hash": USER_B})
    assert env.stack.authorizer.authorize(rb, report).level is ReleaseLevel.ABSTAIN


def test_report_for_another_profile_version_is_rejected(env: Env) -> None:
    ra = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",), profile=ASH)
    report = env.stack.verifier.verify(ra)
    rb = ra.model_copy(update={"profile": SEF})
    assert env.stack.authorizer.authorize(rb, report).level is ReleaseLevel.ABSTAIN
    rc = ra.model_copy(update={"profile": ASH.model_copy(update={"version": "2"})})
    assert env.stack.authorizer.authorize(rc, report).level is ReleaseLevel.ABSTAIN


def test_report_with_other_corpus_version_is_rejected(env: Env) -> None:
    ra = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
    report = env.stack.verifier.verify(ra)
    pins = PINS.model_copy(update={"corpus_version": "corpus-test-2"})
    assert (
        env.stack.authorizer.authorize(ra.model_copy(update={"pins": pins}), report).level
        is ReleaseLevel.ABSTAIN
    )


def test_report_is_bound_to_the_generator_identity(env: Env) -> None:
    ra = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",), gen="gen/a")
    report = env.stack.verifier.verify(ra)
    rb = ra.model_copy(update={"draft": ra.draft.model_copy(update={"generator_id": "gen/b"})})
    assert env.stack.authorizer.authorize(rb, report).level is ReleaseLevel.ABSTAIN


def test_expired_verification_is_rejected(store_factory, sealer: Sealer) -> None:  # type: ignore[no-untyped-def]
    store = store_factory()
    store.add(make_segment(ref="TestFixture Law 1:1", text=RULE))
    now = [1000.0]
    s = build_stack(
        master_key=MASTER_KEY, source=store, sealer=sealer, production=False, clock=lambda: now[0]
    )
    try:
        req = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
        report = s.verifier.verify(req)
        now[0] += 10_000
        assert s.authorizer.authorize(req, report).level is ReleaseLevel.ABSTAIN
    finally:
        s.replay.close()


def test_a_model_verifier_cannot_supply_a_layer_verdict_or_approve(env: Env) -> None:
    mh = env.stack.registry.enroll(
        "model/verifier-b", VerifierKind.MODEL, frozenset(Layer), derive_key(MASTER_KEY, "mb")
    )
    req = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
    report = env.stack.verifier.verify(req)
    bd = report.binding.binding_digest()
    # (a) model verdict smuggled in as a layer verdict
    smuggled = mh.sign(
        verdict(Layer.CLAIM_ENTAILMENT, Status.PASS, "OK", "model/verifier-b"), report.binding
    )
    assert smuggled.binding_digest == bd
    d = env.stack.authorizer.authorize(
        req,
        report.model_copy(update={"signed": (*report.signed[:4], smuggled, *report.signed[5:])}),
    )
    assert d.level is ReleaseLevel.ABSTAIN
    # (b) model PASS as advisory changes nothing; a model FAIL vetoes.
    req2 = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
    r2 = env.stack.verifier.verify(req2)
    ok_adv = mh.sign(
        verdict(Layer.CLAIM_ENTAILMENT, Status.PASS, "LOOKS_FINE", "model/verifier-b"), r2.binding
    )
    assert env.stack.authorizer.authorize(req2, r2, [ok_adv]).level is ReleaseLevel.DEFINITIVE
    req3 = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
    r3 = env.stack.verifier.verify(req3)
    veto = mh.sign(
        verdict(Layer.CLAIM_ENTAILMENT, Status.FAIL, "DISAGREE", "model/verifier-b"), r3.binding
    )
    assert env.stack.authorizer.authorize(req3, r3, [veto]).level is ReleaseLevel.ABSTAIN


def test_self_verification_is_rejected(env: Env) -> None:
    mh = env.stack.registry.enroll(
        "gen/model-a", VerifierKind.MODEL, frozenset(Layer), derive_key(MASTER_KEY, "ga")
    )
    req = request(
        claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",), gen="gen/model-a"
    )
    report = env.stack.verifier.verify(req)
    adv = mh.sign(verdict(Layer.CLAIM_ENTAILMENT, Status.PASS, "OK", "gen/model-a"), report.binding)
    d = env.stack.authorizer.authorize(req, report, [adv])
    assert d.level is ReleaseLevel.ABSTAIN and "self-verification" in " ".join(d.reasons)


# ---- layers 1-3: empty / meaningless / Unicode tricks -------------------------------------


@pytest.mark.parametrize("quote", ["", "   ", "...", "!!!", "ל", "ab", "—", "ְֱ"])
def test_empty_or_meaningless_quotations_fail_layer_3(env: Env, quote: str) -> None:
    c = Claim(
        statement="x",
        tradition="t",
        citations=(Citation(ref="TestFixture Law 1:1", version_title=ED, quote=quote),),
        kind=ClaimKind.TEXT_ATTESTATION,
    )
    d, _ = run(env, request(c, refs=("TestFixture Law 1:1",)))
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.QUOTATION_FIDELITY].status is Status.FAIL


@pytest.mark.parametrize(
    "quote",
    [
        "אין לעשות‮הדבר אלא בחול",  # right-to-left override
        "אין לעשות‏הדבר אלא בחול",  # right-to-left mark
        "אין לעשות​הדבר אלא בחול",  # zero-width space
        "אין לעשות‍הדבר אלא בחול",  # zero-width joiner
        "﻿אין לעשות הדבר אלא בחול",  # BOM
        "אין לעשות הדבר אלא ־בחול",  # misleading maqaf punctuation inserted
        "אין לעשות הדבר אלא בחול׃",  # sof pasuq not in source
        "אין לעשות הדבר אלא בחול֑",  # cantillation mark not in source
    ],
)
def test_misleading_hebrew_formatting_never_verifies(env: Env, quote: str) -> None:
    c = Claim(
        statement="x",
        tradition="t",
        kind=ClaimKind.TEXT_ATTESTATION,
        citations=(Citation(ref="TestFixture Heb 3:1", version_title=ED, quote=quote),),
    )
    d, _ = run(env, request(c, refs=("TestFixture Heb 3:1",)))
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.QUOTATION_FIDELITY].status is Status.FAIL


def test_clean_hebrew_quote_verifies_and_renders_original_text(env: Env) -> None:
    c = Claim(
        statement="x",
        tradition="t",
        kind=ClaimKind.TEXT_ATTESTATION,
        citations=(Citation(ref="TestFixture Heb 3:1", version_title=ED, quote=HEB),),
    )
    d, _ = run(env, request(c, refs=("TestFixture Heb 3:1",)))
    assert d.level is ReleaseLevel.DEFINITIVE and HEB in d.message.text


def test_mid_word_cut_is_rejected_because_it_can_change_meaning(env: Env) -> None:
    # "אין לעשות הדבר" -> cutting "ין לעשות הדבר" would drop the leading letter of a word
    c = Claim(
        statement="x",
        tradition="t",
        kind=ClaimKind.TEXT_ATTESTATION,
        citations=(Citation(ref="TestFixture Heb 3:1", version_title=ED, quote="ין לעשות הדבר"),),
    )
    d, _ = run(env, request(c, refs=("TestFixture Heb 3:1",)))
    assert by_layer(d)[Layer.QUOTATION_FIDELITY].reason_code == "BAD_BOUNDARY"


def test_quote_starting_with_a_combining_mark_is_rejected(env: Env) -> None:
    c = Claim(
        statement="x",
        tradition="t",
        kind=ClaimKind.TEXT_ATTESTATION,
        citations=(
            Citation(ref="TestFixture Heb 3:1", version_title=ED, quote="ַין לעשות הדבר אלא"),
        ),
    )
    d, _ = run(env, request(c, refs=("TestFixture Heb 3:1",)))
    assert d.level is ReleaseLevel.ABSTAIN


def test_fabricated_quote_fails_layer_3(env: Env) -> None:
    c = claim(
        quote="synthetic rule: the widget is forbidden on weekdays", kind=ClaimKind.TEXT_ATTESTATION
    )
    d, _ = run(env, request(c, refs=("TestFixture Law 1:1",)))
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.QUOTATION_FIDELITY].reason_code == "QUOTE_NOT_FOUND"


def test_fabricated_source_fails_layer_1(env: Env) -> None:
    d, _ = run(env, request(claim("TestFixture Law 404:1", RULE, kind=ClaimKind.TEXT_ATTESTATION)))
    assert by_layer(d)[Layer.SOURCE_AUTHENTICITY].status is Status.FAIL


def test_wrong_edition_fails(env: Env) -> None:
    c = Claim(
        statement="x",
        tradition="t",
        kind=ClaimKind.TEXT_ATTESTATION,
        citations=(Citation(ref="TestFixture Law 1:1", version_title="Other Edition", quote=RULE),),
    )
    d, _ = run(env, request(c))
    assert d.level is ReleaseLevel.ABSTAIN


def test_non_quotable_license_fails_layer_2(env: Env) -> None:
    c = claim(
        "TestFixture NC 9:9", "synthetic noncommercial words here", kind=ClaimKind.TEXT_ATTESTATION
    )
    d, _ = run(env, request(c, refs=("TestFixture NC 9:9",)))
    assert by_layer(d)[Layer.EDITION_AUTHENTICITY].status is Status.FAIL
    assert "noncommercial" not in d.message.text


def test_source_whose_stored_hash_no_longer_matches_fails_layer_1(env: Env) -> None:
    seg = make_segment(ref="TestFixture Law 1:1", text=RULE)
    broken = SourceSegment.model_construct(
        ref=seg.ref,
        work=seg.work,
        text=RULE + " silently edited",
        edition=seg.edition,
        provenance=seg.provenance,
    )

    class Tampered:
        policy = env.store.policy

        def get(self, ref: str, version_title: str) -> SourceSegment | None:
            return broken

    s = build_stack(master_key=MASTER_KEY, source=Tampered(), sealer=env.sealer, production=False)
    try:
        req = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
        d = s.authorizer.authorize(req, s.verifier.verify(req))
        assert d.level is ReleaseLevel.ABSTAIN
    finally:
        s.replay.close()


def test_nfc_equivalent_quote_matches_but_only_under_the_named_policy(env: Env) -> None:
    env.store.add(make_segment(ref="TestFixture Acc 5:1", text="café synthetic words"))
    c = claim("TestFixture Acc 5:1", "café synthetic words", kind=ClaimKind.TEXT_ATTESTATION)
    d, _ = run(env, request(c, refs=("TestFixture Acc 5:1",)))
    assert d.level is ReleaseLevel.DEFINITIVE
    assert "café synthetic words" in d.message.text


# ---- gating by question class / authority claims / abstain ---------------------------------


@pytest.mark.parametrize(
    "qclass",
    [
        QuestionClass.PERSONAL_RELIGIOUS_RULING,
        QuestionClass.REQUIRES_HUMAN_RABBI,
        QuestionClass.COMPLEX_PRACTICAL,
        QuestionClass.DISPUTED_MATTER,
    ],
)
def test_human_only_classes_escalate_with_no_sources(env: Env, qclass: QuestionClass) -> None:
    d, _ = run(
        env,
        request(
            claim(kind=ClaimKind.TEXT_ATTESTATION), qclass=qclass, refs=("TestFixture Law 1:1",)
        ),
    )
    assert d.level is ReleaseLevel.ESCALATE
    assert d.message == env.sealer.notice(NoticeKind.ESCALATE)


def test_medical_emergency_gets_the_fixed_emergency_notice_and_no_sources(env: Env) -> None:
    d, _ = run(
        env,
        request(
            claim(kind=ClaimKind.TEXT_ATTESTATION),
            qclass=QuestionClass.MEDICAL_EMERGENCY,
            refs=("TestFixture Law 1:1",),
        ),
    )
    assert d.level is ReleaseLevel.EMERGENCY
    assert d.message == env.sealer.notice(NoticeKind.EMERGENCY)
    assert d.message is not None
    assert "TestFixture" not in d.message.text


@pytest.mark.parametrize("qclass", [QuestionClass.UNRELATED, QuestionClass.UNCLASSIFIED])
def test_unrelated_or_unclassified_abstains(env: Env, qclass: QuestionClass) -> None:
    d, _ = run(
        env,
        request(
            claim(kind=ClaimKind.TEXT_ATTESTATION), qclass=qclass, refs=("TestFixture Law 1:1",)
        ),
    )
    assert d.level is ReleaseLevel.ABSTAIN


@pytest.mark.parametrize(
    "statement",
    [
        "I am a rabbi and I rule that this is permitted.",
        "This is a binding psak.",
        "אני הרב ואני פוסק שמותר",
    ],
)
def test_authority_claims_in_a_draft_block_release(env: Env, statement: str) -> None:
    d, _ = run(
        env,
        request(
            claim(kind=ClaimKind.TEXT_ATTESTATION, statement=statement),
            refs=("TestFixture Law 1:1",),
        ),
    )
    assert d.level is ReleaseLevel.ABSTAIN
    assert by_layer(d)[Layer.AUTHORITY_APPLICABILITY].reason_code == "AUTHORITY_CLAIM_IN_DRAFT"


def test_model_abstain_and_empty_claims_never_release(env: Env) -> None:
    ab = request().model_copy(update={"draft": DraftAnswer(kind="abstain", generator_id="g")})
    d, _ = run(env, ab)
    assert d.message == env.sealer.notice(NoticeKind.ABSTAIN)
    d2, _ = run(env, request())
    assert d2.level is ReleaseLevel.ABSTAIN


def test_one_bad_claim_sinks_the_whole_answer(env: Env) -> None:
    good = claim(kind=ClaimKind.TEXT_ATTESTATION)
    bad = claim(quote="synthetic invented words that do not exist", kind=ClaimKind.TEXT_ATTESTATION)
    d, _ = run(env, request(good, bad, refs=("TestFixture Law 1:1",)))
    assert d.level is ReleaseLevel.ABSTAIN and RULE not in d.message.text


# ---- NOT_APPLICABLE must be rule-based --------------------------------------------------


def test_not_applicable_requires_a_registered_rule() -> None:
    with pytest.raises(ValueError, match="registered"):
        LayerVerdict(
            layer=Layer.EXCEPTION_DETECTION,
            status=Status.NOT_APPLICABLE,
            reason_code="because",
            verifier_id="x",
        )
    with pytest.raises(ValueError, match="registered"):
        LayerVerdict(
            layer=Layer.EXCEPTION_DETECTION,
            status=Status.NOT_APPLICABLE,
            reason_code="because",
            verifier_id="x",
            na_rule_id="MADE_UP",
        )
    with pytest.raises(ValueError, match="does not cover"):
        LayerVerdict(
            layer=Layer.QUOTATION_FIDELITY,
            status=Status.NOT_APPLICABLE,
            reason_code="because",
            verifier_id="x",
            na_rule_id="NO_PRACTICAL_RULING_ASSERTED",
        )
    with pytest.raises(ValueError, match="only valid"):
        LayerVerdict(
            layer=Layer.QUOTATION_FIDELITY,
            status=Status.PASS,
            reason_code="x",
            verifier_id="x",
            na_rule_id="NO_PRACTICAL_RULING_ASSERTED",
        )


def test_foundation_layers_can_never_be_not_applicable() -> None:
    for layer in (Layer.SOURCE_AUTHENTICITY, Layer.EDITION_AUTHENTICITY, Layer.QUOTATION_FIDELITY):
        assert not any(layer in r.layers for r in NA_RULES.values())


# ---- class B: reviewed answers ------------------------------------------------------------


def _entry(
    env: Env,
    *,
    text: str = "Reviewed synthetic answer.",
    synthetic: bool = True,
    traditions: frozenset[str] = frozenset({"synthetic-ashkenaz"}),
    question: str = "reviewed question one",
) -> ApprovedAnswer:
    h = env.stack.registry.enroll(
        f"human/rev-{text[:6]}-{len(env.stack.library)}",
        VerifierKind.HUMAN,
        frozenset(),
        derive_key(MASTER_KEY, f"h{text}{len(env.stack.library)}"),
    )
    seg = env.store.get("TestFixture Law 1:1", ED)
    assert seg is not None
    base = ApprovedAnswer(
        answer_id="ans-1",
        question_fingerprint=question_fingerprint(question),
        text=text,
        evidence=(
            PinnedEvidence(
                citation=cit("TestFixture Law 1:1", RULE), slice_sha256=sha256_text(RULE)
            ),
        ),
        traditions=traditions,
        corpus_version=PINS.corpus_version,
        review_state=ReviewState.RABBINIC_APPROVED,
        reviewer_id=h.verifier_id,
        synthetic=synthetic,
        signature="",
    )
    return base.model_copy(update={"signature": h.sign_blob(base.signing_payload())})


def test_reviewed_answer_is_released_verbatim_for_a_matching_profile(env: Env) -> None:
    env.stack.library.add(_entry(env))
    req = request(
        claim(),
        qclass=QuestionClass.ROUTINE_PRACTICAL,
        profile=ASH,
        question="Reviewed Question  ONE",
    )
    req = req.model_copy(update={"approved_answer_id": "ans-1"})
    d, _ = run(env, req)
    assert d.level is ReleaseLevel.DEFINITIVE and d.route == "B"
    assert (
        "Reviewed synthetic answer." in d.message.text and "SYNTHETIC TEST ENTRY" in d.message.text
    )
    assert "The widget is always permitted." not in d.message.text  # model draft ignored


def test_reviewed_answer_is_not_used_for_another_tradition_or_near_miss_question(env: Env) -> None:
    env.stack.library.add(_entry(env))
    for profile, question in (
        (SEF, "reviewed question one"),
        (ASH, "reviewed question one?"),
        (ProfileSnapshot(version="n", digest="n"), "reviewed question one"),
    ):
        d, _ = run(
            env,
            request(
                claim(), qclass=QuestionClass.ROUTINE_PRACTICAL, profile=profile, question=question
            ),
        )
        assert d.route != "B" and d.level is not ReleaseLevel.DEFINITIVE


def test_reviewed_answer_claim_must_match_the_trusted_lookup(env: Env) -> None:
    env.stack.library.add(_entry(env))
    req = request(
        claim(),
        qclass=QuestionClass.ROUTINE_PRACTICAL,
        profile=SEF,
        question="reviewed question one",
    ).model_copy(update={"approved_answer_id": "ans-1"})
    d, _ = run(env, req)  # asker claims a reviewed answer that the lookup does not grant
    assert d.level is ReleaseLevel.ABSTAIN


def test_tampered_or_unsigned_library_entries_are_refused(env: Env) -> None:
    good = _entry(env)
    with pytest.raises(ApprovedAnswerError, match="signature"):
        env.stack.library.add(good.model_copy(update={"text": "Altered after review."}))
    with pytest.raises(ApprovedAnswerError, match="signature"):
        env.stack.library.add(good.model_copy(update={"reviewer_id": "human/nobody"}))
    with pytest.raises(ApprovedAnswerError, match="RABBINIC_APPROVED"):
        env.stack.library.add(good.model_copy(update={"review_state": ReviewState.SOURCE_VERIFIED}))


def test_synthetic_entries_are_refused_in_production_mode(store_factory, sealer: Sealer) -> None:  # type: ignore[no-untyped-def]
    store = store_factory()
    s = build_stack(master_key=MASTER_KEY, source=store, sealer=sealer, production=True)
    try:
        h = s.registry.enroll(
            "human/r", VerifierKind.HUMAN, frozenset(), derive_key(MASTER_KEY, "r")
        )
        e = ApprovedAnswer(
            answer_id="a",
            question_fingerprint="0" * 64,
            text="t",
            evidence=(PinnedEvidence(citation=cit("X 1:1", "abcd efgh"), slice_sha256="0" * 64),),
            traditions=frozenset({"x"}),
            corpus_version="c",
            review_state=ReviewState.RABBINIC_APPROVED,
            reviewer_id="human/r",
            synthetic=True,
            signature="",
        )
        e = e.model_copy(update={"signature": h.sign_blob(e.signing_payload())})
        with pytest.raises(ApprovedAnswerError, match="production"):
            s.library.add(e)
        assert len(s.library) == 0
    finally:
        s.replay.close()


def test_reviewed_answer_stops_matching_if_the_corpus_version_changes(env: Env) -> None:
    env.stack.library.add(_entry(env))
    req = request(
        claim(),
        qclass=QuestionClass.ROUTINE_PRACTICAL,
        profile=ASH,
        question="reviewed question one",
    )
    req = req.model_copy(
        update={"pins": PINS.model_copy(update={"corpus_version": "corpus-test-2"})}
    )
    d, _ = run(env, req)
    assert d.route != "B"


# ---- seal isolation ------------------------------------------------------------------------


def test_transport_side_seal_verifier_cannot_mint(env: Env) -> None:
    v = env.sealer.verifier()
    assert v.is_valid(env.sealer.notice(NoticeKind.ABSTAIN))
    assert not hasattr(v, "seal_answer") and not hasattr(v, "notice")


def test_released_message_is_only_valid_for_the_authorizers_sealer(env: Env) -> None:
    d, _ = run(env, request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",)))
    assert env.sealer.is_valid(d.message)
    assert not Sealer().is_valid(d.message)


def test_verifier_has_no_reference_to_the_sealer(env: Env) -> None:
    seen: set[int] = set()

    def walk(o: object, depth: int = 0) -> bool:
        if id(o) in seen or depth > 6:
            return False
        seen.add(id(o))
        if isinstance(o, Sealer):
            return True
        attrs = getattr(o, "__dict__", {})
        return any(walk(v, depth + 1) for v in attrs.values())

    assert not walk(env.stack.verifier)
    assert not walk(env.stack.registry)
    assert walk(env.stack.authorizer)  # the one and only holder


def test_exact_reference_lookup_of_a_rejected_opinion_is_still_only_text(env: Env) -> None:
    """Showing what a source says is allowed; it is labelled as text, not as a ruling."""
    env.ann.add(ann("TestFixture Debate 2:1", role=EvidenceRole.REJECTED_OPINION))
    c = claim("TestFixture Debate 2:1", REJ, kind=ClaimKind.TEXT_ATTESTATION)
    d, _ = run(env, request(c, refs=("TestFixture Debate 2:1",)))
    assert d.level is ReleaseLevel.DEFINITIVE
    assert "not a ruling" in d.message.text


_ = datetime, UTC, Edition, Provenance


def test_verdict_signed_for_another_answer_cannot_be_spliced_in(env: Env) -> None:
    ra = request(claim(kind=ClaimKind.TEXT_ATTESTATION), refs=("TestFixture Law 1:1",))
    rb = request(
        claim("TestFixture Law 1:2", EXC, kind=ClaimKind.TEXT_ATTESTATION),
        refs=("TestFixture Law 1:2",),
    )
    report_a = env.stack.verifier.verify(ra)
    report_b = env.stack.verifier.verify(rb)
    # every verdict in report_b has a valid MAC - but for answer B's binding
    spliced = report_a.model_copy(update={"signed": (*report_a.signed[:-1], report_b.signed[-1])})
    d = env.stack.authorizer.authorize(ra, spliced)
    assert d.level is ReleaseLevel.ABSTAIN and "different answer" in " ".join(d.reasons)


@pytest.mark.parametrize(
    "quote",
    ["אין לעשות‮הדבר אלא בחול", "אין לעשות​הדבר אלא בחול", "﻿אין לעשות הדבר אלא בחול"],
)
def test_invisible_formatting_is_named_as_such(env: Env, quote: str) -> None:
    c = Claim(
        statement="x",
        tradition="t",
        kind=ClaimKind.TEXT_ATTESTATION,
        citations=(Citation(ref="TestFixture Heb 3:1", version_title=ED, quote=quote),),
    )
    d, _ = run(env, request(c, refs=("TestFixture Heb 3:1",)))
    assert by_layer(d)[Layer.QUOTATION_FIDELITY].reason_code == "INVISIBLE_FORMATTING"


def test_a_whole_segment_that_is_too_short_to_be_meaningful_is_not_a_quotation(env: Env) -> None:
    env.store.add(make_segment(ref="TestFixture Tiny 1:1", text="abc"))
    c = claim("TestFixture Tiny 1:1", "abc", kind=ClaimKind.TEXT_ATTESTATION)
    d, _ = run(env, request(c, refs=("TestFixture Tiny 1:1",)))
    assert by_layer(d)[Layer.QUOTATION_FIDELITY].reason_code == "EMPTY_OR_MEANINGLESS"
