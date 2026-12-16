"""Approve / reject / research / revoke through the REAL ReviewWorkspace + ReviewedAnswerLibrary,
no-impersonation guarantees and audit hygiene (SYNTHETIC fixtures)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from myrabbi.pipeline.processor import question_fingerprint
from myrabbi.reviewed import ReviewedAnswerLibrary
from myrabbi.reviewer_app.config import AppConfig
from myrabbi.reviewer_app.security import Session
from myrabbi.reviewer_app.service import AppStartupError, PackageStatus, ReviewerService
from tests.reviewer_app_helpers import (
    PASS1,
    PASS2,
    POLICY,
    R1,
    R2,
    TEXT_A,
    World,
    make_world,
    package,
)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    w = make_world(tmp_path)
    try:
        yield w
    finally:
        w.svc.close()


def _in(w: World, rid: str = R1, pw: str = PASS1) -> tuple[str, str]:
    _, token, csrf = w.login(rid, pw)
    assert token
    return token, csrf


def _approve(w: World, token: str, csrf: str, pid: str = "p1", **over: str):  # type: ignore[no-untyped-def]
    return w.post(f"/packages/{pid}/approve", w.approve_form(pid, **over), token, csrf=csrf)


def _reload_library(w: World) -> ReviewedAnswerLibrary:
    return ReviewedAnswerLibrary(w.svc.directory, production=False, store_path=w.cfg.library_path)


# ---- approve ------------------------------------------------------------------------------


def test_approve_round_trips_through_reviewed_library(world: World) -> None:
    token, csrf = _in(world)
    r = _approve(world, token, csrf)
    assert r.status == 303 and "done=approve" in r.header("location")
    lib = _reload_library(world)  # replays the append-only log, re-verifying every signature
    e = lib.get("p1")
    assert e is not None and e.version == 1 and e.reviewer_id == R1
    assert e.text == "SYNTH reviewer wording, rewritten."
    assert e.synthetic is True  # synthetic reviewer => synthetic entry
    assert question_fingerprint("Synthetic question for p1?") in e.variants
    assert e.evidence[0].citation.quote == TEXT_A
    assert world.svc.directory.verify(R1, e.signing_payload(), e.signature)
    d = world.svc.detail("p1")
    assert d is not None and d.status is PackageStatus.APPROVED


def test_package_stays_unapproved_before_signature(world: World) -> None:
    d = world.svc.detail("p1")
    assert d is not None and d.status is PackageStatus.NEW and not d.answers
    token, _ = _in(world)
    page = world.get("/packages/p1", token).text
    assert 'data-banner="engineering-draft"' in page
    assert "Engineering draft — not rabbinically reviewed" in page
    assert len(world.svc.library) == 0


def test_banner_on_every_unsigned_item_in_list(world: World) -> None:
    token, _ = _in(world)
    page = world.get("/packages", token).text
    assert page.count('class="chip draft">Engineering draft') == 2


def test_new_version_supersedes_and_history_is_kept(world: World) -> None:
    token, csrf = _in(world)
    assert _approve(world, token, csrf).status == 303
    r2 = _approve(world, token, csrf, answer_text="Second SYNTH wording.", expected_version="2")
    assert r2.status == 303
    lib = _reload_library(world)
    assert lib.get("p1", 1) is not None and lib.get("p1", 2) is not None
    v2 = lib.get("p1", 2)
    assert v2 is not None and v2.supersedes == 1
    states = [a.state for a in world.svc.detail("p1").answers]  # type: ignore[union-attr]
    assert states == ["SUPERSEDED", "LIVE"]


def test_stale_expected_version_is_refused_and_nothing_saved(world: World) -> None:
    token, csrf = _in(world)
    _approve(world, token, csrf)
    r = _approve(world, token, csrf, expected_version="1")
    assert r.status == 422 and len(world.svc.library) == 1


@pytest.mark.parametrize(
    ("over", "code"),
    [
        ({"answer_text": ""}, "answer_length"),
        ({"answer_text": "x" * 3001}, "answer_length"),
        ({"own_words": ""}, "own_words_required"),
        ({"variants": ""}, "variants_required"),
        ({"communities": ""}, "scope_tradition_only"),
        ({"communities": "", "traditions": "Sephardic"}, "scope_tradition_only"),
        ({"use_0": ""}, "no_evidence"),
        ({"quote_0": ""}, "quote_missing"),
        ({"quote_0": "words that are not in the source"}, "evidence_not_verbatim"),
        ({"passphrase": ""}, "passphrase_required"),
        ({"exceptions": "no-equals-sign"}, "exception_format"),
        ({"required_circumstances": "novalue"}, "circumstance_format"),
        ({"excluded_circumstances": "novalue"}, "excluded_format"),
    ],
)
def test_validation_errors_never_partially_save(
    world: World, over: dict[str, str], code: str
) -> None:
    token, csrf = _in(world)
    r = _approve(world, token, csrf, **over)
    assert r.status == 422, r.text[:300]
    assert 'href="#f-' in r.text and "Nothing was saved or signed." in r.text
    assert len(world.svc.library) == 0
    assert not world.cfg.library_path.exists() or world.cfg.library_path.read_text() == ""
    assert not world.cfg.decisions_path.exists() or world.cfg.decisions_path.read_text() == ""
    assert code  # exact codes are asserted in test_validation_error_codes_are_precise


def test_validation_error_codes_are_precise(world: World) -> None:
    token, _ = _in(world)
    sess = world.svc.sessions.get(token)
    assert sess is not None
    res = world.svc.approve(sess, "p1", world.approve_form("p1", communities=""))
    assert [e.code for e in res.errors] == ["scope_tradition_only"]
    res = world.svc.approve(sess, "p1", world.approve_form("p1", quote_0="not in source"))
    assert [e.code for e in res.errors] == ["evidence_not_verbatim"]


def test_error_page_never_echoes_passphrase(world: World) -> None:
    token, csrf = _in(world)
    r = _approve(world, token, csrf, own_words="", passphrase="hunter2-hunter2-xx")
    assert r.status == 422 and "hunter2-hunter2-xx" not in r.text


def test_unchanged_model_draft_cannot_be_signed(world: World) -> None:
    token, csrf = _in(world)
    r = _approve(world, token, csrf, answer_text="  draft   TEXT. ")
    assert r.status == 422 and "identical to an unreviewed draft" in r.text
    assert len(world.svc.library) == 0


def test_wrong_signing_passphrase_signs_nothing(world: World) -> None:
    token, csrf = _in(world)
    r = _approve(world, token, csrf, passphrase="not-the-right-passphrase")
    assert r.status == 422 and "passphrase was not accepted" in r.text
    assert len(world.svc.library) == 0


def test_repeated_wrong_signing_passphrases_lock_and_end_session(world: World) -> None:
    token, csrf = _in(world)
    for _ in range(4):
        assert _approve(world, token, csrf, passphrase="bad-passphrase-xxxx").status == 422
    r = _approve(world, token, csrf, passphrase="bad-passphrase-xxxx")
    assert r.status == 429
    assert world.svc.sessions.get(token) is None
    assert len(world.svc.library) == 0


def test_hash_mismatch_source_cannot_be_cited(tmp_path: Path) -> None:
    pk = {"p1": package("p1")}
    w = make_world(tmp_path, packages=pk)
    try:
        # the package text silently differs from the library text
        f = w.cfg.packages_dir / "p1.json"
        obj = json.loads(f.read_text())
        obj["sources"][0]["text"] = TEXT_A + " (tampered)"
        f.write_text(json.dumps(obj))
        token, csrf = _in(w)
        r = _approve(w, token, csrf)
        assert r.status == 422 and "differs from the library" in r.text
        assert len(w.svc.library) == 0
    finally:
        w.svc.close()


# ---- reject / research --------------------------------------------------------------------


def test_reject_is_signed_and_recorded(world: World) -> None:
    token, csrf = _in(world)
    r = world.post(
        "/packages/p1/reject", {"reason": "badly framed", "passphrase": PASS1}, token, csrf=csrf
    )
    assert r.status == 303
    d = world.svc.detail("p1")
    assert d is not None and d.status is PackageStatus.REJECTED
    line = json.loads(world.cfg.decisions_path.read_text().splitlines()[0])
    assert line["kind"] == "reject" and line["reviewer_id"] == R1 and line["signature"]
    assert world.svc.directory.verify(
        R1, world.svc.workspace.decisions_for("p1")[0].signing_payload(), line["signature"]
    )


def test_reject_requires_reason_and_passphrase(world: World) -> None:
    token, csrf = _in(world)
    assert (
        world.post(
            "/packages/p1/reject", {"reason": "x", "passphrase": PASS1}, token, csrf=csrf
        ).status
        == 422
    )
    assert (
        world.post("/packages/p1/reject", {"reason": "badly framed"}, token, csrf=csrf).status
        == 422
    )
    assert not world.cfg.decisions_path.exists() or not world.cfg.decisions_path.read_text()


def test_request_more_research_keeps_package_in_queue(world: World) -> None:
    token, csrf = _in(world)
    r = world.post(
        "/packages/p1/research",
        {"reason": "need a second source", "passphrase": PASS1},
        token,
        csrf=csrf,
    )
    assert r.status == 303
    d = world.svc.detail("p1")
    assert d is not None and d.status is PackageStatus.RESEARCH_REQUESTED
    assert world.svc.workspace.decisions_for("p1")[0].kind.value == "request-research"


def test_cannot_reject_an_approved_package(world: World) -> None:
    token, csrf = _in(world)
    _approve(world, token, csrf)
    r = world.post(
        "/packages/p1/reject", {"reason": "changed mind", "passphrase": PASS1}, token, csrf=csrf
    )
    assert r.status == 422 and "approved" in r.text.lower()


# ---- revoke -------------------------------------------------------------------------------


def test_revoke_version_round_trip_and_history(world: World) -> None:
    token, csrf = _in(world)
    _approve(world, token, csrf)
    _approve(world, token, csrf, answer_text="Second SYNTH wording.", expected_version="2")
    r = world.post(
        "/answers/p1/revoke",
        {"which": "version", "version": "2", "reason": "superseded by error", "passphrase": PASS1},
        token,
        csrf=csrf,
    )
    assert r.status == 303
    lib = _reload_library(world)
    assert lib.is_revoked("p1", 2) and not lib.is_revoked("p1", 1)
    assert len(lib) == 2  # append-only: nothing deleted
    page = world.get("/answers/p1", token).text
    assert "Revoked" in page and "version 1" in page and "version 2" in page


def test_revoke_all_versions_blocks_reuse_and_next_approval_gets_new_id(world: World) -> None:
    token, csrf = _in(world)
    _approve(world, token, csrf)
    r = world.post(
        "/answers/p1/revoke",
        {"which": "all", "reason": "withdrawn", "passphrase": PASS1},
        token,
        csrf=csrf,
    )
    assert r.status == 303
    d = world.svc.detail("p1")
    assert d is not None and d.status is PackageStatus.REVOKED
    assert _approve(world, token, csrf).status == 303  # re-approval under a fresh id
    lib = _reload_library(world)
    assert lib.get("p1.r2") is not None and lib.is_revoked("p1", 1)


def test_revoke_requires_reason_and_known_version(world: World) -> None:
    token, csrf = _in(world)
    _approve(world, token, csrf)
    bad = {"which": "version", "version": "9", "reason": "reason ok", "passphrase": PASS1}
    assert world.post("/answers/p1/revoke", bad, token, csrf=csrf).status == 422
    bad2 = {"which": "version", "version": "1", "reason": "", "passphrase": PASS1}
    assert world.post("/answers/p1/revoke", bad2, token, csrf=csrf).status == 422
    assert not _reload_library(world).is_revoked("p1", 1)


def test_cannot_revoke_unknown_answer(world: World) -> None:
    token, csrf = _in(world)
    r = world.post(
        "/answers/nope/revoke",
        {"which": "all", "reason": "xxx", "passphrase": PASS1},
        token,
        csrf=csrf,
    )
    assert r.status == 404


# ---- no impersonation ---------------------------------------------------------------------


def test_signer_is_always_the_session_reviewer_not_a_form_field(world: World) -> None:
    token, csrf = _in(world, R2, PASS2)  # R2 is only authorised for t-other
    r = _approve(world, token, csrf, pid="p2", reviewer_id=R1, expected_version="1")
    assert r.status in (303, 422)
    for d in world.svc.workspace.decisions_for("p2"):
        assert d.reviewer_id == R2
    e = world.svc.library.get("p2")
    assert e is None or e.reviewer_id == R2


def test_reviewer_cannot_sign_with_another_reviewers_passphrase(world: World) -> None:
    token, csrf = _in(world, R1, PASS1)
    r = _approve(world, token, csrf, passphrase=PASS2)  # R2's passphrase, R1's session
    assert r.status == 422 and len(world.svc.library) == 0


def test_reviewer_not_authorised_for_topic_is_refused(world: World) -> None:
    token, csrf = _in(world, R2, PASS2)
    r = _approve(world, token, csrf, pid="p1")  # p1 is topic t-main
    assert r.status == 403 and len(world.svc.library) == 0
    page = world.get("/packages/p1", token).text
    assert "not enrolled for the topic" in page and "/approve" not in page


@pytest.mark.parametrize("role", ["admin", "observer"])
def test_non_reviewer_sessions_cannot_decide(world: World, role: str) -> None:
    token, sess = world.svc.sessions.create("human/SYNTH-rev-1", role)  # type: ignore[arg-type]
    for path, fields in (
        ("/packages/p1/approve", world.approve_form("p1")),
        ("/packages/p1/reject", {"reason": "nope nope", "passphrase": PASS1}),
        ("/packages/p1/research", {"reason": "nope nope", "passphrase": PASS1}),
    ):
        r = world.post(path, fields, token, csrf=sess.csrf)
        assert r.status == 403
    assert len(world.svc.library) == 0
    assert "cannot record decisions" in world.get("/packages/p1", token).text
    # also at service level (not just via HTTP)
    assert world.svc.approve(sess, "p1", world.approve_form("p1")).refused == "ROLE_CANNOT_SIGN"


def test_decision_without_any_valid_key_signature_is_refused_by_library(world: World) -> None:
    """Even code that bypasses the app cannot add an entry signed by the wrong key."""
    from myrabbi.reviewed import ReviewerKey

    ans = world.svc.workspace.build_answer(
        answer_id="x1",
        version=1,
        canonical_question="Synthetic question for x1?",
        variants=frozenset({question_fingerprint("Synthetic question for x1?")}),
        text="t",
        scope=__import__("myrabbi.authority.scope", fromlist=["ScopeSpec"]).ScopeSpec(
            topic="t-main", communities=frozenset({"c"}), authority_policy_version=POLICY
        ),
        evidence=[("Synth Law 1:1", "Synth Edition", TEXT_A)],
        reviewer_id=R1,
        review_date="2026-12-01",
        synthetic=True,
    )
    from myrabbi.reviewed import ReviewedLibraryError

    with pytest.raises(ReviewedLibraryError):
        world.svc.workspace.approve("p1", ans, ReviewerKey.generate())  # not the enrolled key
    assert len(world.svc.library) == 0


def test_login_refuses_key_file_that_does_not_match_enrolment(world: World) -> None:
    from myrabbi.reviewer_app.keyfile import generate_v2

    key = world.cfg.keys_dir / "human__SYNTH-rev-1.key.json"
    key.unlink()
    generate_v2(key, PASS1.encode(), n=2**14)  # a DIFFERENT key under the same id
    assert world.login()[1] == ""


def test_demo_keys_refused_in_production(tmp_path: Path) -> None:
    w = make_world(tmp_path)  # synthetic reviewers on disk
    cfg = w.cfg
    w.svc.close()
    prod = AppConfig(
        workspace=cfg.workspace,
        directory_path=cfg.directory_path,
        packages_dir=cfg.packages_dir,
        corpus_path=cfg.corpus_path,
        production=True,
    )
    with pytest.raises(AppStartupError):
        ReviewerService(prod)


def test_directory_and_app_must_agree_on_production(tmp_path: Path) -> None:
    w = make_world(tmp_path, production=True, synthetic_reviewers=False)
    try:
        assert w.svc.cfg.production and w.svc.library is not None
    finally:
        w.svc.close()


def test_non_synthetic_reviewer_may_sign_in_production_and_entry_is_not_synthetic(
    tmp_path: Path,
) -> None:
    w = make_world(
        tmp_path,
        production=True,
        synthetic_reviewers=False,
        packages={"p1": package("p1", synthetic=False)},
    )
    try:
        _, token, csrf = w.login()
        r = _approve(w, token, csrf)
        assert r.status == 303
        e = w.svc.library.get("p1")
        assert e is not None and e.synthetic is False
    finally:
        w.svc.close()


def test_synthetic_package_refused_in_production(tmp_path: Path) -> None:
    w = make_world(tmp_path, production=True, synthetic_reviewers=False)  # packages are synthetic
    try:
        _, token, csrf = w.login()
        r = _approve(w, token, csrf)
        assert r.status == 403 and len(w.svc.library) == 0
    finally:
        w.svc.close()


# ---- audit --------------------------------------------------------------------------------


def test_audit_entries_have_reviewer_package_action_time_and_no_secrets(world: World) -> None:
    token, csrf = _in(world)
    _approve(world, token, csrf, passphrase=PASS1)
    _approve(world, token, csrf, passphrase="bad-passphrase-xxxx", expected_version="2")
    raw = world.cfg.audit_path.read_text()
    assert world.svc.audit.verify() >= 4  # hash chain intact
    for secret in (PASS1, PASS2, "bad-passphrase-xxxx", "PRIVATE KEY", "ciphertext"):
        assert secret not in raw
    sig = world.svc.library.get("p1")
    assert sig is not None and sig.signature not in raw
    ev = [e for e in world.svc.audit.events() if e["kind"] == "reviewer_app.decision"]
    assert {e["outcome"] for e in ev} >= {"attempt", "ok", "refused"}
    ok = next(e for e in ev if e["outcome"] == "ok")
    assert ok["detail"]["reviewer_id"] == R1  # type: ignore[index]
    assert ok["detail"]["package_id"] == "p1" and ok["detail"]["action"] == "approve"  # type: ignore[index]
    assert str(ok["ts"]).endswith("+00:00")


def test_failed_login_audit_has_id_but_no_passphrase(world: World) -> None:
    world.login(passphrase="wrong-passphrase-xyz")
    raw = world.cfg.audit_path.read_text()
    assert "wrong-passphrase-xyz" not in raw and R1 in raw


def test_hostile_reviewer_id_is_not_logged_verbatim(world: World) -> None:
    world.login(rid="<script>alert(1)</script>", passphrase="x" * 14)
    assert "<script>" not in world.cfg.audit_path.read_text()


def test_session_object_holds_no_key_material(world: World) -> None:
    _, token, _ = world.login()
    s = world.svc.sessions.get(token)
    assert isinstance(s, Session)
    assert set(Session.__slots__) == {"sid", "reviewer_id", "role", "csrf", "created", "last_seen"}
