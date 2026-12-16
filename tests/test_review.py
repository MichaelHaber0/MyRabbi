"""Reviewer workspace + CLI. Synthetic reviewers and a synthetic corpus only: nothing here is a
religious approval, and synthetic reviewers are refused in production mode."""

from __future__ import annotations

import base64
import io
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from myrabbi.authority.scope import ScopeSpec
from myrabbi.library.collections import CORE_POLICY
from myrabbi.library.models import (
    Collection,
    EditionRecord,
    ProvenanceStep,
    WorkRecord,
    edition_id_for,
)
from myrabbi.library.store import LibraryStore
from myrabbi.pipeline.processor import question_fingerprint
from myrabbi.retrieval.engine import Retriever
from myrabbi.retrieval.index import build_index
from myrabbi.review import TOPICS, CandidatePackage, ReviewWorkspace, ReviewWorkspaceError
from myrabbi.review.cli import main as cli_main
from myrabbi.review.models import DecisionKind, ReviewDecision
from myrabbi.review.workspace import load_directory
from myrabbi.reviewed import ReviewedAnswerLibrary, ReviewerDirectory, ReviewerKey
from myrabbi.sources.license import classify_license

VT_A = "Synthetic Edition A"
VT_B = "Synthetic Edition B"
REF = "Synthetic Law 1:1"
TEXT = "synthetic rule: the widget is permitted on weekdays"
QUESTION = "is it permitted to use a synthetic widget today"
RID = "human/SYNTHETIC-rabbi-1"
RID2 = "human/SYNTHETIC-rabbi-2"
PASS = "a-long-passphrase"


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


def make_corpus(path: Path | str) -> LibraryStore:
    store = LibraryStore(path, policy=CORE_POLICY)
    store.add_work(WorkRecord(work_id="Synthetic Law", en_title="Synthetic Law"))
    store.add_edition(_edition(VT_A), [(REF, "Synthetic Law 1", TEXT)])
    store.add_edition(_edition(VT_B), [(REF, "Synthetic Law 1", TEXT + " (variant wording)")])
    build_index(store)
    return store


def candidate(cid: str = "cand-1", topic: str = "shabbat") -> CandidatePackage:
    return CandidatePackage(candidate_id=cid, topic=topic, canonical_question=QUESTION)


def scope(topic: str = "shabbat") -> ScopeSpec:
    return ScopeSpec(
        topic=topic,
        communities=frozenset({"synthetic-community-a"}),
        authority_policy_version="authority-policy-demo-1",
    )


@pytest.fixture
def world(tmp_path: Path) -> Iterator[tuple[ReviewWorkspace, ReviewerKey, ReviewerKey]]:
    store = make_corpus(tmp_path / "c.db")
    directory = ReviewerDirectory(production=False)
    k1, k2 = ReviewerKey.generate(), ReviewerKey.generate()
    directory.enroll(RID, k1.public_bytes(), topics=frozenset({"shabbat"}), synthetic=True)
    directory.enroll(RID2, k2.public_bytes(), topics=frozenset({"*"}), synthetic=True)
    lib = ReviewedAnswerLibrary(directory, production=False, store_path=tmp_path / "lib.jsonl")
    ws = ReviewWorkspace(
        directory=directory,
        library=lib,
        retriever=Retriever(store),
        decisions_path=tmp_path / "decisions.jsonl",
        corpus_version="synthetic-corpus-1",
    )
    try:
        yield ws, k1, k2
    finally:
        store.close()


def _answer(ws: ReviewWorkspace, **kw: object) -> object:
    base: dict[str, object] = {
        "answer_id": "ans-1",
        "version": 1,
        "canonical_question": QUESTION,
        "variants": frozenset({question_fingerprint(QUESTION)}),
        "text": "SYNTHETIC answer text written by the reviewer.",
        "scope": scope(),
        "evidence": [(REF, VT_A, TEXT)],
        "reviewer_id": RID,
        "review_date": "2026-12-01",
        "synthetic": True,
    }
    base.update(kw)
    return ws.build_answer(**base)  # type: ignore[arg-type]


# ---- candidate packages never carry an answer ------------------------------------------------


def test_candidate_cannot_carry_a_proposed_answer() -> None:
    assert candidate().proposed_answer is None
    assert candidate().status == "UNAPPROVED-CANDIDATE"
    with pytest.raises(ValueError, match="proposed_answer"):
        CandidatePackage(
            candidate_id="x",
            topic="shabbat",
            canonical_question=QUESTION,
            proposed_answer="forbidden",
        )


def test_candidate_topic_must_be_known() -> None:
    with pytest.raises(ValueError, match="topic must be"):
        CandidatePackage(candidate_id="x", topic="astrology", canonical_question=QUESTION)
    assert "kashrut" in TOPICS


# ---- reading sources -------------------------------------------------------------------------


def test_read_and_compare_editions(world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey]) -> None:
    ws, _, _ = world
    hits = ws.read_source(REF)
    assert {h.version_title for h in hits} == {VT_A, VT_B}
    cmp = ws.compare_editions(REF)
    assert not cmp.identical_text  # the two editions differ and the reviewer is told so


# ---- approve / reject / queue ----------------------------------------------------------------


def test_approve_signs_and_enters_library(
    world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey],
) -> None:
    ws, k1, _ = world
    c = candidate()
    assert [x.candidate_id for x in ws.queue([c])] == ["cand-1"]
    ws.approve("cand-1", _answer(ws), k1)  # type: ignore[arg-type]
    assert ws.queue([c]) == []
    assert ws.decisions_for("cand-1")[0].kind is DecisionKind.APPROVE


def test_request_research_keeps_candidate_queued(
    world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey],
) -> None:
    ws, k1, _ = world
    ws.request_research("cand-1", RID, k1, "need Rishonim", "2026-12-01")
    assert len(ws.queue([candidate()])) == 1


def test_reject_closes_candidate(world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey]) -> None:
    ws, k1, _ = world
    ws.reject("cand-1", RID, k1, "too disputed for a single answer", "2026-12-01")
    assert ws.queue([candidate()]) == []


def test_quote_must_be_verbatim(world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey]) -> None:
    ws, _, _ = world
    with pytest.raises(ReviewWorkspaceError, match="verbatim"):
        _answer(ws, evidence=[(REF, VT_A, "a paraphrase that is not in the text")])


def test_evidence_required(world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey]) -> None:
    ws, _, _ = world
    with pytest.raises(ReviewWorkspaceError, match="evidence"):
        _answer(ws, evidence=[])


def test_wrong_key_is_refused_and_nothing_is_recorded(
    world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey],
) -> None:
    ws, _, k2 = world  # k2 belongs to RID2, but the answer claims RID
    with pytest.raises(Exception, match=r"signature|authoris"):
        ws.approve("cand-1", _answer(ws), k2)  # type: ignore[arg-type]
    assert ws.decisions_for("cand-1") == []


def test_reviewer_outside_topic_is_refused(
    world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey],
) -> None:
    ws, k1, _ = world  # RID is authorised for shabbat only
    ans = _answer(ws, scope=scope("kashrut"))
    with pytest.raises(Exception, match="authoris"):
        ws.approve("cand-1", ans, k1)  # type: ignore[arg-type]


def test_model_identity_cannot_approve(
    world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey],
) -> None:
    ws, _, _ = world
    rogue = ReviewerKey.generate()  # a model-held key that was never enrolled
    ans = _answer(ws, reviewer_id="model/free-llm-1")
    with pytest.raises(Exception, match=r"signature|enrolled|authoris|revoked"):
        ws.approve("cand-1", ans, rogue)  # type: ignore[arg-type]


def test_production_refuses_synthetic_reviewer(tmp_path: Path) -> None:
    d = ReviewerDirectory(production=True)
    with pytest.raises(Exception, match="synthetic"):
        d.enroll(
            RID, ReviewerKey.generate().public_bytes(), topics=frozenset({"*"}), synthetic=True
        )


# ---- revoke, dissent, disagreement -----------------------------------------------------------


def test_revoke_requires_authorised_signature(
    world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey],
) -> None:
    ws, k1, k2 = world
    ws.approve("cand-1", _answer(ws), k1)  # type: ignore[arg-type]
    with pytest.raises(Exception, match=r"signature|authoris|revoke"):
        ws.revoke("ans-1", None, RID, k2, "impersonation attempt", "2026-12-02")
    rev = ws.revoke("ans-1", None, RID, k1, "withdrawn pending review", "2026-12-02")
    assert rev.answer_id == "ans-1"


def test_dissent_then_resolution(world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey]) -> None:
    ws, k1, k2 = world
    ws.approve("cand-1", _answer(ws), k1)  # type: ignore[arg-type]
    d = ws.dissent("dis-1", "ans-1", 1, RID2, k2, "I read the source differently", "2026-12-02")
    assert d.dissent_id == "dis-1"
    with pytest.raises(Exception, match="own dissent"):
        ws.resolve_dissent("dis-1", RID2, k2, "self-resolution attempt", "2026-12-03")
    r = ws.resolve_dissent("dis-1", RID, k1, "answer narrowed in v2", "2026-12-03")
    assert r.dissent_id == "dis-1"


def test_conflicting_decisions_are_flagged_not_resolved(
    world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey],
) -> None:
    ws, k1, k2 = world
    ws.reject("cand-1", RID2, k2, "disputed", "2026-12-01")
    ws.approve("cand-1", _answer(ws), k1)  # type: ignore[arg-type]
    assert {d.kind for d in ws.disagreements("cand-1")} == {
        DecisionKind.APPROVE,
        DecisionKind.REJECT,
    }


# ---- decision-log integrity --------------------------------------------------------------------


def _reopen(tmp_path: Path, directory: ReviewerDirectory) -> ReviewWorkspace:
    store = make_corpus(tmp_path / "c2.db")
    try:
        lib = ReviewedAnswerLibrary(directory, production=False)
        ws = ReviewWorkspace(
            directory=directory,
            library=lib,
            retriever=Retriever(store),
            decisions_path=tmp_path / "decisions.jsonl",
            corpus_version="synthetic-corpus-1",
        )
    except BaseException:
        store.close()
        raise
    ws._test_store = store  # type: ignore[attr-defined]
    return ws


def test_tampered_decision_log_is_rejected(
    tmp_path: Path, world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey]
) -> None:
    ws, k1, _ = world
    ws.reject("cand-1", RID, k1, "original reason", "2026-12-01")
    log = tmp_path / "decisions.jsonl"
    log.write_text(log.read_text().replace("original reason", "edited reason"))
    d = ReviewerDirectory(production=False)
    d.enroll(RID, k1.public_bytes(), topics=frozenset({"shabbat"}), synthetic=True)
    with pytest.raises(ReviewWorkspaceError):
        _reopen(tmp_path, d)


def test_revoked_key_history_is_still_readable_but_cannot_sign_new(
    tmp_path: Path, world: tuple[ReviewWorkspace, ReviewerKey, ReviewerKey]
) -> None:
    ws, k1, _ = world
    ws.reject("cand-1", RID, k1, "reason", "2026-12-01")
    d = ReviewerDirectory(production=False)
    d.enroll(RID, k1.public_bytes(), topics=frozenset({"shabbat"}), synthetic=True)
    d.revoke_key(RID, reason="key lost")
    ws2 = _reopen(tmp_path, d)
    try:
        assert len(ws2.decisions_for("cand-1")) == 1  # history preserved
        with pytest.raises(ReviewWorkspaceError):
            ws2.reject("cand-2", RID, k1, "after revocation", "2026-12-05")
    finally:
        ws2._test_store.close()  # type: ignore[attr-defined]


def test_decision_signature_binds_fields() -> None:
    k = ReviewerKey.generate()
    d = ReviewDecision(
        decision_id="dec-1",
        candidate_id="c",
        kind=DecisionKind.REJECT,
        reviewer_id=RID,
        at="2026-12-01",
        reason="a",
    )
    sig = k.sign(d.signing_payload())
    assert d.model_copy(update={"reason": "b"}).signing_payload() != d.signing_payload()
    assert sig


# ---- directory loader / CLI ------------------------------------------------------------------


def _enrol_file(path: Path, key: ReviewerKey, *, synthetic: bool, topics: list[str]) -> None:
    path.write_text(
        json.dumps(
            {
                "reviewers": [
                    {
                        "id": RID,
                        "public_key_b64": base64.b64encode(key.public_bytes()).decode(),
                        "topics": topics,
                        "synthetic": synthetic,
                        "can_revoke": True,
                    }
                ]
            }
        )
    )


def test_load_directory_refuses_synthetic_in_production(tmp_path: Path) -> None:
    f = tmp_path / "reviewers.json"
    _enrol_file(f, ReviewerKey.generate(), synthetic=True, topics=["*"])
    with pytest.raises(Exception, match="synthetic"):
        load_directory(f, production=True)
    assert load_directory(f, production=False).is_enrolled(RID)


def _run(argv: list[str], answers: list[str] | None = None) -> tuple[int, str]:
    buf = io.StringIO()
    it = iter(answers or [])
    code = cli_main(argv, out=buf, ask=lambda _prompt: next(it))
    return code, buf.getvalue()


def test_cli_keygen_prints_public_entry_only(tmp_path: Path) -> None:
    key = tmp_path / "k.pem"
    code, out = _run(
        ["keygen", "--id", "human/rabbi-x", "--out", str(key), "--topics", "shabbat"],
        [PASS, PASS],
    )
    assert code == 0
    assert key.exists()
    assert "PRIVATE KEY" not in out
    entry = json.loads(out[out.index("{") :])
    assert entry["id"] == "human/rabbi-x"
    assert entry["synthetic"] is False
    assert entry["topics"] == ["shabbat"]
    assert oct(key.stat().st_mode & 0o777) == "0o600"


def test_cli_keygen_mismatched_passphrase(tmp_path: Path) -> None:
    code, out = _run(["keygen", "--id", "h", "--out", str(tmp_path / "k.pem")], [PASS, "other"])
    assert code == 2
    assert "differ" in out
    assert not (tmp_path / "k.pem").exists()


def test_cli_full_flow(tmp_path: Path) -> None:
    corpus = tmp_path / "c.db"
    make_corpus(corpus).close()
    home = tmp_path / "home"
    home.mkdir()
    cands = tmp_path / "cands"
    cands.mkdir()
    (cands / "cand-1.json").write_text(candidate().model_dump_json())
    key = ReviewerKey.generate()
    keyfile = tmp_path / "k.pem"
    key.save(keyfile, PASS.encode())
    _enrol_file(home / "reviewers.json", key, synthetic=True, topics=["shabbat"])
    base = [
        "--home",
        str(home),
        "--corpus",
        str(corpus),
        "--candidates",
        str(cands),
        "--allow-synthetic",
    ]

    code, out = _run([*base, "queue"])
    assert code == 0 and "cand-1" in out

    code, out = _run([*base, "show", "cand-1"])
    assert code == 0 and "UNAPPROVED" in out and "No answer is proposed" in out

    code, out = _run([*base, "source", REF])
    assert code == 0 and TEXT in out and "identical" in out

    code, tpl = _run([*base, "template", "cand-1"])
    assert code == 0
    spec = json.loads(tpl)
    spec.update(
        answer_id="ans-cli-1",
        answer_text="SYNTHETIC reviewer-written answer.",
        reviewer_id=RID,
        synthetic=True,
        review_date="2026-12-01",
        evidence=[{"ref": REF, "version_title": VT_A, "quote": TEXT}],
    )
    spec["scope"]["communities"] = ["synthetic-community-a"]
    spec["scope"]["authority_policy_version"] = "authority-policy-demo-1"
    ans = tmp_path / "answer.json"
    ans.write_text(json.dumps(spec))

    # wrong passphrase: refused, nothing recorded
    code, out = _run(
        [*base, "approve", "cand-1", "--answer", str(ans), "--key", str(keyfile)], ["x"]
    )
    assert code == 1 and "REFUSED" in out
    assert not (home / "decisions.jsonl").exists()

    code, out = _run(
        [*base, "approve", "cand-1", "--answer", str(ans), "--key", str(keyfile)], [PASS]
    )
    assert code == 0 and "Signed and recorded" in out
    code, out = _run([*base, "queue"])
    assert "cand-1" not in out

    code, out = _run(
        [*base, "revoke", "ans-cli-1", "--reason", "test", "--key", str(keyfile), "--id", RID],
        [PASS],
    )
    assert code == 0 and "Revoked" in out


def test_cli_production_mode_refuses_synthetic_directory(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    _enrol_file(home / "reviewers.json", ReviewerKey.generate(), synthetic=True, topics=["*"])
    code, out = _run(["--home", str(home), "queue"])
    assert code == 1 and "REFUSED" in out


def test_cli_quote_not_in_source_is_refused(tmp_path: Path) -> None:
    corpus = tmp_path / "c.db"
    make_corpus(corpus).close()
    home = tmp_path / "home"
    home.mkdir()
    cands = tmp_path / "cands"
    cands.mkdir()
    (cands / "cand-1.json").write_text(candidate().model_dump_json())
    key = ReviewerKey.generate()
    keyfile = tmp_path / "k.pem"
    key.save(keyfile, PASS.encode())
    _enrol_file(home / "reviewers.json", key, synthetic=True, topics=["shabbat"])
    base = [
        "--home",
        str(home),
        "--corpus",
        str(corpus),
        "--candidates",
        str(cands),
        "--allow-synthetic",
    ]
    _, tpl = _run([*base, "template", "cand-1"])
    spec = json.loads(tpl)
    spec.update(
        answer_id="a",
        reviewer_id=RID,
        synthetic=True,
        evidence=[{"ref": REF, "version_title": VT_A, "quote": "invented quote"}],
    )
    spec["scope"]["authority_policy_version"] = "authority-policy-demo-1"
    ans = tmp_path / "a.json"
    ans.write_text(json.dumps(spec))
    code, out = _run(
        [*base, "approve", "cand-1", "--answer", str(ans), "--key", str(keyfile)], [PASS]
    )
    assert code == 1 and "REFUSED" in out


# ---- the committed candidate packages -------------------------------------------------------


def test_committed_candidates_are_unapproved_and_cover_every_topic() -> None:
    folder = Path(__file__).resolve().parents[1] / "data" / "review" / "candidates"
    pkgs = ReviewWorkspace.load_candidates(folder)
    assert {p.topic for p in pkgs} == set(TOPICS)
    assert len({p.candidate_id for p in pkgs}) == len(pkgs)
    for p in pkgs:
        assert p.proposed_answer is None
        assert p.status == "UNAPPROVED-CANDIDATE"
        assert p.retrieved_evidence, p.candidate_id
        for e in p.retrieved_evidence:
            assert len(e.text_sha256) == 64  # identifiers and hashes only, no source text


def test_committed_candidates_hold_no_source_text_or_answer_fields() -> None:
    folder = Path(__file__).resolve().parents[1] / "data" / "review" / "candidates"
    for f in folder.glob("*.json"):
        keys = set(json.loads(f.read_text(encoding="utf-8")))
        assert keys.isdisjoint({"answer", "answer_text", "ruling", "text"}), f.name


def test_revoked_section_of_the_enrolment_file_disables_the_key(tmp_path: Path) -> None:
    f = tmp_path / "reviewers.json"
    key = ReviewerKey.generate()
    _enrol_file(f, key, synthetic=True, topics=["*"])
    data = json.loads(f.read_text())
    data["revoked"] = [{"id": RID, "reason": "laptop lost", "at": 1.0}]
    f.write_text(json.dumps(data))
    d = load_directory(f, production=False)
    assert d.is_enrolled(RID) and d.is_revoked(RID)
    assert not d.authorized_for(RID, "shabbat")
    assert not d.verify(RID, b"x", key.sign(b"x"))
    assert d.verify(RID, b"x", key.sign(b"x"), allow_revoked=True)  # history stays auditable
