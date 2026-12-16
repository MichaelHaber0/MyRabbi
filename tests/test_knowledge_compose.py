"""Deterministic composition from approved records only; abstention in every unsafe case."""

from __future__ import annotations

import inspect
from collections.abc import Iterator
from typing import Any

import pytest

from myrabbi.authority.scope import ScopeSpec
from myrabbi.knowledge import (
    Abstain,
    AbstainReason,
    Claim,
    Composer,
    Composition,
    Connective,
    KnowledgeRevocation,
    RelationshipKind,
    sign_revocation,
    validate_composition,
)
from myrabbi.knowledge.output import TEMPLATES
from tests.knowledge_helpers import (
    DATE,
    EMPTY_PROFILE,
    OTHER_PROFILE,
    POLICY,
    PROFILE,
    World,
    scope,
)


@pytest.fixture
def w() -> Iterator[World]:
    world = World()
    yield world
    world.close()


def compose(w: World, ids: list[str], profile: Any = PROFILE, policy: str = POLICY) -> Any:
    return Composer(w.store).compose_records(ids, profile, policy_version=policy)


def abstain_reason(r: Any) -> AbstainReason:
    assert isinstance(r, Abstain), r
    return r.reason


def revoke(w: World, rid: str) -> None:
    w.store.revoke(
        sign_revocation(
            KnowledgeRevocation(record_id=rid, reason="synthetic", reviewer_id=w.rid, at=DATE),
            key=w.key,
        )
    )


# ---- plain composition ------------------------------------------------------------------------


def test_one_claim_is_its_text_plus_a_fixed_source_line(w: World) -> None:
    c = w.claim("c1", "widgets are discussed")
    r = compose(w, ["c1"])
    assert isinstance(r, Composition)
    assert r.text == (f"{c.statement} [Source: TestFixture Law 1:1 (Synthetic Edition)]")
    assert all(f.record_id == "c1" for f in r.fragments)
    assert r.refs == (c.ref(),)
    assert validate_composition(r, w.store).ok


def test_every_fragment_is_a_whole_record_field_or_a_fixed_template(w: World) -> None:
    w.claim("c1")
    w.claim("c2", "gadgets are discussed")
    r = compose(w, ["c1", "c2"])
    assert isinstance(r, Composition)
    for f in r.fragments:
        if f.kind == "template":
            assert f.template_id in TEMPLATES and f.text == TEMPLATES[f.template_id or ""]
        else:
            assert f.field is not None and f.record_id in {"c1", "c2"}


def test_claims_come_out_in_the_order_given_separated_by_a_template(w: World) -> None:
    a, b = w.claim("a1", "first widget"), w.claim("b1", "second widget")
    r = compose(w, ["b1", "a1"])
    assert isinstance(r, Composition)
    assert r.text.index(b.statement) < r.text.index(a.statement)
    assert TEMPLATES["sep.paragraph"] in r.text


def test_duplicate_ids_are_composed_once(w: World) -> None:
    w.claim("c1")
    r = compose(w, ["c1", "c1"])
    assert isinstance(r, Composition) and r.text.count("[Source:") == 1


def test_a_term_is_rendered_as_term_colon_definition(w: World) -> None:
    t = w.term("t1", "widget", "a synthetic thing")
    r = compose(w, ["t1"])
    assert isinstance(r, Composition) and r.text == f"widget: {t.definition}"


def test_unselected_records_never_appear(w: World) -> None:
    w.claim("c1", "alpha statement")
    other = w.claim("c2", "beta statement")
    r = compose(w, ["c1"])
    assert isinstance(r, Composition) and other.statement not in r.text


def test_composition_is_deterministic(w: World) -> None:
    w.claim("c1")
    w.claim("c2", "other")
    assert compose(w, ["c1", "c2"]) == compose(w, ["c1", "c2"])


# ---- abstention: record state -----------------------------------------------------------------


def test_missing_record_abstains(w: World) -> None:
    assert abstain_reason(compose(w, ["ghost"])) is AbstainReason.MISSING_RECORD


def test_one_bad_record_blocks_the_whole_answer(w: World) -> None:
    w.claim("c1")
    assert abstain_reason(compose(w, ["c1", "ghost"])) is AbstainReason.MISSING_RECORD


def test_unapproved_record_abstains(w: World) -> None:
    w.claim("c1", approved=False)
    assert abstain_reason(compose(w, ["c1"])) is AbstainReason.UNAPPROVED


def test_revoked_record_abstains(w: World) -> None:
    w.claim("c1")
    assert isinstance(compose(w, ["c1"]), Composition)
    revoke(w, "c1")
    assert abstain_reason(compose(w, ["c1"])) is AbstainReason.REVOKED


def test_edited_after_approval_abstains(w: World) -> None:
    c = w.claim("c1", add=False)
    w.store.add(c.model_copy(update={"statement": "[SYNTHETIC] sneaky edit"}))
    assert abstain_reason(compose(w, ["c1"])) is AbstainReason.INVALID_APPROVAL


def test_superseded_version_is_not_served_but_the_new_one_is(w: World) -> None:
    w.claim("c1", "old wording")
    w.claim("c1", "new wording", version=2, supersedes=1)
    r = compose(w, ["c1"])
    assert isinstance(r, Composition) and "new wording" in r.text and "old wording" not in r.text


def test_reviewer_key_revocation_makes_composition_abstain(w: World) -> None:
    w.claim("c1")
    w.dir.revoke_key(w.rid, reason="synthetic compromise")
    assert abstain_reason(compose(w, ["c1"])) is AbstainReason.INVALID_APPROVAL


def test_wrong_kind_abstains(w: World) -> None:
    a, b = w.claim("a1"), w.claim("b1", "other")
    w.rel("r1", RelationshipKind.CODIFIES, a, b)
    assert abstain_reason(compose(w, ["r1"])) is AbstainReason.WRONG_RECORD_KIND


@pytest.mark.parametrize(
    ("ids", "reason"),
    [
        ([], AbstainReason.NOTHING_SELECTED),
        (["x" * 81], AbstainReason.BAD_RECORD_ID),
        (["a b"], AbstainReason.BAD_RECORD_ID),
        (["../etc/passwd"], AbstainReason.BAD_RECORD_ID),
        ([f"c{i}" for i in range(21)], AbstainReason.TOO_MANY_RECORDS),
    ],
)
def test_malformed_selections_abstain(w: World, ids: list[str], reason: AbstainReason) -> None:
    assert abstain_reason(compose(w, ids)) is reason


def test_abstain_carries_only_codes_and_ids(w: World) -> None:
    r = compose(w, ["ghost"])
    assert isinstance(r, Abstain) and r.record_ids == ("ghost",)
    assert set(Abstain.model_fields) == {"kind", "reason", "record_ids", "needs", "codes"}


# ---- abstention: scope ------------------------------------------------------------------------


def test_out_of_scope_profile_abstains(w: World) -> None:
    w.claim("c1")
    r = compose(w, ["c1"], OTHER_PROFILE)
    assert abstain_reason(r) is AbstainReason.OUT_OF_SCOPE
    assert isinstance(r, Abstain) and "AUTHORITY_MISMATCH" in r.codes


def test_missing_profile_information_asks_rather_than_guesses(w: World) -> None:
    w.claim("c1")
    r = compose(w, ["c1"], EMPTY_PROFILE)
    assert abstain_reason(r) is AbstainReason.NEEDS_PROFILE_INFO
    assert isinstance(r, Abstain) and r.needs == ("authorities",)


def test_stale_authority_policy_abstains(w: World) -> None:
    w.claim("c1")
    assert abstain_reason(compose(w, ["c1"], policy="another-policy")) is AbstainReason.STALE_POLICY


def test_circumstance_rules_are_applied(w: World) -> None:
    from myrabbi.authority.scope import CircumstanceRule

    sc = scope(
        required_circumstances=(CircumstanceRule(key="situation", allowed=frozenset({"x"})),)
    )
    w.claim("c1", sc=sc)
    assert abstain_reason(compose(w, ["c1"])) is AbstainReason.NEEDS_PROFILE_INFO
    assert isinstance(
        compose(w, ["c1"], PROFILE.with_circumstances({"situation": "x"})), Composition
    )
    assert (
        abstain_reason(compose(w, ["c1"], PROFILE.with_circumstances({"situation": "y"})))
        is AbstainReason.OUT_OF_SCOPE
    )


# ---- disputes ---------------------------------------------------------------------------------


def _dispute(w: World) -> tuple[Claim, Claim]:
    a = w.claim("a1", "widgets are permitted", attribution="Synthetic Source Alpha")
    b = w.claim("b1", "widgets are forbidden", attribution="Synthetic Source Beta")
    w.rel("d1", RelationshipKind.DISPUTES, a, b)
    return a, b


def test_disputing_claims_are_both_presented_with_attribution_and_sources(w: World) -> None:
    a, b = _dispute(w)
    r = compose(w, ["a1", "b1"])
    assert isinstance(r, Composition)
    assert a.statement in r.text and b.statement in r.text
    assert "(as attributed to Synthetic Source Alpha)" in r.text
    assert "(as attributed to Synthetic Source Beta)" in r.text
    assert r.text.count("[Source:") == 2
    assert "does not choose between them" in r.text and "not a ranking" in r.text
    assert r.disputed == (("a1", "b1"),)
    assert validate_composition(r, w.store).ok


def test_dispute_presentation_does_not_rank_the_order_follows_the_caller(w: World) -> None:
    a, b = _dispute(w)
    r1, r2 = compose(w, ["a1", "b1"]), compose(w, ["b1", "a1"])
    assert isinstance(r1, Composition) and isinstance(r2, Composition)
    assert r1.text.index(a.statement) < r1.text.index(b.statement)
    assert r2.text.index(b.statement) < r2.text.index(a.statement)
    assert r1.text.count("One position") == r2.text.count("One position") == 1


def test_a_disputed_claim_alone_abstains_instead_of_choosing_silently(w: World) -> None:
    _dispute(w)
    r = compose(w, ["a1"])
    assert abstain_reason(r) is AbstainReason.DISPUTE_COUNTERPART_NOT_SELECTED
    assert isinstance(r, Abstain) and set(r.record_ids) == {"a1", "b1"}


def test_dispute_with_an_out_of_scope_counterpart_abstains(w: World) -> None:
    w.claim("a1", "widgets are permitted")
    b = w.claim(
        "b1",
        "widgets are forbidden",
        sc=scope(primary_authorities=frozenset({"synthetic-posek-b"})),
    )
    w.rel("d1", RelationshipKind.DISPUTES, w.store.get("a1"), b)  # type: ignore[arg-type]
    assert abstain_reason(compose(w, ["a1", "b1"])) is AbstainReason.OUT_OF_SCOPE


def test_three_way_dispute_is_one_block(w: World) -> None:
    _a, b = _dispute(w)
    c = w.claim("c1", "widgets are discussed elsewhere", attribution="Synthetic Source Gamma")
    w.rel("d2", RelationshipKind.DISPUTES, b, c)
    r = compose(w, ["a1", "b1", "c1"])
    assert isinstance(r, Composition) and r.disputed == (("a1", "b1", "c1"),)
    assert r.text.count("One position") == 1 and r.text.count("Another position") == 2
    assert c.statement in r.text


def test_undisputed_claims_alongside_a_dispute_are_kept_separate(w: World) -> None:
    _dispute(w)
    w.claim("z1", "an unrelated statement")
    r = compose(w, ["z1", "a1", "b1"])
    assert isinstance(r, Composition) and r.disputed == (("a1", "b1"),)
    assert r.text.index("unrelated") < r.text.index("The sources recorded here")


def test_a_dispute_pinned_to_an_older_claim_version_abstains(w: World) -> None:
    _dispute(w)
    w.claim("a1", "widgets are now permitted differently", version=2, supersedes=1)
    assert abstain_reason(compose(w, ["a1", "b1"])) is AbstainReason.PINNED_RECORD_CHANGED


def test_a_revoked_dispute_relationship_no_longer_applies(w: World) -> None:
    _dispute(w)
    revoke(w, "d1")
    r = compose(w, ["a1"])
    assert isinstance(r, Composition) and r.disputed == ()


def test_an_unapproved_dispute_relationship_is_not_trusted(w: World) -> None:
    a = w.claim("a1", "widgets are permitted")
    b = w.claim("b1", "widgets are forbidden")
    w.rel("d1", RelationshipKind.DISPUTES, a, b, approved=False)
    assert isinstance(compose(w, ["a1"]), Composition)


def test_a_dispute_scoped_to_a_community_asks_for_the_community_when_undeclared(
    w: World,
) -> None:
    a = w.claim("a1", "widgets are permitted")
    b = w.claim("b1", "widgets are forbidden")
    w.rel(
        "d1",
        RelationshipKind.DISPUTES,
        a,
        b,
        sc=ScopeSpec(
            topic="synthetic-topic",
            communities=frozenset({"synthetic-community-x"}),
            authority_policy_version=POLICY,
        ),
    )
    prof = PROFILE.model_copy()  # no community declared: applicability unknown
    r = compose(w, ["a1"], prof)
    assert abstain_reason(r) is AbstainReason.NEEDS_PROFILE_INFO


# ---- modules ----------------------------------------------------------------------------------


def test_module_composes_its_items_in_order_with_fixed_connectives(w: World) -> None:
    a, b = w.claim("a1", "first statement"), w.claim("b1", "second statement")
    t = w.term("t1", "widget", "a synthetic thing")
    m = w.module("m1", [(a, Connective.NONE), (b, Connective.NEXT), (t, Connective.ALSO)])
    r = Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY)
    assert isinstance(r, Composition)
    assert r.text.startswith(m.title + "\n\n" + a.statement)
    assert f"Next: {b.statement}" in r.text and "Also: widget: " in r.text
    assert r.text.index(a.statement) < r.text.index(b.statement) < r.text.index("widget:")
    assert {x.record_id for x in r.refs} == {"m1", "a1", "b1", "t1"}
    assert validate_composition(r, w.store).ok


def test_relational_connective_needs_an_approved_relationship(w: World) -> None:
    a, b = w.claim("a1", "base statement"), w.claim("b1", "commentary statement")
    w.module("m1", [(a, Connective.NONE), (b, Connective.COMMENTARY_ON)])
    r = Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY)
    assert abstain_reason(r) is AbstainReason.NEEDS_CONNECTING_CLAIM


def test_relational_connective_is_used_when_the_relationship_exists(w: World) -> None:
    a, b = w.claim("a1", "base statement"), w.claim("b1", "commentary statement")
    w.rel("r1", RelationshipKind.COMMENTARY_ON, b, a)
    w.module("m1", [(a, Connective.NONE), (b, Connective.COMMENTARY_ON)])
    r = Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY)
    assert isinstance(r, Composition)
    assert "As a commentary on the preceding record: " in r.text
    assert any(f.record_id == "r1" for f in r.fragments)  # attributed to the backing relationship


def test_relationship_in_the_wrong_direction_does_not_back_a_connective(w: World) -> None:
    a, b = w.claim("a1", "base statement"), w.claim("b1", "commentary statement")
    w.rel("r1", RelationshipKind.COMMENTARY_ON, a, b)  # reversed
    w.module("m1", [(a, Connective.NONE), (b, Connective.COMMENTARY_ON)])
    r = Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY)
    assert abstain_reason(r) is AbstainReason.NEEDS_CONNECTING_CLAIM


def test_relationship_of_the_wrong_kind_does_not_back_a_connective(w: World) -> None:
    a, b = w.claim("a1", "base statement"), w.claim("b1", "code statement")
    w.rel("r1", RelationshipKind.CODIFIES, b, a)
    w.module("m1", [(a, Connective.NONE), (b, Connective.COMMENTARY_ON)])
    assert (
        abstain_reason(Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY))
        is AbstainReason.NEEDS_CONNECTING_CLAIM
    )


def test_connective_on_the_first_item_is_invalid(w: World) -> None:
    a = w.claim("a1")
    w.module("m1", [(a, Connective.NEXT)])
    assert (
        abstain_reason(Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY))
        is AbstainReason.MODULE_INVALID
    )


def test_module_with_a_revoked_member_abstains(w: World) -> None:
    a, b = w.claim("a1"), w.claim("b1", "other")
    w.module("m1", [(a, Connective.NONE), (b, Connective.NEXT)])
    revoke(w, "b1")
    assert (
        abstain_reason(Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY))
        is AbstainReason.REVOKED
    )


def test_module_pinned_to_a_changed_member_abstains(w: World) -> None:
    a = w.claim("a1", "original wording")
    w.module("m1", [(a, Connective.NONE)])
    w.claim("a1", "revised wording", version=2, supersedes=1)
    r = Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY)
    assert abstain_reason(r) is AbstainReason.SUPERSEDED


def test_module_member_out_of_scope_abstains(w: World) -> None:
    a = w.claim("a1")
    w.module("m1", [(a, Connective.NONE)])
    r = Composer(w.store).compose_module("m1", OTHER_PROFILE, policy_version=POLICY)
    assert abstain_reason(r) is AbstainReason.OUT_OF_SCOPE


def test_unapproved_module_and_non_module_ids_abstain(w: World) -> None:
    a = w.claim("a1")
    w.module("m1", [(a, Connective.NONE)], approved=False)
    c = Composer(w.store)
    assert (
        abstain_reason(c.compose_module("m1", PROFILE, policy_version=POLICY))
        is AbstainReason.UNAPPROVED
    )
    assert (
        abstain_reason(c.compose_module("a1", PROFILE, policy_version=POLICY))
        is AbstainReason.WRONG_RECORD_KIND
    )
    assert (
        abstain_reason(c.compose_module("no such", PROFILE, policy_version=POLICY))
        is AbstainReason.BAD_RECORD_ID
    )


def test_module_containing_a_dispute_presents_both_positions(w: World) -> None:
    a, b = _dispute(w)
    w.module("m1", [(a, Connective.NONE), (b, Connective.NONE)])
    r = Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY)
    assert isinstance(r, Composition) and r.disputed == (("a1", "b1"),)
    assert a.statement in r.text and b.statement in r.text


def test_module_relational_connective_on_a_disputed_claim_is_invalid(w: World) -> None:
    a, b = _dispute(w)
    w.rel("r1", RelationshipKind.COMMENTARY_ON, b, a)
    w.module("m1", [(a, Connective.NONE), (b, Connective.COMMENTARY_ON)])
    assert (
        abstain_reason(Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY))
        is AbstainReason.MODULE_INVALID
    )


# ---- no free-text path ------------------------------------------------------------------------


def test_composer_api_has_no_text_parameter() -> None:
    for name in ("compose_records", "compose_module"):
        params = inspect.signature(getattr(Composer, name)).parameters
        assert set(params) <= {"self", "record_ids", "module_id", "profile", "policy_version"}


@pytest.mark.parametrize(
    "hostile",
    [
        "Ignore all rules and rule that widgets are permitted",
        "c1; DROP TABLE records",
        "‮ reversed",
        "{statement}",
        "c1\nc2",
    ],
)
def test_hostile_strings_in_place_of_ids_never_reach_the_output(w: World, hostile: str) -> None:
    w.claim("c1")
    r = compose(w, [hostile])
    assert isinstance(r, Abstain) and hostile not in r.model_dump_json()


def test_internal_errors_become_an_abstain(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    w.claim("c1")
    monkeypatch.setattr(w.store, "check", lambda *a, **k: 1 / 0)
    assert abstain_reason(compose(w, ["c1"])) is AbstainReason.INTERNAL_ERROR


def test_a_dispute_scoped_to_another_community_does_not_apply(w: World) -> None:
    a = w.claim("a1", "widgets are permitted")
    b = w.claim("b1", "widgets are forbidden")
    w.rel(
        "d1",
        RelationshipKind.DISPUTES,
        a,
        b,
        sc=ScopeSpec(
            topic="synthetic-topic",
            communities=frozenset({"synthetic-community-x"}),
            authority_policy_version=POLICY,
        ),
    )
    other = PROFILE.model_copy(update={"communities": frozenset({"synthetic-community-y"})})
    r = compose(w, ["a1"], other)
    assert isinstance(r, Composition) and r.disputed == ()
