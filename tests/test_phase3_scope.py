"""Phase 3 architect defect: scope matching (regression tests written BEFORE the fix).

Original failures (Phase 2 ``authority/scope.py``), each verified failing before the correction:

1. An unknown fact for an ``excluded_circumstances`` entry was silently treated as "not
   excluded", so ``MATCH`` was returned without ever learning whether the exclusion applies.
2. A custom listed in ``excluded_customs`` that the user had simply not been asked about was
   treated as confirmed absent.
3. ``required & have`` overlap was enough for compatibility: a user declaring authorities
   {A, B} matched a scope reviewed only for {A} although B may disagree on that topic (same for
   traditions and communities, i.e. mixed homes).
"""

from __future__ import annotations

from myrabbi.authority.scope import ProfileSnapshot, ScopeStatus, match_scope
from tests.conftest import PINS
from tests.reviewed_helpers import scope

PV = PINS.authority_policy_version


def prof(**kw: object) -> ProfileSnapshot:
    base: dict[str, object] = {
        "version": "1",
        "traditions": frozenset({"synthetic-t"}),
        "authorities": frozenset({"synthetic-posek-a"}),
    }
    base.update(kw)
    return ProfileSnapshot.build(**base)  # type: ignore[arg-type]


# ---- unknown excluded circumstances are not confirmed absent ---------------------------------------


def test_unknown_excluded_circumstance_is_missing_information_not_a_match() -> None:
    sp = scope(excluded_circumstances=(("illness", "yes"),))
    v = match_scope(sp, prof(), policy_version=PV)
    assert v.status is ScopeStatus.CIRCUMSTANCE_MISSING
    assert "fact:illness" in v.needs


def test_excluded_circumstance_confirmed_absent_matches_and_present_excludes() -> None:
    sp = scope(excluded_circumstances=(("illness", "yes"),))
    assert (
        match_scope(sp, prof().with_circumstances({"illness": "no"}), policy_version=PV).status
        is ScopeStatus.MATCH
    )
    assert (
        match_scope(sp, prof().with_circumstances({"illness": "yes"}), policy_version=PV).status
        is ScopeStatus.EXCLUDED
    )
    unsure = prof().with_circumstances({"illness": "not-sure"})
    assert match_scope(sp, unsure, policy_version=PV).status is ScopeStatus.CIRCUMSTANCE_MISSING


# ---- excluded customs need an explicit denial ------------------------------------------------------


def test_excluded_custom_not_asked_about_is_unknown_not_absent() -> None:
    sp = scope(excluded_customs=frozenset({"custom-x"}))
    v = match_scope(sp, prof(), policy_version=PV)
    assert v.status is ScopeStatus.INSUFFICIENT_PROFILE
    assert "custom:custom-x" in v.needs


def test_other_declared_customs_do_not_prove_an_excluded_custom_absent() -> None:
    sp = scope(excluded_customs=frozenset({"custom-x"}))
    v = match_scope(sp, prof(customs=frozenset({"custom-y"})), policy_version=PV)
    assert v.status is ScopeStatus.INSUFFICIENT_PROFILE


def test_explicitly_denied_excluded_custom_matches_and_declared_one_excludes() -> None:
    sp = scope(excluded_customs=frozenset({"custom-x"}))
    assert (
        match_scope(sp, prof(denied_customs=frozenset({"custom-x"})), policy_version=PV).status
        is ScopeStatus.MATCH
    )
    assert (
        match_scope(sp, prof(customs=frozenset({"custom-x"})), policy_version=PV).status
        is ScopeStatus.EXCLUDED
    )


def test_a_custom_both_declared_and_denied_is_an_unresolved_conflict() -> None:
    sp = scope(excluded_customs=frozenset({"custom-x"}))
    p = prof(customs=frozenset({"custom-x"}), denied_customs=frozenset({"custom-x"}))
    assert match_scope(sp, p, policy_version=PV).status is ScopeStatus.UNRESOLVED_CONFLICT


# ---- overlap is not compatibility -------------------------------------------------------------------


def test_partial_authority_overlap_is_an_unresolved_conflict_not_a_match() -> None:
    sp = scope(primary_authorities=frozenset({"synthetic-posek-a"}))
    p = prof(authorities=frozenset({"synthetic-posek-a", "synthetic-posek-b"}))
    v = match_scope(sp, p, policy_version=PV)
    assert v.status is ScopeStatus.UNRESOLVED_CONFLICT
    assert any("AUTHORITIES" in r for r in v.reasons)
    assert any(n.startswith("topic-authority:") for n in v.needs)  # the user can resolve it


def test_a_scope_covering_every_declared_authority_still_matches() -> None:
    sp = scope(primary_authorities=frozenset({"synthetic-posek-a", "synthetic-posek-b"}))
    p = prof(authorities=frozenset({"synthetic-posek-a", "synthetic-posek-b"}))
    assert match_scope(sp, p, policy_version=PV).status is ScopeStatus.MATCH


def test_a_topic_specific_authority_resolves_the_general_authority_overlap() -> None:
    sp = scope(primary_authorities=frozenset({"synthetic-posek-a"}))
    p = prof(
        authorities=frozenset({"synthetic-posek-a", "synthetic-posek-b"}),
        topic_authorities={"synthetic-topic": frozenset({"synthetic-posek-a"})},
    )
    assert match_scope(sp, p, policy_version=PV).status is ScopeStatus.MATCH


def test_mixed_traditions_are_not_covered_by_a_single_tradition_scope() -> None:
    sp = scope(
        traditions=frozenset({"synthetic-t"}),
        communities=frozenset({"synthetic-community-x"}),
    )
    p = prof(
        traditions=frozenset({"synthetic-t", "synthetic-u"}),
        communities=frozenset({"synthetic-community-x"}),
    )
    assert match_scope(sp, p, policy_version=PV).status is ScopeStatus.UNRESOLVED_CONFLICT


def test_multiple_communities_not_all_covered_is_an_unresolved_conflict() -> None:
    sp = scope(communities=frozenset({"synthetic-community-x"}))
    p = prof(communities=frozenset({"synthetic-community-x", "synthetic-community-y"}))
    assert match_scope(sp, p, policy_version=PV).status is ScopeStatus.UNRESOLVED_CONFLICT


def test_explicit_conflict_outranks_overlap_and_missing_information() -> None:
    sp = scope(primary_authorities=frozenset({"synthetic-posek-a"}))
    p = prof(authorities=frozenset({"synthetic-posek-z"}))
    assert match_scope(sp, p, policy_version=PV).status is ScopeStatus.NO_MATCH


def test_unresolved_conflict_never_authorises_a_reviewed_answer() -> None:
    """The library must escalate, not match and not merely ask for more of the same."""
    from myrabbi.pipeline.processor import question_fingerprint
    from myrabbi.reviewed import LookupStatus, ReviewedAnswerLibrary, ReviewerDirectory
    from tests.reviewed_helpers import enroll, entry

    d = ReviewerDirectory(production=False)
    lib = ReviewedAnswerLibrary(d, production=False)
    k = enroll(d, "human/r1")
    lib.add(entry(k, "human/r1"))
    p = prof(authorities=frozenset({"synthetic-posek-a", "synthetic-posek-b"}))
    out = lib.resolve(
        question_fingerprint("reviewed question one"),
        p,
        corpus_version=PINS.corpus_version,
        policy_version=PV,
    )
    assert out.status is LookupStatus.NOT_APPLICABLE
    assert out.entry is None
