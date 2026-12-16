"""``LibrarySourcePort`` against a SYNTHETIC mini library (never the real corpus)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest

from myrabbi.learning import LearningConfig, LearningEngine, LibrarySourcePort, Track, parse_command
from myrabbi.learning.gating import displayable
from myrabbi.library.collections import CC_BY_SA_POLICY, CORE_POLICY
from myrabbi.library.models import (
    Collection,
    EditionRecord,
    ProvenanceStep,
    VerificationStatus,
    WorkRecord,
    edition_id_for,
)
from myrabbi.library.store import LibraryStore
from myrabbi.retrieval.engine import Retriever
from myrabbi.retrieval.index import build_index
from myrabbi.sources.license import classify_license

VT = "Synthetic Lib Ed"
SID = "session-lib12345"


def _ed(
    work: str, vt: str = VT, lic: str = "Public Domain", coll: Collection = Collection.CORE
) -> EditionRecord:
    return EditionRecord(
        edition_id=edition_id_for("sefaria", work, vt, "en"),
        work_id=work,
        collection=coll,
        provider="sefaria",
        version_title=vt,
        language="en",
        source_url="https://example.invalid/x",
        license_raw=lic,
        license_class=classify_license(lic).value,
        upstream_object="o",
        upstream_generation="1",
        upstream_md5="m",
        content_sha256="0" * 64,
        segment_count=0,
        imported_at=datetime(2026, 1, 1, tzinfo=UTC),
        provenance=(ProvenanceStep(step="upstream", detail={}),),
    )


ROWS = [
    ("Genesis 1:1", "Genesis 1", "synthetic library alpha beta gamma"),
    ("Genesis 1:2", "Genesis 1", "synthetic library second segment text"),
    ("Genesis 2:1", "Genesis 2", "synthetic library third segment text"),
]


@pytest.fixture
def lib() -> Iterator[tuple[LibraryStore, Retriever]]:
    s = LibraryStore(policy=CORE_POLICY)
    for w in ("Genesis", "Synth Commentary", "Held Work", "Other Work"):
        s.add_work(WorkRecord(work_id=w, en_title=w))
    s.add_edition(_ed("Genesis"), ROWS)
    s.add_edition(_ed("Genesis", vt="Second Synthetic Ed", lic="CC-BY"), ROWS[:2])
    held, _ = s.add_edition(_ed("Genesis", vt="Held Synthetic Ed"), ROWS)
    s.mark_status(held.edition_id, VerificationStatus.RIGHTS_HOLD)
    s.add_edition(
        _ed("Synth Commentary"),
        [("Synth Commentary 1:1:1", "Synth Commentary 1:1", "synthetic library commentary gloss")],
    )
    s.add_edition(
        _ed("Other Work"), [("Other Work 1:1", "Other Work 1", "synthetic other work segment")]
    )
    build_index(s)
    s.raw().execute(
        "INSERT INTO relationships VALUES ('Synth Commentary 1:1:1','Genesis 1:1','commentary','t')"
    )
    # the reverse direction must NOT be offered as commentary on the commentary's own base
    s.raw().execute(
        "INSERT INTO relationships VALUES ('Genesis 1:2','Other Work 1:1','commentary','t')"
    )
    yield s, Retriever(s)
    s.close()


def _port(lib: tuple[LibraryStore, Retriever]) -> LibrarySourcePort:
    return LibrarySourcePort(lib[1], lib[0])


def test_editions_exclude_rights_hold_and_are_sorted(lib: tuple[LibraryStore, Retriever]) -> None:
    eds = _port(lib).editions("Genesis 1:1")
    assert [e.version_title for e in eds] == ["Second Synthetic Ed", VT]


def test_fetch_returns_real_segment_with_provenance(lib: tuple[LibraryStore, Retriever]) -> None:
    seg = _port(lib).fetch("Genesis 1:1", VT)
    assert seg is not None and seg.edition.license == "Public Domain"
    assert seg.provenance.content_sha256


def test_held_edition_is_refused_by_the_gate_even_if_asked_for_by_name(
    lib: tuple[LibraryStore, Retriever],
) -> None:
    d = displayable(_port(lib), "Genesis 1:1", "Held Synthetic Ed")
    assert d.quote is None


def test_neighbours_follow_stored_order_within_one_edition(
    lib: tuple[LibraryStore, Retriever],
) -> None:
    p = _port(lib)
    mid = p.neighbours("Genesis 1:2", VT)
    assert (mid.previous, mid.next) == ("Genesis 1:1", "Genesis 2:1")
    first = p.neighbours("Genesis 1:1", VT)
    assert first.previous is None and first.next == "Genesis 1:2"
    nothing = p.neighbours("Genesis 9:9", VT)
    assert nothing.previous is None and nothing.next is None


def test_commentary_refs_only_in_the_commentary_to_base_direction(
    lib: tuple[LibraryStore, Retriever],
) -> None:
    p = _port(lib)
    c = p.commentary_refs("Genesis 1:1")
    assert [(x.ref, x.work_id) for x in c] == [("Synth Commentary 1:1:1", "Synth Commentary")]
    assert p.commentary_refs("Synth Commentary 1:1:1") == ()  # base is not a commentary on it
    assert p.commentary_refs("Other Work 1:1")[0].ref == "Genesis 1:2"


def test_share_alike_edition_in_its_own_collection_is_never_shown() -> None:
    sa = LibraryStore(collection=Collection.CC_BY_SA, policy=CC_BY_SA_POLICY)
    try:
        sa.add_work(WorkRecord(work_id="Genesis", en_title="Genesis"))
        sa.add_edition(_ed("Genesis", vt="SA Ed", lic="CC-BY-SA", coll=Collection.CC_BY_SA), ROWS)
        build_index(sa)
        port = LibrarySourcePort(Retriever(sa), sa)
        assert displayable(port, "Genesis 1:1", "SA Ed").failure == "license-not-allowed"
        r = LearningEngine(port).start(SID, Track.CHUMASH, "Genesis 1:1")
        assert not r.output.quotes()
    finally:
        sa.close()


def test_engine_runs_a_session_over_the_library_port(lib: tuple[LibraryStore, Retriever]) -> None:
    eng = LearningEngine(_port(lib), config=LearningConfig(preferred_editions=(VT,)))
    r = eng.start(SID, Track.CHUMASH, "Genesis 1:1")
    assert r.output.quotes()[0].text == "synthetic library alpha beta gamma"
    assert r.state.edition == VT
    s = eng.step(r.state, parse_command("commentary"))
    assert len(s.state.commentary) == 1
    o = eng.step(s.state, parse_command("open 1"))
    assert o.output.quotes()[0].text == "synthetic library commentary gloss"
    n = eng.step(r.state, parse_command("next"))
    assert n.state.position == "Genesis 1:2"
    n2 = eng.step(n.state, parse_command("next"))
    assert n2.state.position == "Genesis 2:1"
    q = eng.step(n2.state, parse_command("quiz me"))
    assert q.state.quiz is not None


def test_library_connection_is_not_closed_or_written_by_the_port(
    lib: tuple[LibraryStore, Retriever],
) -> None:
    store = lib[0]
    before = store.segment_count()
    p = _port(lib)
    p.editions("Genesis 1:1")
    p.commentary_refs("Genesis 1:1")
    assert store.segment_count() == before
