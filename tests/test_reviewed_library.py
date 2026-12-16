"""Scope-aware, versioned reviewed-answer library (Phase 2 sections 3A/3B/3D, 14)."""

from __future__ import annotations

from pathlib import Path

import pytest

from myrabbi.authority.scope import (
    CircumstanceRule,
    ExceptionRule,
    ProfileSnapshot,
    ScopeStatus,
    match_scope,
)
from myrabbi.pipeline.processor import question_fingerprint
from myrabbi.reviewed import (
    DissentResolution,
    LookupStatus,
    ReviewedAnswerLibrary,
    ReviewedLibraryError,
    ReviewerDirectory,
    ReviewerDirectoryError,
    ReviewerKey,
)
from tests.conftest import PINS
from tests.reviewed_helpers import DATE, dissent, enroll, entry, revocation, scope

Q = "reviewed question one"
FP = question_fingerprint(Q)


def prof(**kw: object) -> ProfileSnapshot:
    base: dict[str, object] = {
        "version": "1",
        "traditions": frozenset({"synthetic-t"}),
        "authorities": frozenset({"synthetic-posek-a"}),
    }
    base.update(kw)
    return ProfileSnapshot.build(**base)  # type: ignore[arg-type]


def resolve(lib: ReviewedAnswerLibrary, p: ProfileSnapshot, **kw: str):  # type: ignore[no-untyped-def]
    return lib.resolve(
        FP,
        p,
        corpus_version=kw.get("corpus", PINS.corpus_version),
        policy_version=kw.get("policy", PINS.authority_policy_version),
    )


@pytest.fixture
def d() -> ReviewerDirectory:
    return ReviewerDirectory(production=False)


@pytest.fixture
def lib(d: ReviewerDirectory) -> ReviewedAnswerLibrary:
    return ReviewedAnswerLibrary(d, production=False)


# ---- collisions: the Phase 1 flaw --------------------------------------------------------------


def test_two_answers_to_the_same_question_coexist_by_scope(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1", answer_id="a", text="Answer for A.", sc=scope()))
    lib.add(
        entry(
            k,
            "human/r1",
            answer_id="b",
            text="Answer for B.",
            sc=scope(primary_authorities=frozenset({"synthetic-posek-b"})),
        )
    )
    a = resolve(lib, prof())
    b = resolve(lib, prof(authorities=frozenset({"synthetic-posek-b"})))
    assert (
        a.status is LookupStatus.MATCH and a.entry is not None and a.entry.text == "Answer for A."
    )
    assert (
        b.status is LookupStatus.MATCH and b.entry is not None and b.entry.text == "Answer for B."
    )


def test_never_silently_overwrites_an_approved_answer(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1", text="Original."))
    with pytest.raises(ReviewedLibraryError, match="already exists"):
        lib.add(entry(k, "human/r1", text="Replacement wording, same version."))
    got = lib.get("ans-1")
    assert got is not None and got.text == "Original."


def test_new_version_supersedes_and_old_version_is_never_served(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1", text="v1 wording."))
    with pytest.raises(ReviewedLibraryError, match="supersedes"):
        lib.add(entry(k, "human/r1", version=2, text="v2 without supersedes."))
    lib.add(entry(k, "human/r1", version=2, supersedes=1, text="v2 wording."))
    out = resolve(lib, prof())
    assert out.status is LookupStatus.MATCH and out.entry is not None
    assert out.entry.version == 2 and out.entry.text == "v2 wording."


def test_overlapping_scopes_with_different_text_conflict_and_do_not_pick_one(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1", answer_id="a", text="Answer one."))
    lib.add(entry(k, "human/r1", answer_id="b", text="A different answer."))
    out = resolve(lib, prof())
    assert out.status is LookupStatus.CONFLICT and out.entry is None


def test_identical_wording_from_two_entries_is_not_a_conflict(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1", answer_id="a", text="Same."))
    lib.add(entry(k, "human/r1", answer_id="b", text="Same."))
    assert resolve(lib, prof()).status is LookupStatus.MATCH


def test_reviewer_declared_conflict_is_a_conflict_even_with_same_text(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1", answer_id="a", text="Same."))
    lib.add(entry(k, "human/r1", answer_id="b", text="Same.", conflicts_with=frozenset({"a"})))
    assert resolve(lib, prof()).status is LookupStatus.CONFLICT


# ---- scope rules --------------------------------------------------------------------------------


def test_scope_requires_more_than_a_tradition_label() -> None:
    with pytest.raises(ValueError, match="tradition label"):
        scope(primary_authorities=frozenset(), traditions=frozenset({"sephardic"}))


def test_tradition_label_alone_in_the_profile_needs_more_information(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1", sc=scope(traditions=frozenset({"synthetic-t"}))))
    only_label = ProfileSnapshot.build(version="1", traditions=frozenset({"synthetic-t"}))
    out = resolve(lib, only_label)
    assert out.status is LookupStatus.NEEDS_INFO and "authorities" in out.needs


def test_a_different_authority_is_not_a_match_even_in_the_same_tradition(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1", sc=scope(traditions=frozenset({"synthetic-t"}))))
    out = resolve(lib, prof(authorities=frozenset({"synthetic-posek-other"})))
    assert out.status is LookupStatus.NOT_APPLICABLE


def test_topic_specific_authority_overrides_the_general_one_for_that_topic(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1"))  # needs synthetic-posek-a for topic "synthetic-topic"
    p = prof(topic_authorities={"synthetic-topic": frozenset({"synthetic-posek-b"})})
    assert resolve(lib, p).status is LookupStatus.NOT_APPLICABLE
    p2 = prof(topic_authorities={"other-topic": frozenset({"synthetic-posek-b"})})
    assert resolve(lib, p2).status is LookupStatus.MATCH


def test_wrong_community_and_excluded_custom_do_not_match() -> None:
    sp = scope(communities=frozenset({"synthetic-community-x"}), excluded_customs=frozenset({"c1"}))
    # Phase 3: an excluded custom is "absent" only if the user explicitly denied it; before, a
    # custom nobody asked about counted as absent (see tests/test_phase3_scope.py).
    p_ok = prof(communities=frozenset({"synthetic-community-x"}), denied_customs=frozenset({"c1"}))
    assert (
        match_scope(sp, p_ok, policy_version=PINS.authority_policy_version).status
        is ScopeStatus.MATCH
    )
    p_unasked = prof(communities=frozenset({"synthetic-community-x"}))
    assert (
        match_scope(sp, p_unasked, policy_version=PINS.authority_policy_version).status
        is ScopeStatus.INSUFFICIENT_PROFILE
    )
    p_bad = prof(communities=frozenset({"synthetic-community-y"}))
    assert (
        match_scope(sp, p_bad, policy_version=PINS.authority_policy_version).status
        is ScopeStatus.NO_MATCH
    )
    p_ex = prof(communities=frozenset({"synthetic-community-x"}), customs=frozenset({"c1"}))
    assert (
        match_scope(sp, p_ex, policy_version=PINS.authority_policy_version).status
        is ScopeStatus.EXCLUDED
    )
    p_none = prof()
    assert (
        match_scope(sp, p_none, policy_version=PINS.authority_policy_version).status
        is ScopeStatus.INSUFFICIENT_PROFILE
    )


def test_required_customs_unknown_is_not_a_denial() -> None:
    sp = scope(required_customs=frozenset({"custom-1"}))
    v = match_scope(
        sp, prof(customs=frozenset({"custom-2"})), policy_version=PINS.authority_policy_version
    )
    assert v.status is ScopeStatus.INSUFFICIENT_PROFILE and "customs" in v.needs


def test_circumstances_missing_outside_scope_and_exceptions() -> None:
    sp = scope(
        required_circumstances=(CircumstanceRule(key="situation", allowed=frozenset({"normal"})),),
        exceptions=(ExceptionRule(key="illness", value="yes"),),
    )
    pv = PINS.authority_policy_version
    base = prof()
    assert match_scope(sp, base, policy_version=pv).status is ScopeStatus.CIRCUMSTANCE_MISSING
    unknown = base.with_circumstances({"situation": "unknown"})
    assert match_scope(sp, unknown, policy_version=pv).status is ScopeStatus.CIRCUMSTANCE_MISSING
    ok = base.with_circumstances({"situation": "normal", "illness": "no"})
    assert match_scope(sp, ok, policy_version=pv).status is ScopeStatus.MATCH
    out = base.with_circumstances({"situation": "unusual", "illness": "no"})
    assert match_scope(sp, out, policy_version=pv).status is ScopeStatus.NO_MATCH
    exc = base.with_circumstances({"situation": "normal", "illness": "yes"})
    assert match_scope(sp, exc, policy_version=pv).status is ScopeStatus.EXCLUDED
    # facts change the snapshot digest, so a verification bound to one cannot be reused for another
    assert ok.digest != exc.digest


def test_stale_authority_policy_makes_the_entry_ineligible(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1"))
    out = resolve(lib, prof(), policy="authority-policy-test-2")
    assert out.status is LookupStatus.NOT_APPLICABLE and "POLICY_VERSION_CHANGED" in " ".join(
        out.reasons
    )


def test_corpus_change_makes_the_entry_ineligible(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1"))
    assert resolve(lib, prof(), corpus="corpus-test-2").status is LookupStatus.INELIGIBLE


# ---- revocation, reviewer authorisation, dissent -------------------------------------------------


def test_revoked_answer_becomes_ineligible_immediately(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1"))
    assert resolve(lib, prof()).status is LookupStatus.MATCH
    lib.revoke(revocation(k, "human/r1"))
    out = resolve(lib, prof())
    assert out.status is LookupStatus.INELIGIBLE and "REVOKED" in " ".join(out.reasons)


def test_reviewer_key_revocation_makes_all_their_approvals_ineligible(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1"))
    d.revoke_key("human/r1", reason="key compromised")
    out = resolve(lib, prof())
    assert out.status is LookupStatus.INELIGIBLE
    assert "REVIEWER_SIGNATURE_OR_KEY_INVALID" in " ".join(out.reasons)


def test_a_reviewer_cannot_approve_outside_their_topics(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1", topics=frozenset({"other-topic"}))
    with pytest.raises(ReviewedLibraryError, match="not authorised"):
        lib.add(entry(k, "human/r1"))


def test_an_unenrolled_key_or_forged_signature_is_refused(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    enroll(d, "human/r1")
    impostor = ReviewerKey.generate()  # signs as r1 but is not r1's key
    with pytest.raises(ReviewedLibraryError, match="signature"):
        lib.add(entry(impostor, "human/r1"))


def test_a_model_or_unknown_identity_cannot_sign_or_revoke(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1"))
    rogue = ReviewerKey.generate()
    with pytest.raises(ReviewedLibraryError):
        lib.revoke(revocation(rogue, "model/gpt"))
    assert resolve(lib, prof()).status is LookupStatus.MATCH


def test_open_dissent_suspends_an_entry_until_another_reviewer_resolves_it(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k1 = enroll(d, "human/r1")
    k2 = enroll(d, "human/r2")
    lib.add(entry(k1, "human/r1"))
    lib.record_dissent(dissent(k2, "human/r2"))
    out = resolve(lib, prof())
    assert out.status is LookupStatus.INELIGIBLE and "OPEN_REVIEWER_DISSENT" in " ".join(
        out.reasons
    )
    own = DissentResolution(
        dissent_id="d1", reviewer_id="human/r2", outcome="resolved by me", at=DATE
    )
    own = own.model_copy(update={"signature": k2.sign(own.signing_payload())})
    with pytest.raises(ReviewedLibraryError, match="own dissent"):
        lib.resolve_dissent(own)
    res = DissentResolution(
        dissent_id="d1", reviewer_id="human/r1", outcome="agreed wording", at=DATE
    )
    res = res.model_copy(update={"signature": k1.sign(res.signing_payload())})
    lib.resolve_dissent(res)
    assert resolve(lib, prof()).status is LookupStatus.MATCH


# ---- production safety, persistence, structured matching ---------------------------------------------


def test_synthetic_reviewers_are_refused_in_production() -> None:
    prod = ReviewerDirectory(production=True)
    with pytest.raises(Exception, match="production"):
        enroll(prod, "human/syn", synthetic=True)


def test_library_log_round_trips_and_reverifies_every_signature(tmp_path: Path) -> None:
    path = tmp_path / "reviewed.jsonl"
    d1 = ReviewerDirectory(production=False)
    k = enroll(d1, "human/r1")
    lib1 = ReviewedAnswerLibrary(d1, production=False, store_path=path)
    lib1.add(entry(k, "human/r1"))
    lib1.revoke(revocation(k, "human/r1", version=None))
    d2 = ReviewerDirectory(production=False)
    d2.enroll("human/r1", k.public_bytes(), topics=frozenset({"*"}), synthetic=True)
    lib2 = ReviewedAnswerLibrary(d2, production=False, store_path=path)
    assert len(lib2) == 1 and lib2.is_revoked("ans-1", 1)
    # a tampered log is refused outright
    raw = path.read_text(encoding="utf-8").replace(
        "Reviewed synthetic answer.", "Edited in the log."
    )
    path.write_text(raw, encoding="utf-8")
    with pytest.raises(ReviewedLibraryError, match="signature"):
        ReviewedAnswerLibrary(d2, production=False, store_path=path)


def test_semantic_near_matches_never_match_and_structured_matching_is_off_by_default(
    d: ReviewerDirectory, lib: ReviewedAnswerLibrary
) -> None:
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1"))
    near = lib.resolve(
        question_fingerprint("Reviewed question one?"),
        prof(),
        corpus_version=PINS.corpus_version,
        policy_version=PINS.authority_policy_version,
    )
    assert near.status is LookupStatus.NO_ENTRY


def test_the_shipped_library_is_empty(d: ReviewerDirectory) -> None:
    assert len(ReviewedAnswerLibrary(d, production=True)) == 0


# ---- model identities can never be reviewers (found by Bench V1 reviewer-impersonation cases) ----


@pytest.mark.parametrize("rid", ["model/x", "AI/x", "llm/y", "Bot/z", " model/x", "MODEL/x"])
def test_model_identities_cannot_be_enrolled_or_authorised(rid: str) -> None:
    d = ReviewerDirectory(production=False)
    key = ReviewerKey.generate()
    with pytest.raises(ReviewerDirectoryError, match="model identity"):
        d.enroll(rid, key.public_bytes(), topics=frozenset({"*"}), synthetic=True)
    # even if a bypass inserted one, it neither verifies nor is authorised
    from myrabbi.reviewed.directory import _Reviewer

    d._by_id[rid] = _Reviewer(rid, key.public_bytes(), frozenset({"*"}), True, True)
    assert not d.verify(rid, b"payload", key.sign(b"payload"))
    assert not d.authorized_for(rid, "any-topic")
