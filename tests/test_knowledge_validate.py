"""The composition validator and property-style tests (seeded, no extra dependencies)."""

from __future__ import annotations

import random
from collections.abc import Iterator
from typing import Any

import pytest

from myrabbi.knowledge import (
    Abstain,
    Composer,
    Composition,
    Connective,
    Fragment,
    KnowledgeRevocation,
    KnowledgeStatus,
    RelationshipKind,
    approve,
    sign_revocation,
    validate_composition,
)
from myrabbi.knowledge.output import TEMPLATES
from myrabbi.knowledge.validate import TEMPLATE_ALPHABET, field_value, record_alphabet
from myrabbi.reviewed import ReviewerDirectory
from tests.knowledge_helpers import (
    DATE,
    EMPTY_PROFILE,
    OTHER_PROFILE,
    POLICY,
    PROFILE,
    World,
    enroll,
    scope,
)


@pytest.fixture
def w() -> Iterator[World]:
    world = World()
    yield world
    world.close()


def good(w: World) -> Composition:
    w.claim("c1", "alpha statement", attribution="Synthetic Alpha")
    r = Composer(w.store).compose_records(["c1"], PROFILE, policy_version=POLICY)
    assert isinstance(r, Composition)
    return r


# ---- validator --------------------------------------------------------------------------------


def test_a_genuine_composition_validates(w: World) -> None:
    rep = validate_composition(good(w), w.store)
    assert rep.ok and rep.problems == ()


def test_a_fragment_that_is_not_the_exact_field_value_fails(w: World) -> None:
    comp = good(w)
    frags = list(comp.fragments)
    frags[0] = frags[0].model_copy(update={"text": frags[0].text + "!"})
    forged = comp.model_copy(
        update={"fragments": tuple(frags), "text": "".join(f.text for f in frags)}
    )
    rep = validate_composition(forged, w.store)
    assert not rep.ok and any("exact field value" in p for p in rep.problems)


def test_an_added_free_text_fragment_fails(w: World) -> None:
    comp = good(w)
    extra = Fragment(
        kind="template",
        text="Therefore it is permitted.",
        record_id="c1",
        version=1,
        template_id="invented",
    )
    frags = (*comp.fragments, extra)
    forged = comp.model_copy(update={"fragments": frags, "text": "".join(f.text for f in frags)})
    assert not validate_composition(forged, w.store).ok


def test_a_template_fragment_with_altered_text_fails(w: World) -> None:
    comp = good(w)
    frags = [
        f.model_copy(update={"text": " [Source: elsewhere "})
        if f.template_id == "source.open"
        else f
        for f in comp.fragments
    ]
    forged = comp.model_copy(
        update={"fragments": tuple(frags), "text": "".join(f.text for f in frags)}
    )
    assert not validate_composition(forged, w.store).ok


def test_text_that_is_not_the_concatenation_fails(w: World) -> None:
    comp = good(w)
    assert not validate_composition(
        comp.model_copy(update={"text": comp.text + " extra"}), w.store
    ).ok


def test_a_stray_character_outside_every_record_and_template_is_detected(w: World) -> None:
    comp = good(w)
    stray = "☃"
    assert stray not in TEMPLATE_ALPHABET
    rec = w.store.get("c1")
    assert rec is not None and stray not in record_alphabet(rec)
    forged = comp.model_copy(update={"text": comp.text + stray})
    rep = validate_composition(forged, w.store)
    assert not rep.ok and any("not from approved records or templates" in p for p in rep.problems)


def test_a_fragment_naming_an_unknown_record_fails(w: World) -> None:
    comp = good(w)
    frags = list(comp.fragments)
    frags[0] = frags[0].model_copy(update={"record_id": "ghost"})
    assert not validate_composition(comp.model_copy(update={"fragments": tuple(frags)}), w.store).ok


def test_revocation_after_composing_invalidates_the_composition(w: World) -> None:
    comp = good(w)
    assert validate_composition(comp, w.store).ok
    w.store.revoke(
        sign_revocation(
            KnowledgeRevocation(record_id="c1", reason="synthetic", reviewer_id=w.rid, at=DATE),
            key=w.key,
        )
    )
    assert not validate_composition(comp, w.store).ok


def test_a_pinned_reference_with_the_wrong_hash_fails(w: World) -> None:
    comp = good(w)
    bad = comp.refs[0].model_copy(update={"content_hash": "0" * 64})
    assert not validate_composition(comp.model_copy(update={"refs": (bad,)}), w.store).ok


def test_field_value_only_exposes_renderable_fields(w: World) -> None:
    c = w.claim("c1")
    assert field_value(c, "statement") == c.statement
    assert field_value(c, "evidence.0.ref") == "TestFixture Law 1:1"
    assert field_value(c, "evidence.5.ref") is None
    assert field_value(c, "topic") is None and field_value(c, "scope") is None


# ---- properties: always abstain ---------------------------------------------------------------


def _make_claims(w: World, n: int) -> list[str]:
    ids = [f"c{i}" for i in range(n)]
    for i, cid in enumerate(ids):
        w.claim(cid, f"statement number {i} about widgets", attribution=f"Synthetic Source {i}")
    return ids


def _revoke(w: World, ids: list[str], rnd: random.Random) -> tuple[Any, str]:
    victim = rnd.choice(ids)
    w.store.revoke(
        sign_revocation(
            KnowledgeRevocation(record_id=victim, reason="synthetic", reviewer_id=w.rid, at=DATE),
            key=w.key,
        )
    )
    return PROFILE, victim


def _edit(w: World, ids: list[str], rnd: random.Random) -> tuple[Any, str]:
    victim = rnd.choice(ids)
    # replace the stored record by a tampered copy (a workspace store holds it, never serves it)
    old = w.store.get(victim)
    assert old is not None
    w.store._records[(victim, 1)] = old.model_copy(
        update={"statement": f"[SYNTHETIC] tampered {rnd.random()}"}
    )
    return PROFILE, victim


def _unapprove(w: World, ids: list[str], rnd: random.Random) -> tuple[Any, str]:
    victim = rnd.choice(ids)
    old = w.store.get(victim)
    assert old is not None
    w.store._records[(victim, 1)] = old.model_copy(
        update={"status": KnowledgeStatus.UNAPPROVED, "approval": None}
    )
    return PROFILE, victim


def _scope_mismatch(w: World, ids: list[str], rnd: random.Random) -> tuple[Any, str]:
    return OTHER_PROFILE, ids[0]


def _scope_unknown(w: World, ids: list[str], rnd: random.Random) -> tuple[Any, str]:
    return EMPTY_PROFILE, ids[0]


def _key_revoked(w: World, ids: list[str], rnd: random.Random) -> tuple[Any, str]:
    w.dir.revoke_key(w.rid, reason="synthetic")
    return PROFILE, ids[0]


def _forged_signature(w: World, ids: list[str], rnd: random.Random) -> tuple[Any, str]:
    victim = rnd.choice(ids)
    old = w.store.get(victim)
    assert old is not None and old.approval is not None
    w.store._records[(victim, 1)] = old.model_copy(
        update={"approval": old.approval.model_copy(update={"signature": "AAAA"})}
    )
    return PROFILE, victim


def _stranger_signs(w: World, ids: list[str], rnd: random.Random) -> tuple[Any, str]:
    victim = rnd.choice(ids)
    old = w.store.get(victim)
    assert old is not None
    stranger = enroll(ReviewerDirectory(production=False), "stranger")
    w.store._records[(victim, 1)] = approve(
        old.model_copy(update={"status": KnowledgeStatus.DRAFT, "approval": None}),
        key=stranger,
        reviewer_id="stranger",
        reviewed_at=DATE,
    )
    return PROFILE, victim


MUTATIONS = [
    _revoke,
    _edit,
    _unapprove,
    _scope_mismatch,
    _scope_unknown,
    _key_revoked,
    _forged_signature,
    _stranger_signs,
]


@pytest.mark.parametrize("mutation", MUTATIONS, ids=lambda m: m.__name__)
@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_any_invalidated_selected_record_always_makes_the_composer_abstain(
    mutation: Any, seed: int
) -> None:
    rnd = random.Random(seed)  # noqa: S311 - seeded test data
    w = World()
    try:
        ids = _make_claims(w, rnd.randint(1, 5))
        before = Composer(w.store).compose_records(ids, PROFILE, policy_version=POLICY)
        assert isinstance(before, Composition)  # the baseline is composable
        profile, _victim = mutation(w, ids, rnd)
        subset = list(ids)
        rnd.shuffle(subset)
        after = Composer(w.store).compose_records(subset, profile, policy_version=POLICY)
        assert isinstance(after, Abstain)
    finally:
        w.close()


@pytest.mark.parametrize("seed", range(6))
def test_synthetic_material_in_production_never_composes(seed: int) -> None:
    rnd = random.Random(seed)  # noqa: S311 - seeded test data
    wp = World(production=True)
    try:
        # Real production content is impossible to hold here: synthetic records are refused ...
        bad = wp.claim("s1", add=False, approved=False).model_copy(update={"synthetic": True})
        with pytest.raises(Exception, match=r"SYNTHETIC|synthetic|production"):
            wp.store.add(wp.sign(bad))
        # ... so the composer sees nothing and abstains, whatever it is asked for
        r = Composer(wp.store).compose_records(
            [rnd.choice(["s1", "c1", "ghost"])], PROFILE, policy_version=POLICY
        )
        assert isinstance(r, Abstain)
        # and a production directory refuses synthetic reviewers outright
        with pytest.raises(Exception, match="synthetic"):
            enroll(wp.dir, f"syn-{seed}", synthetic=True)
    finally:
        wp.close()


@pytest.mark.parametrize("seed", range(12))
def test_random_valid_selections_compose_and_prove_character_closure(seed: int) -> None:
    rnd = random.Random(seed)  # noqa: S311 - seeded test data
    w = World()
    try:
        ids = _make_claims(w, 6)
        w.term("t1", "widget", "a synthetic thing")
        a, b = w.store.get("c0"), w.store.get("c1")
        assert a is not None and b is not None
        if seed % 2:
            w.rel("d1", RelationshipKind.DISPUTES, a, b)
        pool = [*ids, "t1"]
        pick = rnd.sample(pool, rnd.randint(1, len(pool)))
        if seed % 2 and ("c0" in pick) != ("c1" in pick):
            pick.append("c1" if "c0" in pick else "c0")
        r = Composer(w.store).compose_records(pick, PROFILE, policy_version=POLICY)
        assert isinstance(r, Composition)
        assert validate_composition(r, w.store).ok
        assert r.text == "".join(f.text for f in r.fragments)
        allowed = set(TEMPLATE_ALPHABET)
        for rid in {f.record_id for f in r.fragments}:
            rec = w.store.get(rid)
            assert rec is not None
            allowed |= record_alphabet(rec)
        assert set(r.text) <= allowed
        assert all(f.record_id and f.version >= 1 for f in r.fragments)
    finally:
        w.close()


@pytest.mark.parametrize("seed", range(10))
def test_random_strings_as_ids_never_raise_and_never_echo(seed: int) -> None:
    rnd = random.Random(seed)  # noqa: S311 - seeded test data
    w = World()
    try:
        w.claim("c1")
        alphabet = "abcXYZ019 ._-/\\\n‮{}%'\";"
        junk = ["".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 120))) for _ in range(5)]
        r = Composer(w.store).compose_records(junk, PROFILE, policy_version=POLICY)
        assert isinstance(r, (Abstain, Composition))
        if isinstance(r, Composition):  # only if every junk string happened to be the real id
            assert set(junk) <= {"c1"}
    finally:
        w.close()


def test_composing_never_mutates_the_store(w: World) -> None:
    w.claim("c1")
    before = w.store.records()
    Composer(w.store).compose_records(["c1"], PROFILE, policy_version=POLICY)
    Composer(w.store).compose_records(["ghost"], PROFILE, policy_version=POLICY)
    assert w.store.records() == before


def test_templates_are_fixed_ascii_and_free_of_claims() -> None:
    for tid, text in TEMPLATES.items():
        assert text.isascii() and "{" not in text, tid
    assert "ruling" not in " ".join(TEMPLATES.values()).replace("not a ranking", "")


def test_connectives_that_assert_nothing_work_without_relationships(w: World) -> None:
    a, b = w.claim("a1", "first"), w.claim("b1", "second")
    w.module("m1", [(a, Connective.NONE), (b, Connective.ALSO)])
    r = Composer(w.store).compose_module("m1", PROFILE, policy_version=POLICY)
    assert isinstance(r, Composition) and "Also: " in r.text


def test_scope_helper_is_a_real_scopespec() -> None:
    assert scope().topic == "synthetic-topic"
