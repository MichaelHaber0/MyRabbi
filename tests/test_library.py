"""Versioned immutable library, licence gating, CC-BY-SA quarantine, ref building."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from myrabbi.errors import SourceRejectedError
from myrabbi.library.collections import (
    CC_BY_SA_POLICY,
    CORE_POLICY,
    CollectionNotAuthorizedError,
    manifest_for,
    open_cc_by_sa_collection,
)
from myrabbi.library.models import (
    Collection,
    EditionRecord,
    ProvenanceStep,
    VerificationStatus,
    WorkRecord,
    edition_id_for,
)
from myrabbi.library.refs import UnsupportedShape, rows_from_version
from myrabbi.library.store import LibraryError, LibraryStore
from myrabbi.sources.license import classify_license

Rows = list[tuple[str, str, str]]


def edition(
    version_title: str = "Synthetic Ed A",
    license_raw: str = "Public Domain",
    work: str = "SynthWork",
    lang: str = "en",
    collection: Collection = Collection.CORE,
) -> EditionRecord:
    return EditionRecord(
        edition_id=edition_id_for("sefaria", work, version_title, lang),
        work_id=work,
        collection=collection,
        provider="sefaria",
        version_title=version_title,
        language=lang,
        source_url="https://example.invalid/x",
        license_raw=license_raw,
        license_class=classify_license(license_raw).value,
        upstream_object="json/x.json",
        upstream_generation="1",
        upstream_md5="m",
        content_sha256="0" * 64,
        segment_count=0,
        imported_at=datetime(2026, 1, 1, tzinfo=UTC),
        provenance=(ProvenanceStep(step="upstream", detail={"k": "v"}),),
    )


ROWS: Rows = [
    ("SynthWork 1:1", "SynthWork 1", "first synthetic words"),
    ("SynthWork 1:2", "SynthWork 1", "second synthetic words"),
]


@pytest.fixture
def lib() -> Iterator[LibraryStore]:
    s = LibraryStore(policy=CORE_POLICY)
    s.add_work(WorkRecord(work_id="SynthWork", en_title="SynthWork"))
    yield s
    s.close()


def test_import_is_idempotent_and_changes_create_new_versions(lib: LibraryStore) -> None:
    e1, created = lib.add_edition(edition(), ROWS)
    assert created and e1.record_version == 1 and e1.segment_count == 2
    again, created2 = lib.add_edition(edition(), ROWS)
    assert not created2 and again.content_sha256 == e1.content_sha256
    changed = [(ROWS[0][0], ROWS[0][1], "first synthetic words EDITED"), ROWS[1]]
    e2, created3 = lib.add_edition(edition(), changed)
    assert created3 and e2.record_version == 2 and e2.supersedes_version == 1
    assert e2.content_version == 2
    # the old content is still there, untouched
    old = {s.ref: s.text for s in lib.segments_of(e1.edition_id, version=1)}
    assert old["SynthWork 1:1"] == "first synthetic words"
    new = {s.ref: s.text for s in lib.segments_of(e1.edition_id)}
    assert new["SynthWork 1:1"].endswith("EDITED")


def test_new_content_never_inherits_a_verified_status(lib: LibraryStore) -> None:
    e1, _ = lib.add_edition(edition(), ROWS)
    lib.mark_status(e1.edition_id, VerificationStatus.LICENSE_REVIEWED)
    e3, _ = lib.add_edition(
        edition(), [(ROWS[0][0], ROWS[0][1], "different words entirely"), ROWS[1]]
    )
    assert e3.verification_status is VerificationStatus.UNVERIFIED


def test_status_change_appends_history_without_copying_text(lib: LibraryStore) -> None:
    e1, _ = lib.add_edition(edition(), ROWS)
    before = lib.segment_count()
    e2 = lib.mark_status(e1.edition_id, VerificationStatus.HASH_VERIFIED)
    assert e2.record_version == 2 and lib.segment_count() == before
    assert len(list(lib.editions(latest_only=False))) == 2


def test_conflicting_editions_are_separate_records(lib: LibraryStore) -> None:
    a, _ = lib.add_edition(edition("Edition A"), ROWS)
    b, _ = lib.add_edition(
        edition("Edition B"), [(ROWS[0][0], ROWS[0][1], "variant reading"), ROWS[1]]
    )
    assert a.edition_id != b.edition_id
    assert {e.version_title for e in lib.editions()} == {"Edition A", "Edition B"}
    seg_a, seg_b = lib.get("SynthWork 1:1", "Edition A"), lib.get("SynthWork 1:1", "Edition B")
    assert seg_a is not None and seg_b is not None and seg_a.text != seg_b.text


@pytest.mark.parametrize("table", ["works", "editions", "segments"])
def test_records_cannot_be_updated_or_deleted(lib: LibraryStore, table: str) -> None:
    lib.add_edition(edition(), ROWS)
    for stmt in (f"UPDATE {table} SET rowid=rowid", f"DELETE FROM {table}"):  # noqa: S608
        with pytest.raises(sqlite3.DatabaseError, match="immutable"):
            lib.raw().execute(stmt)


def test_duplicate_refs_and_empty_editions_are_rejected(lib: LibraryStore) -> None:
    with pytest.raises(SourceRejectedError):
        lib.add_edition(edition(), [ROWS[0], ROWS[0]])
    with pytest.raises(SourceRejectedError):
        lib.add_edition(edition(), [])


@pytest.mark.parametrize(
    "lic", ["CC-BY-NC", "CC-BY-SA", "CC-BY-NC-SA", "Copyright", "unknown", "", "CC-BY-ND"]
)
def test_core_collection_rejects_everything_but_pd_cc0_ccby(lib: LibraryStore, lic: str) -> None:
    with pytest.raises(SourceRejectedError):
        lib.add_edition(edition(license_raw=lic), ROWS)


@pytest.mark.parametrize("lic", ["Public Domain", "PD", "CC0", "CC-BY"])
def test_core_collection_accepts_permissive_licences(lib: LibraryStore, lic: str) -> None:
    lib.add_edition(edition(f"E {lic}", license_raw=lic), ROWS)


def test_database_is_bound_to_its_collection(tmp_path: Path) -> None:
    p = tmp_path / "c.db"
    LibraryStore(p, collection=Collection.CORE, policy=CORE_POLICY).close()
    with pytest.raises(LibraryError, match="belongs to collection"):
        LibraryStore(p, collection=Collection.CC_BY_SA, policy=CC_BY_SA_POLICY)


# ---- CC-BY-SA quarantine ---------------------------------------------------------------


def _sa_db(tmp_path: Path) -> Path:
    p = tmp_path / "sa.db"
    s = LibraryStore(p, collection=Collection.CC_BY_SA, policy=CC_BY_SA_POLICY)
    s.add_edition(edition("SA Ed", "CC-BY-SA", collection=Collection.CC_BY_SA), ROWS)
    s.close()
    return p


def test_sa_text_is_stored_only_in_the_sa_collection(tmp_path: Path, lib: LibraryStore) -> None:
    with pytest.raises(SourceRejectedError):
        lib.add_edition(edition("SA Ed", "CC-BY-SA"), ROWS)
    s = LibraryStore(_sa_db(tmp_path), collection=Collection.CC_BY_SA, policy=CC_BY_SA_POLICY)
    try:
        assert s.segment_count() == 2
        with pytest.raises(SourceRejectedError):  # and PD does not belong in the SA db either
            s.add_edition(edition("PD Ed", "Public Domain"), ROWS)
    finally:
        s.close()


def test_sa_collection_cannot_be_opened_without_authorization(tmp_path: Path) -> None:
    db = _sa_db(tmp_path)
    shipped = Path(__file__).parent.parent / "docs" / "legal" / "CCBYSA_AUTHORIZATION.json"
    assert json.loads(shipped.read_text())["status"] == "not-authorized"
    with pytest.raises(CollectionNotAuthorizedError, match="not-authorized"):
        open_cc_by_sa_collection(db, shipped)
    with pytest.raises(CollectionNotAuthorizedError):
        open_cc_by_sa_collection(db, tmp_path / "missing.json")


def test_sa_authorization_must_match_the_manifest(tmp_path: Path) -> None:
    db = _sa_db(tmp_path)
    auth = tmp_path / "auth.json"
    auth.write_text(json.dumps({"status": "authorized", "manifest_sha256": "0" * 64}))
    with pytest.raises(CollectionNotAuthorizedError, match="manifest"):
        open_cc_by_sa_collection(db, auth)
    s = LibraryStore(db, collection=Collection.CC_BY_SA, policy=CC_BY_SA_POLICY)
    m = manifest_for(s)
    s.close()
    assert "Share-alike" in m.distribution_restrictions
    assert m.entries[0].original_license == "CC-BY-SA" and m.entries[0].attribution
    auth.write_text(json.dumps({"status": "authorized", "manifest_sha256": m.digest()}))
    opened = open_cc_by_sa_collection(db, auth)
    opened.close()


# ---- ref building --------------------------------------------------------------------------


def _schema(title: str, **node: object) -> dict[str, object]:
    return {"title": title, "schema": node}


def test_jagged_array_refs_skip_empty_leaves() -> None:
    schema = _schema("T", nodeType="JaggedArrayNode", depth=2, addressTypes=["Perek", "Pasuk"])
    out = rows_from_version({"title": "T", "text": [["a b", "", "c d"], [], ["e f"]]}, schema)
    assert out == [("T 1:1", "T 1", "a b"), ("T 1:3", "T 1", "c d"), ("T 3:1", "T 3", "e f")]


def test_talmud_addresses_are_dafim() -> None:
    schema = _schema("Tr", nodeType="JaggedArrayNode", depth=2, addressTypes=["Talmud", "Integer"])
    out = rows_from_version({"title": "Tr", "text": [[], [], ["x y"], ["z w"]]}, schema)
    assert [r[0] for r in out] == ["Tr 2a:1", "Tr 2b:1"]


def test_complex_schema_nodes() -> None:
    schema = _schema(
        "C",
        nodeType="SchemaNode",
        nodes=[
            {
                "nodeType": "JaggedArrayNode",
                "depth": 1,
                "addressTypes": ["Integer"],
                "default": True,
            },
            {
                "nodeType": "JaggedArrayNode",
                "depth": 1,
                "addressTypes": ["Integer"],
                "key": "Intro",
            },
        ],
    )
    out = rows_from_version({"title": "C", "text": {"": ["one"], "Intro": ["two"]}}, schema)
    assert [r[0] for r in out] == ["C 1", "C, Intro 1"]


@pytest.mark.parametrize(
    "text",
    ["just a string", {"a": ["x"]}, [["too", ["deep"]]], [[1]]],
)
def test_unsupported_shapes_are_refused_not_guessed(text: object) -> None:
    schema = _schema("T", nodeType="JaggedArrayNode", depth=2, addressTypes=["Perek", "Pasuk"])
    with pytest.raises(UnsupportedShape):
        rows_from_version({"title": "T", "text": text}, schema)


def test_schema_for_a_different_title_is_refused() -> None:
    schema = _schema("Other", nodeType="JaggedArrayNode", depth=1, addressTypes=["Integer"])
    with pytest.raises(UnsupportedShape):
        rows_from_version({"title": "T", "text": ["x"]}, schema)
