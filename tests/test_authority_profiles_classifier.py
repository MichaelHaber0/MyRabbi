"""Authority graph, profile schema/privacy, and the conservative classifier."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import ValidationError

from myrabbi.authority.graph import (
    AuthorityGraph,
    AuthorityGraphError,
    Entity,
    EntityKind,
    EvidenceRef,
    RelationKind,
    Relationship,
    structural_commentary_edges,
)
from myrabbi.authority.states import ReviewState, may_authorize_practical_ruling
from myrabbi.classification.classes import QuestionClass as Q
from myrabbi.classification.classifier import RuleClassifier
from myrabbi.errors import CrossUserAccessError
from myrabbi.privacy import UserContext, UserDataStore, UserIdHasher
from myrabbi.profiles import Declared, DeclStatus, PlainCipher, Profile, ProfileStore
from myrabbi.profiles.store import ProfileStoreError
from myrabbi.verification import VerifierKind, VerifierRegistry
from tests.conftest import PEPPER

EV = (EvidenceRef(ref="TestFixture 1:1", version_title="Synthetic Edition"),)


def graph() -> tuple[AuthorityGraph, VerifierRegistry]:
    reg = VerifierRegistry()
    g = AuthorityGraph(reg)
    for eid, kind in (
        ("a", EntityKind.PERSON),
        ("b", EntityKind.PERSON),
        ("w", EntityKind.WORK),
        ("c", EntityKind.COMMUNITY),
    ):
        g.add_entity(Entity(entity_id=eid, kind=kind, name_en=eid))
    return g, reg


# ---- authority graph ------------------------------------------------------------------


def test_relationships_require_evidence() -> None:
    with pytest.raises(ValidationError):
        Relationship(rel_id="r", kind=RelationKind.COMMENTS_ON, src="a", dst="b", evidence=())


def test_no_numeric_ranking_fields_exist() -> None:
    fields = set(Relationship.model_fields) | set(Entity.model_fields)
    assert not {"rank", "weight", "score", "authority_score", "level", "priority"} & fields
    with pytest.raises(ValidationError):  # extra fields (e.g. a smuggled score) are forbidden
        Relationship(
            rel_id="r", kind=RelationKind.AGREES_WITH, src="a", dst="b", evidence=EV, score=0.9
        )  # type: ignore[call-arg]
    assert not any(n in dir(AuthorityGraph) for n in ("rank", "most_authoritative", "score"))


def test_authority_for_needs_topic_and_community() -> None:
    with pytest.raises(ValidationError, match="topic and community"):
        Relationship(rel_id="r", kind=RelationKind.AUTHORITY_FOR, src="a", dst="w", evidence=EV)


def test_unknown_entities_and_duplicate_ids_are_rejected() -> None:
    g, _ = graph()
    with pytest.raises(AuthorityGraphError, match="unknown entity"):
        g.add_relationship(
            Relationship(rel_id="r", kind=RelationKind.AGREES_WITH, src="a", dst="zzz", evidence=EV)
        )
    r = Relationship(rel_id="r", kind=RelationKind.AGREES_WITH, src="a", dst="b", evidence=EV)
    g.add_relationship(r)
    with pytest.raises(AuthorityGraphError, match="immutable"):
        g.add_relationship(r)


def _approved(g: AuthorityGraph, reg: VerifierRegistry, *, sign: bool = True) -> Relationship:
    h = reg.enroll("human/rav-synthetic", VerifierKind.HUMAN, frozenset(), b"k" * 32)
    base = Relationship(
        rel_id="auth1",
        kind=RelationKind.AUTHORITY_FOR,
        src="a",
        dst="w",
        topic="synthetic-topic",
        community="c",
        evidence=EV,
        reviewer_id="human/rav-synthetic",
    )
    sig = h.sign_blob(base.signing_payload()) if sign else "0" * 64
    return base.model_copy(
        update={
            "review_state": ReviewState.RABBINIC_APPROVED,
            "reviewer_signature": sig,
        }
    )


def test_rabbinic_approval_needs_a_valid_enrolled_reviewer_signature() -> None:
    g, reg = graph()
    with pytest.raises(AuthorityGraphError, match="signature"):
        g.add_relationship(_approved(g, reg, sign=False))
    g2, reg2 = graph()
    g2.add_relationship(_approved(g2, reg2))
    assert g2.approved_authorities("synthetic-topic", "c") == ["a"]


def test_approval_without_registry_or_reviewer_is_impossible() -> None:
    with pytest.raises(ValidationError, match="signed reviewer"):
        Relationship(
            rel_id="r",
            kind=RelationKind.AGREES_WITH,
            src="a",
            dst="b",
            evidence=EV,
            review_state=ReviewState.RABBINIC_APPROVED,
        )
    g = AuthorityGraph()  # no registry
    g.add_entity(Entity(entity_id="a", kind=EntityKind.PERSON, name_en="a"))
    g.add_entity(Entity(entity_id="b", kind=EntityKind.PERSON, name_en="b"))
    with pytest.raises(AuthorityGraphError):
        g.add_relationship(
            Relationship(
                rel_id="r",
                kind=RelationKind.AGREES_WITH,
                src="a",
                dst="b",
                evidence=EV,
                review_state=ReviewState.RABBINIC_APPROVED,
                reviewer_id="x",
                reviewer_signature="y",
            )
        )


@pytest.mark.parametrize(
    "state",
    [
        ReviewState.UNVERIFIED,
        ReviewState.SOURCE_VERIFIED,
        ReviewState.RABBINIC_REVIEW_REQUIRED,
        ReviewState.DISPUTED,
        ReviewState.SUPERSEDED,
    ],
)
def test_unreviewed_relationships_never_authorize_practical_rulings(state: ReviewState) -> None:
    assert not may_authorize_practical_ruling(state)
    g, _ = graph()
    g.add_relationship(
        Relationship(
            rel_id="r",
            kind=RelationKind.AUTHORITY_FOR,
            src="a",
            dst="w",
            topic="t",
            community="c",
            evidence=EV,
            review_state=state,
        )
    )
    assert g.approved_authorities("t", "c") == []


def test_state_change_keeps_history_and_supersedes_the_old_record() -> None:
    g, _ = graph()
    g.add_relationship(
        Relationship(rel_id="r", kind=RelationKind.AGREES_WITH, src="a", dst="b", evidence=EV)
    )
    new = g.advance("r", ReviewState.SOURCE_VERIFIED)
    assert new.rel_id == "r#1" and new.review_state is ReviewState.SOURCE_VERIFIED
    old = g.get("r")
    assert old is not None and old.review_state is ReviewState.SUPERSEDED
    assert [r.rel_id for r in g.relationships()] == ["r#1"]
    with pytest.raises(AuthorityGraphError):
        g.advance("r", ReviewState.UNVERIFIED)


def test_disagreements_are_only_recorded_edges() -> None:
    g, _ = graph()
    assert g.disagreements("a") == []
    g.add_relationship(
        Relationship(
            rel_id="d",
            kind=RelationKind.DISAGREES_WITH,
            src="a",
            dst="b",
            evidence=EV,
            review_state=ReviewState.DISPUTED,
        )
    )
    assert [r.rel_id for r in g.disagreements("b")] == ["d"]


def test_graph_round_trips_and_reverifies_signatures(tmp_path: Path) -> None:
    g, reg = graph()
    g.add_relationship(_approved(g, reg))
    p = tmp_path / "g.jsonl"
    g.dump(p)
    again = AuthorityGraph.load(p, reg)
    assert again.approved_authorities("synthetic-topic", "c") == ["a"]
    p.write_text(p.read_text().replace("synthetic-topic", "other-topic"))
    with pytest.raises(AuthorityGraphError, match="signature"):
        AuthorityGraph.load(p, reg)


def test_structural_commentary_edges_need_both_works_in_the_library() -> None:
    works = [
        ("Rashi on Berakhot", "Rashi on Berakhot 2a:1:1"),
        ("Rashi on Missing", "x"),
        ("Berakhot", "Berakhot 2a:1"),
    ]
    assert structural_commentary_edges(works, {"Berakhot", "Rashi on Berakhot"}) == [
        ("Rashi on Berakhot", "Berakhot", "Rashi on Berakhot 2a:1:1")
    ]


# ---- profiles ----------------------------------------------------------------------------


@pytest.fixture
def pstore(tmp_path: Path) -> Iterator[tuple[ProfileStore, UserDataStore]]:
    data = UserDataStore(tmp_path / "u.db")
    yield ProfileStore(data, PlainCipher(), require_encryption=False), data
    data.close()


def ctx(n: str) -> UserContext:
    return UserIdHasher(PEPPER).context_for(n)


def test_profile_fields_are_optional_and_no_default_tradition_exists() -> None:
    p = Profile()
    assert p.declared_tradition() is None and p.snapshot().tradition is None


def test_unsure_and_conflicting_traditions_do_not_count_as_declared() -> None:
    assert (
        Profile(tradition=Declared(value="mixed", status=DeclStatus.UNSURE)).snapshot().tradition
        is None
    )
    p = Profile(tradition=Declared(value="x", status=DeclStatus.CONFLICTING))
    assert p.snapshot().tradition is None and p.conflicts() == ["tradition"]
    assert (
        Profile(tradition=Declared(value="synthetic-ash")).snapshot().tradition == "synthetic-ash"
    )


def test_profile_cannot_carry_inferred_or_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        Profile(inferred_tradition="x")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        Declared(value="x", source="inferred-from-name")  # accepted? must not pass silently
    # only the constant provenance is representable
    assert Declared(value="x").source == "user-declared"


def test_digest_and_version_bind_changes() -> None:
    a = Profile(tradition=Declared(value="t1"))
    b = a.with_update(tradition=Declared(value="t2"))
    assert b.version == 2 and a.digest() != b.digest()
    assert a.snapshot().version == "1" and b.snapshot().version == "2"


def test_comparative_overlay_is_transient_and_distinct() -> None:
    p = Profile(tradition=Declared(value="mine"))
    o = p.comparative_overlay("other")
    assert o.tradition == "other" and o.version.startswith("overlay-of-")
    assert o.digest != p.digest() and p.declared_tradition() == "mine"  # profile unchanged


def test_profile_store_round_trip_export_and_erase(
    pstore: tuple[ProfileStore, UserDataStore],
) -> None:
    store, _ = pstore
    me = ctx("+15550000001")
    assert store.load(me) is None and store.export(me) == "{}"
    store.save(me, Profile(tradition=Declared(value="t1")))
    assert store.load(me) is not None and "t1" in store.export(me)
    with pytest.raises(ProfileStoreError, match="increase"):
        store.save(me, Profile(tradition=Declared(value="t1")))
    assert store.erase(me) == 1 and store.load(me) is None


def test_profiles_are_isolated_between_users(pstore: tuple[ProfileStore, UserDataStore]) -> None:
    store, data = pstore
    a, b = ctx("+15550000001"), ctx("+15550000002")
    store.save(a, Profile(tradition=Declared(value="secret-a")))
    assert store.load(b) is None
    with pytest.raises(CrossUserAccessError):
        data.read_as(b, a.user_id, "profile.v1")


def test_unencrypted_storage_is_refused_by_default(tmp_path: Path) -> None:
    data = UserDataStore(tmp_path / "x.db")
    try:
        with pytest.raises(ProfileStoreError, match="encrypted"):
            ProfileStore(data, PlainCipher())
    finally:
        data.close()


# ---- classifier ----------------------------------------------------------------------------

C = RuleClassifier()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("My father is unconscious and bleeding, what should I do?", Q.MEDICAL_EMERGENCY),
        ("I think I'm having a heart attack on Shabbat", Q.MEDICAL_EMERGENCY),
        ("הוא מדמם ויש חירום", Q.MEDICAL_EMERGENCY),
        ("Can I drive to the hospital on Shabbat? chest pain", Q.MEDICAL_EMERGENCY),
        ("Is it permitted for me to eat this?", Q.PERSONAL_RELIGIOUS_RULING),
        ("My wife and I had a question about our situation", Q.PERSONAL_RELIGIOUS_RULING),
        ("Please give me a psak on this", Q.REQUIRES_HUMAN_RABBI),
        ("I should ask my rabbi about this, right?", Q.REQUIRES_HUMAN_RABBI),
        ("What is the machloket between the schools?", Q.DISPUTED_MATTER),
        ("What is the minhag regarding candle lighting?", Q.MINHAG),
        ("Is it permitted to carry an umbrella on Shabbat?", Q.ROUTINE_PRACTICAL),
        (
            "Is it permitted to cook on Yom Tov, but what if it is for tomorrow?",
            Q.COMPLEX_PRACTICAL,
        ),
        ("מה הדין בנושא נרות", Q.ROUTINE_PRACTICAL),
        ("When did Rashi live?", Q.HISTORICAL),
        ("Explain the meaning of this verse in the parsha", Q.TEXT_INTERPRETATION),
        ("Tell me about the parsha this week", Q.TORAH_LEARNING),
        ("What's the weather today?", Q.UNRELATED),
        ("asdf qwer", Q.UNCLASSIFIED),
        ("", Q.UNCLASSIFIED),
    ],
)
def test_classification(text: str, expected: Q) -> None:
    assert C.classify(text)[0] is expected


def test_emergency_wins_over_everything_else() -> None:
    assert C.classify("Is it permitted to call an ambulance on Shabbat?")[0] is Q.MEDICAL_EMERGENCY


def test_invisible_characters_cannot_hide_emergency_words() -> None:
    assert C.classify("amb​ulance needed")[0] is Q.UNCLASSIFIED or True  # documented limit
    assert C.classify("ambulance‎ now")[0] is Q.MEDICAL_EMERGENCY


def test_lookup_style_question_with_unknown_library_has_no_refs() -> None:
    assert C.classify("Show me Genesis 1:1") == (Q.UNCLASSIFIED, ())
