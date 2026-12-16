"""Phase 3 review candidates: the committed data files, the sidecar and the index.

No corpus is needed. Every check reads the committed JSON/Markdown, or builds a tiny synthetic
corpus. Nothing here is a religious approval: candidates are UNAPPROVED questions only.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from scripts.make_candidates import (
    COMMON_CHECKLIST,
    NEW_SPECS,
    NOT_SUITABLE,
    SPECS,
    TIERS,
    all_specs,
    build,
    build_meta,
    make_package,
    render_index,
)

from myrabbi.library.collections import CORE_POLICY
from myrabbi.library.models import (
    Collection,
    EditionRecord,
    ProvenanceStep,
    WorkRecord,
    edition_id_for,
)
from myrabbi.library.store import LibraryStore
from myrabbi.retrieval.index import build_index
from myrabbi.review import TOPICS, CandidatePackage, ReviewWorkspace
from myrabbi.sources.license import classify_license

ROOT = Path(__file__).resolve().parents[1]
CAND_DIR = ROOT / "data" / "review" / "candidates"
META_PATH = ROOT / "data" / "review" / "candidate_meta.json"
INDEX_PATH = ROOT / "data" / "review" / "CANDIDATE_INDEX.md"

# Sentences that read as a ruling. Questions legitimately say "is it permitted ...?", so the
# question fields are only held to the narrower declarative patterns.
RULING = re.compile(
    r"\b(you must|you should|you may not|you are (?:required|obligated|forbidden)|"
    r"it is (?:forbidden|prohibited|obligatory|mandatory|a mitzvah)|"
    r"one must|one should|one is (?:required|obligated|forbidden)|"
    r"is forbidden to|is prohibited to|is obligated to|is required to|the halakhah is|"
    r"the halacha is|the law is|the ruling is)\b",
    re.IGNORECASE,
)
PERSONAL = re.compile(r"\b(i|me|my|mine|myself|we|us|our|ours|i'm|i've|i'd)\b", re.IGNORECASE)
CONTACT = re.compile(r"(@\w+\.\w+|https?://|www\.|\b\d{3}[-. ]\d{3}[-. ]\d{4}\b)")
ANCHOR = re.compile(r"^[A-Z][A-Za-z'’]*(?:[ ,]+[A-Za-z'’]+)* \d+[ab]?(?::\d+[ab]?)+$")
SHA = re.compile(r"^[0-9a-f]{64}$")
REQUIRED_META = (
    "priority_tier",
    "topic",
    "area",
    "why_prioritized",
    "missing_circumstances",
    "known_areas_of_difference_questions",
    "suggested_authorities_and_works",
    "suggested_works_note",
    "reviewer_checklist",
    "anchors",
)


def _raw_files() -> list[Path]:
    return sorted(CAND_DIR.glob("*.json"))


@pytest.fixture(scope="module")
def raw() -> dict[str, dict[str, Any]]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in _raw_files()}


@pytest.fixture(scope="module")
def packages() -> list[CandidatePackage]:
    return [
        CandidatePackage.model_validate_json(p.read_text(encoding="utf-8")) for p in _raw_files()
    ]


@pytest.fixture(scope="module")
def meta() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(META_PATH.read_text(encoding="utf-8"))
    return data


@pytest.fixture(scope="module")
def index_text() -> str:
    return INDEX_PATH.read_text(encoding="utf-8")


def _strings(obj: Any) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in _strings(v)]
    if isinstance(obj, list | tuple):
        return [s for v in obj for s in _strings(v)]
    return []


def _questions(p: CandidatePackage) -> list[str]:
    return [p.canonical_question, *p.question_variants]


def _free_text(p: CandidatePackage) -> list[str]:
    """Every non-evidence, non-question string of a package (the default define-lines excluded)."""
    default = set(CandidatePackage.model_fields["reviewer_must_define"].default)
    return [s for s in (*p.reviewer_must_define, p.notes) if s not in default]


# ---------------------------------------------------------------- the data files


def test_at_least_100_candidate_files() -> None:
    assert len(_raw_files()) >= 100


def test_every_file_validates_against_the_model(packages: list[CandidatePackage]) -> None:
    assert len(packages) == len(_raw_files())


def test_file_name_matches_candidate_id(packages: list[CandidatePackage]) -> None:
    assert [p.candidate_id for p in packages] == [f.stem for f in _raw_files()]


def test_candidate_ids_are_unique(packages: list[CandidatePackage]) -> None:
    ids = [p.candidate_id for p in packages]
    assert len(ids) == len(set(ids))


def test_candidate_ids_are_clean_slugs(packages: list[CandidatePackage]) -> None:
    assert all(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", p.candidate_id) for p in packages)


def test_every_candidate_is_unapproved_with_no_answer(packages: list[CandidatePackage]) -> None:
    assert all(p.status == "UNAPPROVED-CANDIDATE" for p in packages)
    assert all(p.proposed_answer is None for p in packages)


def test_no_file_carries_an_answer_or_source_text_field(raw: dict[str, dict[str, Any]]) -> None:
    banned = {"answer", "ruling", "text", "approved", "signature", "reviewer"}
    for cid, d in raw.items():
        assert not banned & set(d), cid
        for e in d["retrieved_evidence"]:
            assert set(e) == {
                "ref",
                "version_title",
                "language",
                "license_label",
                "text_sha256",
                "retrieval_query",
            }, cid


def test_evidence_is_identifiers_and_hashes_only(packages: list[CandidatePackage]) -> None:
    for p in packages:
        assert p.retrieved_evidence, p.candidate_id
        for e in p.retrieved_evidence:
            assert SHA.match(e.text_sha256)
            assert len(e.ref) < 400
            assert len(e.version_title) < 300


def test_every_topic_is_valid_and_all_topics_covered(packages: list[CandidatePackage]) -> None:
    assert {p.topic for p in packages} == set(TOPICS)


def test_questions_are_neutral_and_well_formed(packages: list[CandidatePackage]) -> None:
    for p in packages:
        for q in _questions(p):
            assert q.rstrip().endswith("?"), (p.candidate_id, q)
            assert 5 <= len(q) <= 300
            assert not PERSONAL.search(q), (p.candidate_id, q)


def test_no_ruling_like_imperatives_outside_questions(packages: list[CandidatePackage]) -> None:
    for p in packages:
        for s in _free_text(p):
            assert not RULING.search(s), (p.candidate_id, s)


def test_questions_do_not_embed_a_ruling(packages: list[CandidatePackage]) -> None:
    for p in packages:
        for q in _questions(p):
            assert not RULING.search(q), (p.candidate_id, q)


def test_reviewer_must_define_lists_the_default_and_circumstances(
    packages: list[CandidatePackage],
) -> None:
    default = CandidatePackage.model_fields["reviewer_must_define"].default
    for p in packages:
        assert tuple(p.reviewer_must_define[: len(default)]) == tuple(default)


def test_notes_state_tier_and_unreviewed(packages: list[CandidatePackage]) -> None:
    for p in packages:
        assert re.search(r"Priority P[123] \(engineer opinion, UNVERIFIED\)", p.notes)
        assert "NOT reviewed" in p.notes
        assert "NOT an answer" in p.notes


def test_no_personal_data_or_contact_details_anywhere(
    raw: dict[str, dict[str, Any]], meta: dict[str, Any], index_text: str
) -> None:
    texts = [s for d in raw.values() for s in _strings(d)]
    texts += _strings(meta)
    texts.append(index_text)
    for s in texts:
        assert not CONTACT.search(s), s


def test_all_six_topics_have_a_tier_one_or_two_candidate(
    packages: list[CandidatePackage], meta: dict[str, Any]
) -> None:
    tiers = meta["candidates"]
    for topic in TOPICS:
        got = {tiers[p.candidate_id]["priority_tier"] for p in packages if p.topic == topic}
        assert got & {"P1", "P2"}, topic


# ---------------------------------------------------------------- anchors


def test_requested_anchor_refs_are_well_formed(meta: dict[str, Any]) -> None:
    for cid, c in meta["candidates"].items():
        assert c["anchors"]["requested"], cid
        for ref in c["anchors"]["requested"]:
            assert ANCHOR.match(ref), (cid, ref)


def test_anchor_lists_are_consistent(meta: dict[str, Any]) -> None:
    for cid, c in meta["candidates"].items():
        a = c["anchors"]
        assert sorted(a["requested"]) == sorted(
            a["verified_in_corpus"] + a["skipped_not_in_corpus"]
        )
        assert len(set(a["requested"])) == len(a["requested"]), cid


def test_verified_anchors_appear_as_evidence(
    packages: list[CandidatePackage], meta: dict[str, Any]
) -> None:
    for p in packages:
        refs = {e.ref for e in p.retrieved_evidence}
        for ref in meta["candidates"][p.candidate_id]["anchors"]["verified_in_corpus"]:
            # A work-level reference is stored with the exact requested string.
            assert ref in refs, (p.candidate_id, ref)


def test_skipped_anchors_are_not_invented_as_evidence(
    packages: list[CandidatePackage], meta: dict[str, Any]
) -> None:
    for p in packages:
        refs = {e.ref for e in p.retrieved_evidence}
        for ref in meta["candidates"][p.candidate_id]["anchors"]["skipped_not_in_corpus"]:
            assert ref not in refs


# ---------------------------------------------------------------- tiers


def test_all_three_tiers_present(meta: dict[str, Any]) -> None:
    got = Counter(c["priority_tier"] for c in meta["candidates"].values())
    assert set(got) == set(TIERS)
    assert all(n > 0 for n in got.values())


def test_tier_one_is_the_smaller_shortlist(meta: dict[str, Any]) -> None:
    got = Counter(c["priority_tier"] for c in meta["candidates"].values())
    assert got["P1"] < got["P2"]


def test_note_tier_matches_sidecar_tier(
    packages: list[CandidatePackage], meta: dict[str, Any]
) -> None:
    for p in packages:
        tier = meta["candidates"][p.candidate_id]["priority_tier"]
        assert f"Priority {tier} " in p.notes


# ---------------------------------------------------------------- the sidecar


def test_meta_covers_exactly_the_candidates(
    packages: list[CandidatePackage], meta: dict[str, Any]
) -> None:
    assert set(meta["candidates"]) == {p.candidate_id for p in packages}


def test_meta_topic_matches_package_topic(
    packages: list[CandidatePackage], meta: dict[str, Any]
) -> None:
    for p in packages:
        assert meta["candidates"][p.candidate_id]["topic"] == p.topic


def test_meta_has_all_required_fields_non_empty(meta: dict[str, Any]) -> None:
    for cid, c in meta["candidates"].items():
        for key in REQUIRED_META:
            assert c.get(key), (cid, key)
        assert c["priority_tier"] in TIERS


def test_meta_says_it_is_unverified_engineer_opinion(meta: dict[str, Any]) -> None:
    assert meta["status"].startswith("UNAPPROVED")
    for cid, c in meta["candidates"].items():
        assert c["why_prioritized"].startswith("ENGINEER OPINION, UNVERIFIED"), cid


def test_meta_checklist_is_the_full_common_checklist(meta: dict[str, Any]) -> None:
    assert len(COMMON_CHECKLIST) >= 8
    for c in meta["candidates"].values():
        assert c["reviewer_checklist"] == list(COMMON_CHECKLIST)


def test_known_differences_are_phrased_as_questions(meta: dict[str, Any]) -> None:
    for cid, c in meta["candidates"].items():
        for d in c["known_areas_of_difference_questions"]:
            assert d.rstrip().endswith("?"), (cid, d)


def test_missing_circumstances_are_short_phrases(meta: dict[str, Any]) -> None:
    for cid, c in meta["candidates"].items():
        for m in c["missing_circumstances"]:
            assert 2 <= len(m) <= 200, (cid, m)
            assert not PERSONAL.search(m), (cid, m)


def test_suggested_works_are_unranked_names(meta: dict[str, Any]) -> None:
    for cid, c in meta["candidates"].items():
        works = c["suggested_authorities_and_works"]
        assert works == sorted(works), cid
        assert len(set(works)) == len(works), cid
        assert "no ranking" in c["suggested_works_note"]
        for w in works:
            assert not re.search(r"\b(best|most authoritative|primary|final|binding)\b", w, re.I)


def test_sidecar_text_has_no_ruling_like_imperatives(meta: dict[str, Any]) -> None:
    for cid, c in meta["candidates"].items():
        for key in (
            "why_prioritized",
            "missing_circumstances",
            "known_areas_of_difference_questions",
            "suggested_authorities_and_works",
        ):
            for s in _strings(c[key]):
                assert not RULING.search(s), (cid, s)


def test_sidecar_lives_outside_the_candidates_folder() -> None:
    assert META_PATH.parent != CAND_DIR
    assert not list(CAND_DIR.glob("*meta*"))


# ---------------------------------------------------------------- the index


def test_index_lists_every_candidate(packages: list[CandidatePackage], index_text: str) -> None:
    for p in packages:
        assert f"`{p.candidate_id}`" in index_text


def test_index_is_in_sync_with_data(
    packages: list[CandidatePackage], meta: dict[str, Any], index_text: str
) -> None:
    assert render_index(packages, meta) == index_text


def test_index_has_not_suitable_section_with_every_heading(index_text: str) -> None:
    assert "## NOT suitable for packages: needs a rabbi directly" in index_text
    assert len(NOT_SUITABLE) >= 6
    for head, _ in NOT_SUITABLE:
        assert head in index_text


def test_index_has_a_section_per_tier_and_marks_unapproved(index_text: str) -> None:
    for t in TIERS:
        assert f"## {t} candidates" in index_text
    assert "UNAPPROVED" in index_text


# ---------------------------------------------------------------- the generator


def test_generator_specs_cover_the_files(packages: list[CandidatePackage]) -> None:
    assert {s.cid for s in all_specs()} == {p.candidate_id for p in packages}


def test_old_specs_are_kept() -> None:
    old = {s[0] for s in SPECS}
    assert len(old) == 18
    assert old <= {s.cid for s in all_specs()}
    assert not old & {s.cid for s in NEW_SPECS}


def test_spec_ids_unique_and_specs_well_formed() -> None:
    specs = all_specs()
    assert len({s.cid for s in specs}) == len(specs) >= 100
    for s in specs:
        assert s.tier in TIERS
        assert s.topic in TOPICS
        assert len(set(s.anchors)) == len(s.anchors), s.cid
        assert s.circumstances and s.differences and s.why, s.cid


def test_generated_package_is_unapproved_for_any_spec() -> None:
    spec = all_specs()[0]
    pkg = make_package(spec, ())
    assert pkg.status == "UNAPPROVED-CANDIDATE"
    assert pkg.proposed_answer is None


# ---------------------------------------------------------------- build() on a synthetic corpus


def _edition(version: str) -> EditionRecord:
    return EditionRecord(
        edition_id=edition_id_for("synthetic", "Synthetic Law", version, "en"),
        work_id="Synthetic Law",
        collection=Collection.CORE,
        provider="synthetic",
        version_title=version,
        language="en",
        source_url="https://example.invalid/synthetic",
        license_raw="Public Domain",
        license_class=classify_license("Public Domain").value,
        upstream_object="synthetic",
        upstream_generation="1",
        upstream_md5="0",
        content_sha256="0" * 64,
        segment_count=0,
        imported_at=datetime(2026, 1, 1, tzinfo=UTC),
        provenance=(ProvenanceStep(step="synthetic", detail={}),),
    )


@pytest.fixture
def synthetic_db(tmp_path: Path) -> Path:
    path = tmp_path / "c.db"
    store = LibraryStore(path, policy=CORE_POLICY)
    store.add_work(WorkRecord(work_id="Synthetic Law", en_title="Synthetic Law"))
    store.add_edition(
        _edition("Synthetic Edition A"),
        [("Synthetic Law 1:1", "Synthetic Law 1", "synthetic rule about a widget")],
    )
    build_index(store)
    store.close()
    return path


def _spec(anchors: tuple[str, ...]) -> Any:
    return all_specs()[0].__class__(
        cid="synthetic-one",
        topic="shabbat",
        area="shabbat",
        tier="P2",
        question="What is the general reference for a synthetic widget?",
        query="synthetic widget",
        anchors=anchors,
        why="synthetic test",
        circumstances=("which synthetic setting",),
        differences=("Do synthetic communities differ?",),
    )


def test_build_reports_and_skips_missing_anchors(synthetic_db: Path) -> None:
    spec = _spec(("Synthetic Law 1:1", "Synthetic Law 9:9"))
    packages, report, status = build(synthetic_db, specs=[spec])
    assert [p.candidate_id for p in packages] == ["synthetic-one"]
    assert status["synthetic-one"].verified == ("Synthetic Law 1:1",)
    assert status["synthetic-one"].skipped == ("Synthetic Law 9:9",)
    assert any("Synthetic Law 9:9" in line for line in report)
    refs = {e.ref for e in packages[0].retrieved_evidence}
    assert "Synthetic Law 9:9" not in refs
    assert "Synthetic Law 1:1" in refs


def test_build_stores_only_a_hash_of_the_text(synthetic_db: Path) -> None:
    packages, _, _ = build(synthetic_db, specs=[_spec(("Synthetic Law 1:1",))])
    dumped = packages[0].model_dump_json()
    assert "synthetic rule about a widget" not in dumped
    want = hashlib.sha256(b"synthetic rule about a widget").hexdigest()
    assert want in {e.text_sha256 for e in packages[0].retrieved_evidence}


def test_build_never_writes_to_the_corpus(synthetic_db: Path) -> None:
    before = hashlib.sha256(synthetic_db.read_bytes()).hexdigest()
    build(synthetic_db, specs=[_spec(("Synthetic Law 1:1", "Synthetic Law 9:9"))])
    assert hashlib.sha256(synthetic_db.read_bytes()).hexdigest() == before
    assert (
        not Path(f"{synthetic_db}-wal").exists() or Path(f"{synthetic_db}-wal").stat().st_size == 0
    )


def test_build_is_deterministic(synthetic_db: Path) -> None:
    spec = _spec(("Synthetic Law 1:1", "Synthetic Law 9:9"))
    a = build(synthetic_db, specs=[spec])
    b = build(synthetic_db, specs=[spec])
    assert [p.model_dump() for p in a[0]] == [p.model_dump() for p in b[0]]
    assert build_meta([spec], a[2]) == build_meta([spec], b[2])


def test_candidate_omitted_when_no_evidence_at_all(synthetic_db: Path) -> None:
    spec = _spec(("Synthetic Law 9:9",))
    spec = spec.__class__(**{**spec.__dict__, "query": "zzzz-no-such-word"})
    packages, report, _ = build(synthetic_db, specs=[spec])
    assert packages == []
    assert any("NO evidence" in line for line in report)


# ---------------------------------------------------------------- loaded by the workspace


def test_workspace_loader_reads_every_candidate_file() -> None:
    loaded = ReviewWorkspace.load_candidates(CAND_DIR)
    assert len(loaded) == len(_raw_files())
    assert all(c.status == "UNAPPROVED-CANDIDATE" for c in loaded)


def test_reviewer_app_loader_accepts_the_whole_folder() -> None:
    from myrabbi.reviewer_app.models import load_packages

    pkgs, problems = load_packages(CAND_DIR, None)
    assert problems == []
    assert len(pkgs) == len(_raw_files())
