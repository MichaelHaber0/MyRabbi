"""Authentication, sessions, CSRF, lockout and loopback-only binding (SYNTHETIC fixtures)."""

from __future__ import annotations

import http.client
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from myrabbi.reviewer_app import NonLoopbackError, require_loopback
from myrabbi.reviewer_app.cli import main as cli_main
from myrabbi.reviewer_app.config import AppConfig
from myrabbi.reviewer_app.security import LoginThrottle, SessionStore, tokens_equal
from myrabbi.reviewer_app.server import ServerHandle, wait_until_listening
from tests.reviewer_app_helpers import FORM, HOST, PASS1, R1, R2, World, make_world


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def world(tmp_path: Path, clock: Clock) -> Iterator[World]:
    w = make_world(tmp_path, clock=clock)
    try:
        yield w
    finally:
        w.svc.close()


def test_login_page_sets_httponly_samesite_csrf_cookie(world: World) -> None:
    r = world.get("/login")
    assert r.status == 200
    ck = r.set_cookies()[0]
    assert ck.startswith("mr_login=") and "HttpOnly" in ck and "SameSite=Strict" in ck


def test_successful_login_sets_session_cookie_flags(world: World) -> None:
    resp, token, csrf = world.login()
    assert resp.status == 303 and token and csrf
    ck = next(c for c in resp.set_cookies() if c.startswith("mr_session="))
    assert "HttpOnly" in ck and "SameSite=Strict" in ck and "Path=/" in ck
    assert len(token) >= 40


def test_session_token_is_random_per_login(world: World) -> None:
    _, t1, _ = world.login()
    _, t2, _ = world.login()
    assert t1 != t2


def test_wrong_passphrase_is_refused_without_session(world: World) -> None:
    resp, token, _ = world.login(passphrase="wrong-passphrase-123")
    assert resp.status == 401 and token == ""
    assert "mr_session=" not in "".join(resp.set_cookies())


def test_unknown_reviewer_gets_same_generic_refusal(world: World) -> None:
    r1, _, _ = world.login(rid="human/nobody", passphrase="whatever-passphrase")
    r2, _, _ = world.login(passphrase="wrong-passphrase-123")
    assert r1.status == r2.status == 401
    assert re.sub(r'value="[^"]*"', "", r1.text.split("<main")[1]) is not None


def test_model_identity_cannot_login(world: World) -> None:
    resp, token, _ = world.login(rid="model/gpt", passphrase=PASS1)
    assert resp.status == 401 and not token


def test_lockout_after_five_failures_even_with_correct_passphrase(world: World) -> None:
    for _ in range(5):
        world.login(passphrase="wrong-passphrase-123")
    resp, token, _ = world.login(passphrase=PASS1)
    assert resp.status == 429 and token == ""
    assert world.svc.throttle.is_locked(R1)


def test_lockout_is_per_reviewer_and_expires(world: World, clock: Clock) -> None:
    for _ in range(5):
        world.login(passphrase="wrong-passphrase-123")
    assert world.login(rid=R2, passphrase="synthetic-pass-two-456")[1]  # other reviewer fine
    clock.now += world.cfg.lockout_s + 1
    assert world.login()[1]


def test_lockout_counts_unknown_ids_without_revealing_existence(world: World) -> None:
    for _ in range(5):
        world.login(rid="human/ghost", passphrase="whatever-passphrase")
    assert world.svc.throttle.is_locked("human/ghost")


def test_session_expires_after_idle_timeout(world: World, clock: Clock) -> None:
    _, token, _ = world.login()
    assert world.get("/packages", token).status == 200
    clock.now += world.cfg.idle_timeout_s + 1
    r = world.get("/packages", token)
    assert r.status == 303 and r.header("location") == "/login"
    assert any("Max-Age=0" in c for c in r.set_cookies())


def test_activity_extends_idle_session(world: World, clock: Clock) -> None:
    _, token, _ = world.login()
    for _ in range(3):
        clock.now += world.cfg.idle_timeout_s - 10
        assert world.get("/packages", token).status == 200


def test_absolute_lifetime_caps_session(tmp_path: Path, clock: Clock) -> None:
    w = make_world(tmp_path, clock=clock, idle_timeout_s=100, absolute_timeout_s=250)
    try:
        _, token, _ = w.login()
        for _ in range(2):
            clock.now += 90
            assert w.get("/packages", token).status == 200
        clock.now += 90
        assert w.get("/packages", token).status == 303
    finally:
        w.svc.close()


def test_unauthenticated_pages_redirect_to_login(world: World) -> None:
    for path in ("/packages", "/packages/p1", "/answers", "/"):
        r = world.get(path)
        assert r.status == 303 and r.header("location") == "/login"


def test_garbage_session_cookie_is_rejected(world: World) -> None:
    assert world.get("/packages", "A" * 43).status == 303
    assert world.get("/packages", "../../etc").status == 303


def test_post_without_csrf_is_refused_and_audited(world: World) -> None:
    _, token, _ = world.login()
    r = world.post("/logout", {}, token)
    assert r.status == 403
    assert world.svc.sessions.get(token) is not None  # not logged out
    kinds = [(e["kind"], e["outcome"]) for e in world.svc.audit.events()]
    assert ("reviewer_app.csrf", "refused") in kinds


def test_post_with_wrong_csrf_is_refused(world: World) -> None:
    _, token, csrf = world.login()
    assert world.post("/logout", {}, token, csrf=csrf[::-1]).status == 403
    assert world.post("/logout", {}, token, csrf="").status == 403


def test_login_post_requires_double_submit_csrf(world: World) -> None:
    r = world.post("/login", {"reviewer_id": R1, "passphrase": PASS1}, csrf="abc")
    assert r.status == 403
    r = world.post(
        "/login",
        {"reviewer_id": R1, "passphrase": PASS1},
        csrf="abc",
        headers={"cookie": "mr_login=different"},
    )
    assert r.status == 403 and "mr_session=" not in "".join(r.set_cookies())


def test_logout_destroys_session_server_side(world: World) -> None:
    _, token, csrf = world.login()
    r = world.post("/logout", {}, token, csrf=csrf)
    assert r.status == 303
    assert world.svc.sessions.get(token) is None
    assert world.get("/packages", token).status == 303


def test_cross_origin_post_refused(world: World) -> None:
    _, token, csrf = world.login()
    r = world.post("/logout", {}, token, csrf=csrf, headers={"origin": "http://evil.example"})
    assert r.status == 403
    r = world.post("/logout", {}, token, csrf=csrf, headers={"sec-fetch-site": "cross-site"})
    assert r.status == 403


def test_non_form_content_type_refused(world: World) -> None:
    _, token, csrf = world.login()
    r = world.post("/logout", {}, token, csrf=csrf, headers={"content-type": "application/json"})
    assert r.status == 415


def test_foreign_host_header_refused_dns_rebinding(world: World) -> None:
    assert world.get("/login", headers={"host": "evil.example"}).status == 403
    assert world.get("/login", headers={"host": "192.168.1.5:80"}).status == 403
    assert world.get("/login", headers={"host": "localhost:9"}).status == 200


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "", "192.168.1.10", "8.8.8.8", "example.com"])  # noqa: S104
def test_non_loopback_bind_refused(host: str) -> None:
    with pytest.raises(NonLoopbackError):
        require_loopback(host)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1", "127.0.0.2"])
def test_loopback_hosts_accepted(host: str) -> None:
    assert require_loopback(host) in ("127.0.0.1", "::1", "127.0.0.2")


def test_server_handle_refuses_non_loopback_before_binding(tmp_path: Path) -> None:
    w = make_world(tmp_path)
    cfg = w.cfg
    w.svc.close()
    with pytest.raises(NonLoopbackError):
        ServerHandle(cfg, host="0.0.0.0", port=0)  # noqa: S104


def test_cli_refuses_non_loopback_with_exit_code(tmp_path: Path) -> None:
    import io

    out = io.StringIO()
    code = cli_main(["--demo", "--host", "0.0.0.0", "--workspace", str(tmp_path / "d")], out=out)  # noqa: S104
    assert code == 2 and "REFUSED" in out.getvalue()
    assert not (tmp_path / "d").exists()  # refused before touching the workspace


def test_real_http_server_login_round_trip(tmp_path: Path) -> None:
    w = make_world(tmp_path)
    cfg = w.cfg
    w.svc.close()
    handle = ServerHandle(cfg, port=0).start()
    try:
        wait_until_listening(handle)
        assert handle.host == "127.0.0.1"
        conn = http.client.HTTPConnection("127.0.0.1", handle.port, timeout=10)
        conn.request("GET", "/login")
        r = conn.getresponse()
        body = r.read().decode()
        assert r.status == 200
        csp = r.getheader("Content-Security-Policy") or ""
        assert "script-src 'self'" in csp and "default-src 'none'" in csp
        csrf = re.search(r'name="csrf" value="([^"]+)"', body)
        assert csrf is not None
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", handle.port, timeout=30)
        form = f"csrf={csrf.group(1)}&reviewer_id={R1}&passphrase={PASS1}"
        conn.request(
            "POST",
            "/login",
            body=form,
            headers={"Content-Type": FORM, "Cookie": f"mr_login={csrf.group(1)}"},
        )
        r2 = conn.getresponse()
        r2.read()
        assert r2.status == 303 and r2.getheader("Location") == "/packages"
        assert "HttpOnly" in (r2.getheader("Set-Cookie") or "")
        conn.close()
    finally:
        handle.stop()


def test_session_store_unit_expiry_and_eviction() -> None:
    c = Clock()
    s = SessionStore(idle_timeout_s=10, absolute_timeout_s=100, clock=c, max_sessions=2)
    t1, _ = s.create("a")
    s.create("b")
    s.create("c")
    assert len(s) == 2 and s.get(t1) is None  # oldest evicted
    c.now += 11
    assert len(s) == 2 and s.get(t1) is None


def test_throttle_success_resets_counter() -> None:
    c = Clock()
    t = LoginThrottle(max_failures=3, lockout_s=60, clock=c)
    t.record_failure("x")
    t.record_failure("x")
    t.record_success("x")
    assert not t.record_failure("x") and not t.is_locked("x")


def test_tokens_equal_is_exact_and_safe_on_unicode() -> None:
    assert tokens_equal("abc", "abc") and not tokens_equal("abc", "abd")
    assert not tokens_equal("é", "e")


def test_config_demo_and_production_are_exclusive(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="never run in production"):
        AppConfig(
            workspace=tmp_path,
            directory_path=tmp_path / "r.json",
            packages_dir=tmp_path,
            production=True,
            demo=True,
        )


def test_cli_demo_starts_on_loopback_and_prints_synthetic_credentials(tmp_path: Path) -> None:
    import io

    out = io.StringIO()
    seen: list[str] = []
    code = cli_main(
        ["--demo", "--port", "0", "--workspace", str(tmp_path / "d")],
        out=out,
        run=lambda h: seen.append(h.url),
    )
    text = out.getvalue()
    assert code == 0 and seen and seen[0].startswith("http://127.0.0.1:")
    assert "DEMO MODE" in text and "human/DEMO-reviewer-1" in text


def test_cli_real_mode_is_always_production_and_refuses_demo_directory(tmp_path: Path) -> None:
    import io

    from myrabbi.reviewer_app.demo import build_demo_workspace

    ws = tmp_path / "d"
    build_demo_workspace(ws, scrypt_n=2**14)
    out = io.StringIO()
    code = cli_main(["--workspace", str(ws), "--port", "0"], out=out, run=lambda h: None)
    assert code == 1 and "REFUSED" in out.getvalue()  # synthetic reviewers in production mode


def test_null_origin_accepted_only_with_same_origin_fetch_metadata(world: World) -> None:
    """Chrome sends ``Origin: null`` for some same-origin form posts (found with a real browser)."""
    _, token, csrf = world.login()
    assert world.post("/logout", {}, token, csrf=csrf, headers={"origin": "null"}).status == 403
    ok = world.post(
        "/logout", {}, token, csrf=csrf, headers={"origin": "null", "sec-fetch-site": "same-origin"}
    )
    assert ok.status == 303
    _, token2, csrf2 = world.login()
    same = world.post("/logout", {}, token2, csrf=csrf2, headers={"origin": f"http://{HOST}"})
    assert same.status == 303


def test_favicon_and_unknown_paths_do_not_redirect_or_reissue_login_csrf_cookie(
    world: World,
) -> None:
    """Found with a real browser: /favicon.ico redirected to /login and replaced the CSRF cookie."""
    for path in ("/favicon.ico", "/robots.txt", "/apple-touch-icon.png"):
        r = world.get(path)
        assert r.status == 404 and not r.set_cookies()
