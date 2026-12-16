"""JSON import/export of reviewed knowledge. Synthetic records only."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from myrabbi.knowledge import (
    BUNDLE_FORMAT,
    Composer,
    Composition,
    KnowledgeRevocation,
    KnowledgeStore,
    KnowledgeStoreError,
    export_bundle,
    import_bundle,
    parse_bundle,
    sign_revocation,
)
from myrabbi.knowledge.bundle import MAX_BUNDLE_BYTES, MAX_BUNDLE_RECORDS
from tests.knowledge_helpers import DATE, POLICY, PROFILE, World


@pytest.fixture
def src() -> Iterator[World]:
    w = World()
    w.claim("c1", "alpha statement")
    w.claim("c2", "beta statement")
    w.term("t1")
    yield w
    w.close()


@pytest.fixture
def dst(src: World) -> Iterator[KnowledgeStore]:
    s = KnowledgeStore(src.dir, production=False)
    yield s
    s.close()


def _revocation(w: World, rid: str) -> KnowledgeRevocation:
    return sign_revocation(
        KnowledgeRevocation(record_id=rid, reason="synthetic", reviewer_id=w.rid, at=DATE),
        key=w.key,
    )


def test_export_is_deterministic_json_with_the_format_tag(src: World) -> None:
    a, b = export_bundle(src.store), export_bundle(src.store)
    assert a == b
    assert json.loads(a)["format"] == BUNDLE_FORMAT
    assert len(json.loads(a)["records"]) == 3


def test_roundtrip_preserves_records_hashes_and_compositions(
    src: World, dst: KnowledgeStore
) -> None:
    rep = import_bundle(dst, export_bundle(src.store))
    assert rep.records_added == 3 and rep.revocations_added == 0
    assert dst.records() == src.store.records()
    first = Composer(src.store).compose_records(["c1", "c2"], PROFILE, policy_version=POLICY)
    second = Composer(dst).compose_records(["c1", "c2"], PROFILE, policy_version=POLICY)
    assert isinstance(first, Composition) and isinstance(second, Composition)
    assert first.text == second.text


def test_reimport_is_idempotent(src: World, dst: KnowledgeStore) -> None:
    text = export_bundle(src.store)
    import_bundle(dst, text)
    rep = import_bundle(dst, text)
    assert rep.records_added == 0 and rep.revocations_added == 0
    assert len(dst) == 3


def test_revocations_travel_in_the_bundle(src: World, dst: KnowledgeStore) -> None:
    src.store.revoke(_revocation(src, "c1"))
    rep = import_bundle(dst, export_bundle(src.store))
    assert rep.revocations_added == 1 and dst.is_revoked("c1", 1)
    r = Composer(dst).compose_records(["c1"], PROFILE, policy_version=POLICY)
    assert not isinstance(r, Composition)


def test_a_tampered_record_in_a_workspace_is_held_but_never_served(
    src: World, dst: KnowledgeStore
) -> None:
    data = json.loads(export_bundle(src.store))
    first = next(r for r in data["records"] if r["rtype"] == "claim")
    first["statement"] = "[SYNTHETIC] edited after approval"
    import_bundle(dst, json.dumps(data))
    held = dst.get(first["record_id"])
    assert held is not None and dst.ineligibility(held)
    r = Composer(dst).compose_records([first["record_id"]], PROFILE, policy_version=POLICY)
    assert not isinstance(r, Composition)


def test_a_tampered_record_makes_a_production_import_add_nothing() -> None:
    a = World(production=True)
    try:
        a.claim("p1", "gamma statement")
        a.claim("p2", "delta statement")
        data = json.loads(export_bundle(a.store))
        data["records"][-1]["statement"] = "[TEST-FIXTURE] edited after approval"
        target = KnowledgeStore(a.dir, production=True)
        try:
            with pytest.raises(KnowledgeStoreError):
                import_bundle(target, json.dumps(data))
            assert len(target) == 0
        finally:
            target.close()
    finally:
        a.close()


def test_a_forged_revocation_adds_nothing(src: World, dst: KnowledgeStore) -> None:
    data = json.loads(export_bundle(src.store))
    data["revocations"] = [
        {**json.loads(_revocation(src, "c1").model_dump_json()), "signature": "AAAA"}
    ]
    with pytest.raises(KnowledgeStoreError):
        import_bundle(dst, json.dumps(data))
    assert len(dst) == 0


def test_production_import_rejects_drafts_and_synthetic(src: World) -> None:
    draft = src.claim("d1", approved=False, add=False)
    bundle = json.loads(export_bundle(src.store))
    bundle["records"].append(json.loads(draft.model_dump_json()))
    # unsigned draft refused by a production store
    wp = World(production=True)
    try:
        d = wp.claim("p1", approved=False, add=False)
        text = json.dumps({"format": BUNDLE_FORMAT, "records": [json.loads(d.model_dump_json())]})
        with pytest.raises(KnowledgeStoreError):
            import_bundle(wp.store, text)
        assert len(wp.store) == 0
        # the synthetic bundle exported above is also refused
        with pytest.raises(KnowledgeStoreError):
            import_bundle(wp.store, json.dumps(bundle))
        assert len(wp.store) == 0
    finally:
        wp.close()


def test_production_import_of_approved_non_synthetic_records_works() -> None:
    a, b = World(production=True), World(production=True)
    try:
        a.claim("p1", "gamma statement")
        # both worlds enrol a reviewer with a freshly generated key, so give b the same directory
        b.store.close()
        b.store = KnowledgeStore(a.dir, production=True)
        rep = import_bundle(b.store, export_bundle(a.store))
        assert rep.records_added == 1
    finally:
        a.close()
        b.close()


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not json",
        "[]",
        "{}",
        json.dumps({"format": "other-format", "records": []}),
        json.dumps({"format": BUNDLE_FORMAT, "records": [{"rtype": "mystery"}]}),
        json.dumps({"format": BUNDLE_FORMAT, "unexpected": 1}),
        json.dumps({"format": BUNDLE_FORMAT, "records": "nope"}),
    ],
)
def test_malformed_bundles_are_refused(text: str, dst: KnowledgeStore) -> None:
    with pytest.raises(KnowledgeStoreError):
        import_bundle(dst, text)
    assert len(dst) == 0


def test_oversized_bundle_is_refused_before_parsing() -> None:
    with pytest.raises(KnowledgeStoreError, match="too large"):
        parse_bundle(" " * (MAX_BUNDLE_BYTES + 1))


def test_too_many_entries_are_refused() -> None:
    assert MAX_BUNDLE_RECORDS == 5000  # the documented limit
    revs = [
        {
            "record_id": f"r{i}",
            "reason": "x",
            "reviewer_id": "a",
            "at": "2026-01-01",
            "signature": "AA",
        }
        for i in range(MAX_BUNDLE_RECORDS + 1)
    ]
    text = json.dumps({"format": BUNDLE_FORMAT, "revocations": revs})
    with pytest.raises(KnowledgeStoreError):
        parse_bundle(text)


def test_an_empty_bundle_is_valid_and_adds_nothing(dst: KnowledgeStore) -> None:
    rep = import_bundle(dst, json.dumps({"format": BUNDLE_FORMAT}))
    assert rep.records_added == 0 and rep.revocations_added == 0


def test_import_into_sqlite_persists(src: World, tmp_path: Path) -> None:
    db = tmp_path / "k.db"
    with KnowledgeStore.open_sqlite(db, src.dir, production=False) as s:
        import_bundle(s, export_bundle(src.store))
    with KnowledgeStore.open_sqlite(db, src.dir, production=False) as s2:
        assert len(s2) == 3
