"""NL retrieval on a tiny synthetic library (no real corpus, no network)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from myrabbi.hebrew.normalize import search_form
from myrabbi.retrieval.lexdb import LexDB, build_lexdb
from myrabbi.retrieval.nl import NLConfig, NLRetriever

SEGMENTS = [
    # (edition_id, work_id, lang, classification, status, ref, text)
    (
        "e1",
        "Genesis",
        "en",
        "written-torah",
        "UNVERIFIED",
        "Genesis 1:1",
        "In the beginning God created the heaven and the earth.",
    ),
    (
        "e1",
        "Genesis",
        "en",
        "written-torah",
        "UNVERIFIED",
        "Genesis 1:2",
        "And the earth was waste and void; and darkness was upon the face of the deep.",
    ),
    (
        "e2",
        "Jonah",
        "en",
        "nevi'im-ketuvim",
        "UNVERIFIED",
        "Jonah 2:1",
        "Now the LORD had prepared a great fish to swallow up Jonah.",
    ),
    (
        "e3",
        "Rashi on Genesis",
        "en",
        "commentary",
        "UNVERIFIED",
        "Rashi on Genesis 1:1:1",
        "Rashi: the verse teaches why the creation began with the letter bet.",
    ),
    (
        "e4",
        "Mishneh Torah, Sabbath",
        "en",
        "halachic-code",
        "UNVERIFIED",
        "Mishneh Torah, Sabbath 5:1",
        "One who cooks on Shabbat willfully is liable.",
    ),
    (
        "e5",
        "Mishnah Shabbat",
        "he",
        "mishnah-tosefta",
        "UNVERIFIED",
        "Mishnah Shabbat 1:1",
        "יציאות השבת שתים שהן ארבע בפנים",
    ),
    (
        "e6",
        "Held Work",
        "en",
        "written-torah",
        "RIGHTS_HOLD",
        "Held 1:1",
        "great fish swallow secret held text",
    ),
]


@pytest.fixture
def paths(tmp_path: Path) -> tuple[Path, Path]:
    lib = tmp_path / "lib.db"
    db = sqlite3.connect(lib)
    db.executescript(
        """
        CREATE TABLE works (work_id TEXT NOT NULL, record_version INTEGER NOT NULL, body TEXT NOT NULL);
        CREATE TABLE editions (edition_id TEXT NOT NULL, record_version INTEGER NOT NULL, body TEXT NOT NULL);
        CREATE TABLE segments (edition_id TEXT NOT NULL, edition_version INTEGER NOT NULL, ref TEXT NOT NULL,
          ordinal INTEGER NOT NULL, section_ref TEXT NOT NULL, text TEXT NOT NULL, text_sha256 TEXT NOT NULL);
        CREATE VIRTUAL TABLE fts USING fts5(norm, content='', contentless_delete=1,
          tokenize='unicode61 remove_diacritics 0');
        """
    )
    seen: set[str] = set()
    for i, (eid, work, lang, cls, status, ref, text) in enumerate(SEGMENTS):
        if eid not in seen:
            seen.add(eid)
            db.execute(
                "INSERT INTO works VALUES (?,?,?)",
                (work, 1, json.dumps({"work_id": work, "classification": cls, "categories": []})),
            )
            db.execute(
                "INSERT INTO editions VALUES (?,?,?)",
                (
                    eid,
                    1,
                    json.dumps(
                        {
                            "edition_id": eid,
                            "work_id": work,
                            "language": lang,
                            "version_title": "t",
                            "content_version": 1,
                            "verification_status": status,
                            "record_version": 1,
                        }
                    ),
                ),
            )
        db.execute("INSERT INTO segments VALUES (?,?,?,?,?,?,?)", (eid, 1, ref, i, ref, text, "x"))
        db.execute("INSERT INTO fts(rowid, norm) VALUES (?, ?)", (i + 1, search_form(text)))
    db.commit()
    db.close()
    lex = tmp_path / "lex.db"
    build_lexdb(lib, lex)
    return lib, lex


@pytest.fixture
def make(paths: tuple[Path, Path]) -> Iterator[Callable[..., NLRetriever]]:
    opened: list[NLRetriever] = []

    def _make(cfg: NLConfig | None = None) -> NLRetriever:
        lib, lex = paths
        conn = sqlite3.connect(f"file:{lib}?mode=ro&immutable=1", uri=True)
        r = NLRetriever(conn, LexDB(lex), config=cfg)
        opened.append(r)
        return r

    yield _make
    for r in opened:
        r.close()


def test_natural_language_question_finds_passage_that_and_semantics_would_miss(
    make: Callable[..., NLRetriever],
) -> None:
    r = make()
    res = r.search("Who was swallowed by a great fish?")
    assert res.refs()[0] == "Jonah 2:1"


def test_rights_hold_edition_is_never_returned(make: Callable[..., NLRetriever]) -> None:
    r = make()
    refs = r.search("great fish swallow secret held text").refs()
    assert "Held 1:1" not in refs


def test_transliterated_term_reaches_hebrew_text(make: Callable[..., NLRetriever]) -> None:
    r = make()
    refs = r.search("shabbos yetziot").refs()
    assert "Mishnah Shabbat 1:1" in refs[:3]


def test_lexicon_links_english_term_to_hebrew_passage(make: Callable[..., NLRetriever]) -> None:
    r = make()
    assert "Mishnah Shabbat 1:1" in r.search("sabbath").refs()[:3]


def test_commentary_hit_nominates_base_verse(make: Callable[..., NLRetriever]) -> None:
    r = make()
    res = r.search("why did creation begin with the letter bet")
    assert "Rashi on Genesis 1:1:1" in res.refs()
    assert "Genesis 1:1" in res.refs()
    base = next(c for c in res.candidates if c.ref == "Genesis 1:1")
    assert base.via in {"commentary-base", "direct"}


def test_no_concepts_means_no_results_and_zero_evidence(make: Callable[..., NLRetriever]) -> None:
    res = make().search("what is the")
    assert res.candidates == [] and res.evidence.top_coverage == 0.0


def test_library_db_is_not_modified(
    make: Callable[..., NLRetriever], paths: tuple[Path, Path]
) -> None:
    lib, _ = paths
    before = lib.read_bytes()
    make().search("great fish")
    assert lib.read_bytes() == before


def test_ablation_flags_change_behaviour_without_error(make: Callable[..., NLRetriever]) -> None:
    off = NLConfig(
        stopwords=False,
        lexicon=False,
        morphology=False,
        translit=False,
        routing=False,
        coverage=False,
        phrase_bonus=False,
        commentary_base=False,
        followup=False,
        authority=False,
    )
    res = make(off).search("great fish")
    assert res.refs()[0] == "Jonah 2:1"


def test_followup_context_adds_down_weighted_concepts(make: Callable[..., NLRetriever]) -> None:
    r = make()
    res = r.search("and what happened to him?", ("Who was swallowed by a great fish?",))
    assert any(c.ctx for c in res.concepts)


def test_longest_run_counts_contiguous_tokens() -> None:
    from myrabbi.retrieval.nl import _longest_run

    assert _longest_run(["a", "b", "c", "d"], ["x", "a", "b", "c", "y"]) == 3
    assert _longest_run(["a", "b"], ["b", "a"]) == 1
    assert _longest_run(["a"], []) == 0


def test_quote_pin_prefers_the_verbatim_segment(make: Callable[..., NLRetriever]) -> None:
    r = make()
    q = "the earth was waste and void and darkness was upon the face of the deep"
    res = r.search(q)
    assert res.refs()[0] == "Genesis 1:2"
    pinned = res.candidates[0].score
    r.config = NLConfig(quote_pin=False)
    unpinned = r.search(q).candidates[0].score
    assert pinned > unpinned


def test_quote_pin_ignores_short_queries(make: Callable[..., NLRetriever]) -> None:
    r = make()
    short = r.search("the earth was waste")  # 4 tokens: below quote_min_tokens
    r.config = NLConfig(quote_pin=False)
    assert short.candidates[0].score == pytest.approx(
        r.search("the earth was waste").candidates[0].score
    )
