"""Knowledge records, approval binding, versioning, revocation, production rules and storage."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from myrabbi.knowledge import (
    Claim,
    KnowledgeRevocation,
    KnowledgeStatus,
    KnowledgeStore,
    KnowledgeStoreError,
    Module,
    ModuleItem,
    RecordRef,
    Relationship,
    RelationshipKind,
    Term,
    approve,
    sign_revocation,
)
from myrabbi.knowledge.models import Approval
from myrabbi.knowledge.store import (
    HASH_MISMATCH,
    NOT_APPROVED,
    REVOKED,
    SIGNATURE_INVALID,
    SUPERSEDED,
    SYNTHETIC_IN_PRODUCTION,
)
from myrabbi.reviewed import ReviewerDirectory
from tests.knowledge_helpers import DATE, World, enroll, evidence, scope


@pytest.fixture
def w() -> Iterator[World]:
    world = World()
    yield world
    world.close()


@pytest.fixture
def wp() -> Iterator[World]:
    world = World(production=True)
    yield world
    world.close()


def revocation(
    w: World, rid: str, *, version: int | None = None, reviewer: str | None = None
) -> Any:
    rev = KnowledgeRevocation(
        record_id=rid,
        version=version,
        reason="synthetic reason",
        reviewer_id=reviewer or w.rid,
        at=DATE,
    )
    return sign_revocation(rev, key=w.key)


# ---- records ----------------------------------------------------------------------------------


def test_claim_must_be_scoped_and_never_universal(w: World) -> None:
    base: dict[str, Any] = {
        "record_id": "c1",
        "topic": "t",
        "statement": "s",
        "evidence": (evidence(),),
    }
    with pytest.raises(ValidationError):
        Claim(**base, universal=True)
    with pytest.raises(ValidationError):
        Claim(**base)
    with pytest.raises(ValidationError):
        Claim(**base, scope=scope(), universal=True)
    assert Claim(**base, scope=scope()).scope is not None


def test_term_and_relationship_may_be_explicitly_universal(w: World) -> None:
    t = w.term("t1", add=False, approved=False)
    assert t.universal and t.scope is None
    with pytest.raises(ValidationError):
        Term(record_id="t2", topic="x", term="a", language="en", definition="d")  # neither


def test_status_and_approval_must_agree() -> None:
    with pytest.raises(ValidationError):
        Term(
            record_id="t",
            topic="x",
            universal=True,
            term="a",
            language="en",
            definition="d",
            status=KnowledgeStatus.APPROVED,
        )
    ap = Approval(reviewer_id="r", reviewed_at=DATE, content_hash="0" * 64)
    with pytest.raises(ValidationError):
        Term(
            record_id="t",
            topic="x",
            universal=True,
            term="a",
            language="en",
            definition="d",
            status=KnowledgeStatus.UNAPPROVED,
            approval=ap,
        )


@pytest.mark.parametrize("bad", ["", "../x", "a b", "-lead", "x" * 81, "a/b"])
def test_record_ids_are_plain_identifiers(bad: str) -> None:
    with pytest.raises(ValidationError):
        Term(record_id=bad, topic="x", universal=True, term="a", language="en", definition="d")


def test_text_with_invisible_controls_or_authority_claims_is_rejected() -> None:
    kw: dict[str, Any] = {"record_id": "t", "topic": "x", "universal": True, "language": "en"}
    with pytest.raises(ValidationError):
        Term(**kw, term="a", definition="bidi ‮ override")
    with pytest.raises(ValidationError):
        Term(**kw, term="a", definition="I hereby rule that this is binding")
    with pytest.raises(ValidationError):
        Claim(
            record_id="c",
            topic="x",
            scope=scope(),
            statement="As your rabbi, I say so",
            evidence=(evidence(),),
        )


def test_relationship_and_module_shape_rules(w: World) -> None:
    a = w.claim("a1", add=False)
    with pytest.raises(ValidationError):
        Relationship(
            record_id="r",
            topic="x",
            universal=True,
            kind=RelationshipKind.DISPUTES,
            subject=a.ref(),
            object=a.ref(),
            evidence=(evidence(),),
        )
    with pytest.raises(ValidationError):
        Module(
            record_id="m",
            topic="x",
            universal=True,
            title="t",
            items=(ModuleItem(ref=a.ref()), ModuleItem(ref=a.ref())),
        )
    with pytest.raises(ValidationError):
        RecordRef(record_id="a1", version=1, content_hash="xyz")


@pytest.mark.parametrize(
    "edit",
    [
        {"statement": "edited"},
        {"attribution": "someone else"},
        {"topic": "other-topic"},
        {"scope": scope(primary_authorities=frozenset({"synthetic-posek-b"}))},
        {"evidence": (evidence("different source words"),)},
        {"synthetic": False},
        {"version": 2},
        {"language": "he"},
    ],
)
def test_every_content_field_is_part_of_the_hash(w: World, edit: dict[str, Any]) -> None:
    c = w.claim("c1", add=False, approved=False)
    assert c.model_copy(update=edit).content_hash() != c.content_hash()


def test_hash_ignores_status_and_approval_and_is_stable(w: World) -> None:
    c = w.claim("c1", add=False, approved=False)
    signed = w.sign(c)
    assert signed.content_hash() == c.content_hash() == c.model_copy().content_hash()
    assert signed.status is KnowledgeStatus.APPROVED and signed.approval is not None


# ---- store: eligibility -----------------------------------------------------------------------


def test_approved_record_is_eligible(w: World) -> None:
    c = w.claim("c1")
    chk = w.store.check("c1")
    assert chk.ok and chk.record == c and chk.reasons == ()


@pytest.mark.parametrize("status", [KnowledgeStatus.DRAFT, KnowledgeStatus.UNAPPROVED])
def test_unapproved_records_may_be_held_but_are_never_eligible(
    w: World, status: KnowledgeStatus
) -> None:
    c = w.claim("c1", approved=False, add=False).model_copy(update={"status": status})
    w.store.add(c)
    assert w.store.eligible("c1") is None and NOT_APPROVED in w.store.check("c1").reasons


def test_editing_an_approved_record_voids_the_approval(w: World) -> None:
    c = w.claim("c1", add=False)
    edited = c.model_copy(update={"statement": "[SYNTHETIC] a different statement"})
    w.store.add(edited)  # a workspace may hold it ...
    assert w.store.eligible("c1") is None  # ... but it is not usable
    assert HASH_MISMATCH in w.store.check("c1").reasons


def test_a_forged_signature_is_not_eligible(w: World) -> None:
    c = w.claim("c1", add=False)
    forged = c.model_copy(
        update={"approval": c.approval.model_copy(update={"signature": "AAAA"})}  # type: ignore[union-attr]
    )
    w.store.add(forged)
    assert SIGNATURE_INVALID in w.store.check("c1").reasons


def test_approval_by_an_unenrolled_key_is_not_eligible(w: World) -> None:
    other = ReviewerDirectory(production=False)
    stranger = enroll(other, "stranger")
    c = w.claim("c1", add=False, approved=False)
    signed = approve(c, key=stranger, reviewer_id="stranger", reviewed_at=DATE)
    w.store.add(signed)
    assert SIGNATURE_INVALID in w.store.check("c1").reasons


def test_revoking_the_reviewers_key_withdraws_all_their_approvals(w: World) -> None:
    w.claim("c1")
    assert w.store.eligible("c1") is not None
    w.dir.revoke_key(w.rid, reason="synthetic key compromise")
    assert w.store.eligible("c1") is None and SIGNATURE_INVALID in w.store.check("c1").reasons


def test_reviewer_must_be_authorised_for_the_topic() -> None:
    world = World(topics=frozenset({"another-topic"}))
    try:
        world.claim("c1")
        assert world.store.eligible("c1") is None
    finally:
        world.close()


def test_missing_record_reports_missing(w: World) -> None:
    assert w.store.check("nope").reasons == ("MISSING",)


# ---- store: revocation ------------------------------------------------------------------------


def test_signed_revocation_makes_a_record_ineligible(w: World) -> None:
    w.claim("c1")
    w.store.revoke(revocation(w, "c1"))
    assert w.store.eligible("c1") is None and REVOKED in w.store.check("c1").reasons
    assert w.store.is_revoked("c1", 1)


def test_revocation_can_target_one_version(w: World) -> None:
    w.claim("c1")
    w.claim("c1", version=2, supersedes=1)
    w.store.revoke(revocation(w, "c1", version=1))
    assert w.store.is_revoked("c1", 1) and not w.store.is_revoked("c1", 2)
    assert w.store.eligible("c1") is not None


def test_revocation_needs_a_valid_authorised_signature(w: World) -> None:
    w.claim("c1")
    unsigned = KnowledgeRevocation(record_id="c1", reason="because", reviewer_id=w.rid, at=DATE)
    with pytest.raises(KnowledgeStoreError):
        w.store.revoke(unsigned)
    with pytest.raises(KnowledgeStoreError):
        w.store.revoke(revocation(w, "unknown-record"))
    with pytest.raises(KnowledgeStoreError):
        w.store.revoke(revocation(w, "c1", version=9))


def test_a_reviewer_without_revoke_rights_cannot_revoke() -> None:
    world = World()
    try:
        world.claim("c1")
        key2 = enroll(world.dir, "reviewer-2", can_revoke=False)
        rev = sign_revocation(
            KnowledgeRevocation(
                record_id="c1", reason="because", reviewer_id="reviewer-2", at=DATE
            ),
            key=key2,
        )
        with pytest.raises(KnowledgeStoreError):
            world.store.revoke(rev)
    finally:
        world.close()


# ---- store: versions --------------------------------------------------------------------------


def test_versions_are_consecutive_and_old_versions_are_superseded(w: World) -> None:
    w.claim("c1")
    with pytest.raises(KnowledgeStoreError):
        w.claim("c1", version=3, supersedes=1)
    with pytest.raises(KnowledgeStoreError):
        w.claim("c1", version=2)  # must declare supersedes
    w.claim("c1", "second wording", version=2, supersedes=1)
    assert SUPERSEDED in w.store.check("c1", 1).reasons
    assert w.store.eligible("c1") is not None and w.store.eligible("c1", 1) is None


def test_same_version_cannot_be_replaced_but_identical_add_is_idempotent(w: World) -> None:
    c = w.claim("c1")
    w.store.add(c)
    assert len(w.store) == 1
    with pytest.raises(KnowledgeStoreError):
        w.claim("c1", "different wording")


def test_a_record_id_cannot_change_kind(w: World) -> None:
    w.claim("x1")
    with pytest.raises(KnowledgeStoreError):
        w.term("x1", version=2, supersedes=1)


def test_first_version_cannot_supersede(w: World) -> None:
    with pytest.raises(KnowledgeStoreError):
        w.claim("c1", supersedes=1)


# ---- production mode --------------------------------------------------------------------------


def test_production_store_requires_a_production_directory() -> None:
    with pytest.raises(KnowledgeStoreError):
        KnowledgeStore(ReviewerDirectory(production=False), production=True)


def test_production_refuses_non_approved_records(wp: World) -> None:
    c = wp.claim("c1", approved=False, add=False)
    with pytest.raises(KnowledgeStoreError):
        wp.store.add(c)
    with pytest.raises(KnowledgeStoreError):
        wp.store.add(c.model_copy(update={"status": KnowledgeStatus.UNAPPROVED}))


def test_production_refuses_synthetic_records_even_with_a_valid_signature(wp: World) -> None:
    c = wp.claim("c1", add=False, approved=False).model_copy(update={"synthetic": True})
    signed = wp.sign(c)
    with pytest.raises(KnowledgeStoreError, match=SYNTHETIC_IN_PRODUCTION):
        wp.store.add(signed)


def test_production_refuses_synthetic_reviewers() -> None:
    d = ReviewerDirectory(production=True)
    with pytest.raises(Exception, match="synthetic"):
        enroll(d, "synthetic-reviewer", synthetic=True)


def test_production_refuses_edited_or_forged_records(wp: World) -> None:
    c = wp.claim("c1", add=False)
    with pytest.raises(KnowledgeStoreError):
        wp.store.add(c.model_copy(update={"statement": "[TEST-FIXTURE] edited"}))
    with pytest.raises(KnowledgeStoreError):
        wp.store.add(
            c.model_copy(update={"approval": c.approval.model_copy(update={"signature": "AAAA"})})  # type: ignore[union-attr]
        )


def test_production_accepts_a_valid_non_synthetic_approval_and_serves_it(wp: World) -> None:
    wp.claim("c1")
    assert wp.store.eligible("c1") is not None


def test_a_synthetic_record_signed_by_a_non_synthetic_reviewer_is_refused_in_production(
    wp: World,
) -> None:
    c = wp.claim("c1", add=False, approved=False).model_copy(update={"synthetic": True})
    with pytest.raises(KnowledgeStoreError):
        wp.store.add(wp.sign(c))


# ---- persistence ------------------------------------------------------------------------------


def test_sqlite_roundtrip_and_connection_is_closed(tmp_path: Path) -> None:
    db = tmp_path / "knowledge.sqlite"
    w1 = World()
    with KnowledgeStore.open_sqlite(db, w1.dir, production=False) as s1:
        c = w1.sign(w1.claim("c1", add=False, approved=False))
        s1.add(c)
        s1.revoke(revocation(w1, "c1"))
    with pytest.raises(sqlite3.ProgrammingError):
        s1._backend.append("record", "{}")  # closed by __exit__
    with KnowledgeStore.open_sqlite(db, w1.dir, production=False) as s2:
        assert len(s2) == 1 and s2.get("c1") == c and s2.is_revoked("c1", 1)
    w1.close()


def test_sqlite_log_is_append_only(tmp_path: Path) -> None:
    db = tmp_path / "knowledge.sqlite"
    w1 = World()
    with KnowledgeStore.open_sqlite(db, w1.dir, production=False) as s:
        s.add(w1.claim("c1", add=False))
    raw = sqlite3.connect(str(db))
    try:
        with pytest.raises(sqlite3.IntegrityError):
            raw.execute("UPDATE log SET body='x'")
        with pytest.raises(sqlite3.IntegrityError):
            raw.execute("DELETE FROM log")
    finally:
        raw.close()
    w1.close()


def test_a_tampered_stored_record_aborts_a_production_load(tmp_path: Path) -> None:
    db = tmp_path / "knowledge.sqlite"
    wp = World(production=True)
    with KnowledgeStore.open_sqlite(db, wp.dir, production=True) as s:
        s.add(wp.claim("c1", add=False))
    raw = sqlite3.connect(str(db))
    try:
        raw.execute("DROP TRIGGER immutable_log_update")  # a hostile process with file access
        raw.execute("UPDATE log SET body = replace(body, 'widgets', 'gadgets')")
        raw.commit()
    finally:
        raw.close()
    with pytest.raises(KnowledgeStoreError):
        KnowledgeStore.open_sqlite(db, wp.dir, production=True)
    wp.close()


def test_a_garbage_row_aborts_the_load(tmp_path: Path) -> None:
    db = tmp_path / "knowledge.sqlite"
    w1 = World()
    s = KnowledgeStore.open_sqlite(db, w1.dir, production=False)
    s.close()
    raw = sqlite3.connect(str(db))
    try:
        raw.execute("INSERT INTO log(kind, body) VALUES ('record', '{\"rtype\": \"nope\"}')")
        raw.commit()
    finally:
        raw.close()
    with pytest.raises(KnowledgeStoreError):
        KnowledgeStore.open_sqlite(db, w1.dir, production=False)
    w1.close()


def test_memory_store_close_is_idempotent(w: World) -> None:
    w.store.close()
    w.store.close()
