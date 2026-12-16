"""HTTP layer: a pure ``ReviewerApp.handle(Request) -> Response`` plus a thin stdlib adapter.

Defences implemented here (each has tests): loopback-only bind, Host/Origin checks (DNS-rebinding
and cross-site POSTs), per-session CSRF token on EVERY POST (login uses a double-submit token),
HttpOnly + SameSite=Strict session cookie, idle timeout, strict CSP and other security headers,
request-size / URL-length limits, generic error pages (no stack traces, no echoed input), and no
request logging of paths, queries or bodies.
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

from myrabbi.reviewer_app import render
from myrabbi.reviewer_app.assets import CSS, JS
from myrabbi.reviewer_app.config import AppConfig
from myrabbi.reviewer_app.i18n import Lang, Translator, pick_lang
from myrabbi.reviewer_app.models import ID_RE
from myrabbi.reviewer_app.security import (
    LANG_COOKIE,
    LOGIN_CSRF_COOKIE,
    SECURITY_HEADERS,
    SESSION_COOKIE,
    NonLoopbackError,
    Session,
    new_token,
    require_loopback,
    tokens_equal,
)
from myrabbi.reviewer_app.service import (
    ActionResult,
    Filters,
    PackageStatus,
    ReviewerService,
)

MAX_URL_LEN = 2048
MAX_FORM_FIELDS = 300
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]"})


@dataclass(slots=True)
class Request:
    method: str
    target: str  # raw request target: path + optional query
    headers: dict[str, str] = field(default_factory=dict)  # lower-case names
    body: bytes = b""

    def header(self, name: str) -> str:
        return self.headers.get(name.lower(), "")


@dataclass(slots=True)
class Response:
    status: int
    body: bytes = b""
    headers: list[tuple[str, str]] = field(default_factory=list)

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def header(self, name: str) -> str:
        return next((v for k, v in self.headers if k.lower() == name.lower()), "")

    def set_cookies(self) -> list[str]:
        return [v for k, v in self.headers if k.lower() == "set-cookie"]


def parse_cookies(header: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in header.split(";"):
        name, sep, value = part.strip().partition("=")
        if sep and name and name not in out and len(value) <= 256:
            out[name] = value
    return out


def _cookie(name: str, value: str, *, path: str = "/", max_age: int | None = None) -> str:
    c = f"{name}={value}; Path={path}; HttpOnly; SameSite=Strict"
    return c + (f"; Max-Age={max_age}" if max_age is not None else "")


class ReviewerApp:
    def __init__(self, service: ReviewerService, *, port: int | None = None) -> None:
        self.svc = service
        self.cfg: AppConfig = service.cfg
        self.port = port  # known once the socket is bound; Host header must then match it

    # ---- entry point ---------------------------------------------------------------------

    def handle(self, req: Request) -> Response:
        try:
            return self._finish(self._dispatch(req))
        except Exception:  # fail closed: nothing about the error or the request is echoed
            return self._finish(self._plain(500, "error.internal", req))

    def _finish(self, resp: Response) -> Response:
        have = {k.lower() for k, _ in resp.headers}
        for k, v in SECURITY_HEADERS:
            if k.lower() not in have:
                resp.headers.append((k, v))
        return resp

    # ---- helpers -------------------------------------------------------------------------

    def _lang(self, req: Request, query: dict[str, str]) -> tuple[Lang, bool]:
        cookie = parse_cookies(req.header("cookie")).get(LANG_COOKIE)
        asked = query.get("lang")
        if asked in ("en", "he"):
            return pick_lang(asked), True
        return pick_lang(cookie, pick_lang(self.cfg.default_lang)), False

    def _ctx(self, req: Request, lang: Lang, session: Session | None) -> render.Ctx:
        return render.Ctx(
            t=Translator(lang),
            session=session,
            demo=self.cfg.demo,
            production=self.cfg.production,
            path_with_query=req.target.split("#")[0][:MAX_URL_LEN],
            idle_seconds=self.svc.sessions.remaining_idle(session) if session else 0,
            demo_hint=(
                f"{self._demo_id()} / {self.cfg.demo_passphrase}"
                if self.cfg.demo and self.cfg.demo_passphrase
                else ""
            ),
        )

    def _demo_id(self) -> str:
        ids = self.svc.directory.ids()
        return ids[0] if ids else ""

    def _html(
        self, status: int, body: str, *, cookies: tuple[str, ...] = (), lang_cookie: str = ""
    ) -> Response:
        r = Response(status, body.encode("utf-8"), [("Content-Type", "text/html; charset=utf-8")])
        for c in cookies:
            r.headers.append(("Set-Cookie", c))
        if lang_cookie:
            r.headers.append(("Set-Cookie", _cookie(LANG_COOKIE, lang_cookie)))
        return r

    def _redirect(self, location: str, *, cookies: tuple[str, ...] = ()) -> Response:
        if not location.startswith("/") or location.startswith("//"):
            raise ValueError("internal redirects only")
        r = Response(303, b"", [("Location", location), ("Content-Type", "text/plain")])
        for c in cookies:
            r.headers.append(("Set-Cookie", c))
        return r

    def _plain(
        self, status: int, key: str, req: Request, session: Session | None = None
    ) -> Response:
        lang = pick_lang(
            parse_cookies(req.header("cookie")).get(LANG_COOKIE), pick_lang(self.cfg.default_lang)
        )
        ctx = self._ctx(req, lang, session)
        return self._html(status, render.error_page(ctx, status, key))

    def _host_ok(self, req: Request) -> bool:
        host = req.header("host").strip().casefold()
        name, sep, port = host.rpartition(":")
        if not sep or host.endswith("]"):  # no port (or a bare IPv6 literal)
            name, port = host, ""
        if name not in LOOPBACK_HOSTS:
            return False
        return not (self.port is not None and port and port != str(self.port))

    # ---- dispatch ------------------------------------------------------------------------

    def _dispatch(self, req: Request) -> Response:
        if len(req.target) > MAX_URL_LEN:
            return self._plain(414, "error.too_long", req)
        if req.method not in ("GET", "POST"):
            return self._plain(405, "error.method", req)
        if not self._host_ok(req):
            return self._plain(403, "error.host", req)
        parts = urlsplit(req.target)
        path = parts.path
        query = {k: v[0] for k, v in parse_qs(parts.query, max_num_fields=20).items() if v}
        if req.method == "GET" and path in ("/static/app.css", "/static/app.js"):
            ctype = "text/css" if path.endswith("css") else "text/javascript"
            return Response(
                200,
                (CSS if path.endswith("css") else JS).encode(),
                [("Content-Type", f"{ctype}; charset=utf-8")],
            )
        cookies = parse_cookies(req.header("cookie"))
        token = cookies.get(SESSION_COOKIE)
        session = self.svc.sessions.get(token)
        lang, set_lang = self._lang(req, query)
        stale = tuple([_cookie(SESSION_COOKIE, "", max_age=0)] if token and session is None else [])
        if req.method == "POST":
            return self._post(req, path, parts.query, cookies, token, session, lang, stale)
        resp = self._get(req, path, query, cookies, session, lang, stale)
        if set_lang:
            resp.headers.append(("Set-Cookie", _cookie(LANG_COOKIE, lang)))
        return resp

    # ---- GET -----------------------------------------------------------------------------

    def _get(
        self,
        req: Request,
        path: str,
        query: dict[str, str],
        cookies: dict[str, str],
        session: Session | None,
        lang: Lang,
        stale: tuple[str, ...],
    ) -> Response:
        if path == "/login":
            return self._login_page(req, lang, session=None, cookies=stale)
        if not self._is_known_get(path):
            return self._plain(404, "error.not_found", req, session)  # no redirect, no cookies
        if session is None:
            return self._redirect("/login", cookies=stale)
        ctx = self._ctx(req, lang, session)
        if path == "/":
            return self._redirect("/packages")
        if path == "/packages":
            flt = {k: query.get(k, "") for k in ("status", "topic", "plang")}
            if flt["status"] and flt["status"] not in {s.value for s in PackageStatus}:
                flt["status"] = ""
            rows = self.svc.list_rows(Filters(flt["status"], flt["topic"][:40], flt["plang"][:3]))
            body = render.packages_page(
                ctx, rows, topics=self.svc.topics(), flt=flt, problems=self.svc.problems
            )
            return self._html(200, body)
        if path.startswith("/packages/") and path.count("/") == 2:
            pid = path.split("/")[2]
            d = self.svc.detail(pid, session) if ID_RE.match(pid) else None
            if d is None:
                return self._plain(404, "error.not_found", req, session)
            return self._html(
                200,
                render.package_page(
                    ctx, d, done=query.get("done", ""), done_version=query.get("v", "")
                ),
            )
        if path == "/answers":
            return self._html(200, render.answers_page(ctx, self.svc.answers_overview()))
        if path.startswith("/answers/") and path.count("/") == 2:
            aid = path.split("/")[2]
            hist = self.svc.answer_history(aid)
            if not hist:
                return self._plain(404, "error.not_found", req, session)
            return self._html(
                200,
                render.answer_page(
                    ctx,
                    hist,
                    can_sign=self._can_sign(session, hist[-1].entry.scope.topic),
                    done=query.get("done", ""),
                ),
            )
        return self._plain(404, "error.not_found", req, session)

    @staticmethod
    def _is_known_get(path: str) -> bool:
        return path in ("/", "/packages", "/answers") or (
            path.startswith(("/packages/", "/answers/")) and path.count("/") == 2
        )

    def _can_sign(self, session: Session, topic: str) -> bool:
        return session.role == "reviewer" and self.svc.directory.authorized_for(
            session.reviewer_id, topic
        )

    def _login_page(
        self,
        req: Request,
        lang: Lang,
        *,
        session: Session | None,
        cookies: tuple[str, ...] = (),
        error: str = "",
        reviewer_id: str = "",
        status: int = 200,
    ) -> Response:
        csrf = new_token(24)
        ctx = self._ctx(req, lang, session)
        body = render.login_page(ctx, csrf, error=error, reviewer_id=reviewer_id)
        return self._html(
            status, body, cookies=(*cookies, _cookie(LOGIN_CSRF_COOKIE, csrf, path="/login"))
        )

    # ---- POST ----------------------------------------------------------------------------

    def _post(
        self,
        req: Request,
        path: str,
        raw_query: str,
        cookies: dict[str, str],
        token: str | None,
        session: Session | None,
        lang: Lang,
        stale: tuple[str, ...],
    ) -> Response:
        if len(req.body) > self.cfg.max_body_bytes:
            return self._plain(413, "error.too_large", req, session)
        if (
            req.header("content-type").split(";")[0].strip().casefold()
            != "application/x-www-form-urlencoded"
        ):
            return self._plain(415, "error.content_type", req, session)
        origin = req.header("origin")
        fetch_site = req.header("sec-fetch-site")
        if origin == "null":
            # Browsers send "null" for some same-origin form posts; accept it ONLY when the
            # fetch metadata says same-origin (a sandboxed/cross-origin page would not).
            if fetch_site != "same-origin":
                return self._plain(403, "error.origin", req, session)
        elif origin and origin.casefold() != f"http://{req.header('host').casefold()}":
            return self._plain(403, "error.origin", req, session)
        if fetch_site not in ("", "same-origin", "none"):
            return self._plain(403, "error.origin", req, session)
        try:
            form = {
                k: v[0]
                for k, v in parse_qs(
                    req.body.decode("utf-8"),
                    keep_blank_values=True,
                    max_num_fields=MAX_FORM_FIELDS,
                    strict_parsing=bool(req.body),
                ).items()
                if v
            }
        except (UnicodeDecodeError, ValueError):
            return self._plain(400, "error.bad_form", req, session)
        sent_csrf = form.pop("csrf", "")
        if path == "/login":
            return self._login(req, form, sent_csrf, cookies, lang)
        if session is None:
            return self._redirect("/login", cookies=stale)
        if not sent_csrf or not tokens_equal(sent_csrf, session.csrf):
            self.svc.audit_event(
                "csrf",
                "refused",
                reviewer_id=session.reviewer_id,
                action="post",
                codes=("CSRF_INVALID",),
            )
            return self._plain(403, "error.csrf", req, session)
        if path == "/logout":
            self.svc.logout(token, session)
            return self._redirect("/login", cookies=(_cookie(SESSION_COOKIE, "", max_age=0),))
        segs = path.strip("/").split("/")
        if (
            len(segs) == 3
            and segs[0] == "packages"
            and segs[2] in ("approve", "reject", "research")
        ):
            return self._package_action(req, session, lang, segs[1], segs[2], form)
        if len(segs) == 3 and segs[0] == "answers" and segs[2] == "revoke":
            return self._revoke_action(req, session, lang, segs[1], form)
        return self._plain(404, "error.not_found", req, session)

    def _login(
        self,
        req: Request,
        form: dict[str, str],
        sent_csrf: str,
        cookies: dict[str, str],
        lang: Lang,
    ) -> Response:
        expected = cookies.get(LOGIN_CSRF_COOKIE, "")
        if not expected or not sent_csrf or not tokens_equal(sent_csrf, expected):
            self.svc.audit_event("csrf", "refused", action="login", codes=("CSRF_INVALID",))
            return self._login_page(req, lang, session=None, error="csrf", status=403)
        rid = form.get("reviewer_id", "")[:80]
        result = self.svc.login(rid, form.get("passphrase", ""))
        if result.session is None:
            status = 429 if result.error == "locked" else 401
            return self._login_page(
                req,
                lang,
                session=None,
                error=result.error or "invalid",
                reviewer_id=rid,
                status=status,
            )
        return self._redirect(
            "/packages",
            cookies=(
                _cookie(SESSION_COOKIE, result.token),
                _cookie(LOGIN_CSRF_COOKIE, "", path="/login", max_age=0),
            ),
        )

    def _result_response(
        self,
        req: Request,
        session: Session,
        lang: Lang,
        result: ActionResult,
        rerender: Callable[[], str],
    ) -> Response:
        if result.ok:
            return self._redirect(result.redirect)
        if result.refused == "LOCKED":
            return self._login_page(
                req,
                lang,
                session=None,
                error="locked",
                status=429,
                cookies=(_cookie(SESSION_COOKIE, "", max_age=0),),
            )
        if result.refused == "NOT_FOUND":
            return self._plain(404, "error.not_found", req, session)
        if result.refused:
            return self._plain(403, "error.refused", req, session)
        return self._html(422, rerender())

    def _package_action(
        self,
        req: Request,
        session: Session,
        lang: Lang,
        pid: str,
        action: str,
        form: dict[str, str],
    ) -> Response:
        if not ID_RE.match(pid):
            return self._plain(404, "error.not_found", req, session)
        fn = {
            "approve": self.svc.approve,
            "reject": self.svc.reject,
            "research": self.svc.request_research,
        }[action]
        result = fn(session, pid, form)

        def again() -> str:
            d = self.svc.detail(pid, session)
            assert d is not None  # noqa: S101 - the action found the package a moment ago
            safe = {k: v for k, v in form.items() if k != "passphrase"}
            return render.package_page(
                self._ctx(req, lang, session),
                d,
                errors=result.errors,
                values=safe,
                form_name=action,
            )

        return self._result_response(req, session, lang, result, again)

    def _revoke_action(
        self, req: Request, session: Session, lang: Lang, aid: str, form: dict[str, str]
    ) -> Response:
        if not ID_RE.match(aid):
            return self._plain(404, "error.not_found", req, session)
        result = self.svc.revoke(session, aid, form)

        def again() -> str:
            hist = self.svc.answer_history(aid)
            safe = {k: v for k, v in form.items() if k != "passphrase"}
            return render.answer_page(
                self._ctx(req, lang, session),
                hist,
                can_sign=True,
                errors=result.errors,
                values=safe,
            )

        return self._result_response(req, session, lang, result, again)


# ---- stdlib HTTP adapter ------------------------------------------------------------------


class _Worker:
    """All application state (including SQLite connections) lives on ONE worker thread; request
    threads only enqueue work. This also serialises every write."""

    def __init__(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reviewer-app")

    def run[T](self, fn: Callable[[], T], timeout: float = 120.0) -> T:
        return self._pool.submit(fn).result(timeout=timeout)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=True)


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self, addr: tuple[str, int], handler: type[BaseHTTPRequestHandler], family: int
    ) -> None:
        self.address_family = family
        super().__init__(addr, handler)


def _make_handler(
    worker: _Worker, app_ref: list[ReviewerApp], max_body: int
) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "MyRabbiReviewer"
        sys_version = ""
        timeout = 15

        def log_message(self, format: str, *args: Any) -> None:
            return  # never log request lines: paths/queries can name packages

        def _send(self, resp: Response) -> None:
            self.send_response(resp.status)
            for k, v in resp.headers:
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(resp.body)))
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(resp.body)
            self.close_connection = True

        def _quick(self, status: int) -> None:
            self._send(app_ref[0]._finish(Response(status, b"", [("Content-Type", "text/plain")])))

        def _serve(self) -> None:
            if len(self.path) > MAX_URL_LEN:
                return self._quick(414)
            body = b""
            if self.command == "POST":
                if self.headers.get("Transfer-Encoding"):
                    return self._quick(411)
                raw = self.headers.get("Content-Length")
                if raw is None or not raw.isdigit() or len(raw) > 9:
                    return self._quick(411)
                n = int(raw)
                if n > max_body:
                    return self._quick(413)  # body is never read
                body = self.rfile.read(n)
            headers = {k.lower(): v for k, v in self.headers.items()}
            req = Request(self.command, self.path, headers, body)
            resp = worker.run(lambda: app_ref[0].handle(req))
            self._send(resp)

        def do_GET(self) -> None:
            self._serve()

        def do_POST(self) -> None:
            self._serve()

        def do_PUT(self) -> None:
            self._quick(405)

        do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = do_PUT

    return Handler


class ServerHandle:
    """A running loopback server. ``stop()`` closes the socket, the worker and all stores."""

    def __init__(self, cfg: AppConfig, *, host: str = "127.0.0.1", port: int = 0) -> None:
        bind = require_loopback(host)  # raises NonLoopbackError BEFORE any socket is opened
        self.cfg = cfg
        self._worker = _Worker()
        app_ref: list[ReviewerApp] = []
        try:
            svc = self._worker.run(lambda: ReviewerService(cfg))
            app = ReviewerApp(svc)
            app_ref.append(app)
            family = socket.AF_INET6 if ":" in bind else socket.AF_INET
            self._srv = _Server(
                (bind, port), _make_handler(self._worker, app_ref, cfg.max_body_bytes), family
            )
        except BaseException:
            self._worker.run(lambda: app_ref[0].svc.close() if app_ref else None)
            self._worker.shutdown()
            raise
        actual = self._srv.server_address[0]
        if not isinstance(actual, str) or not require_loopback(actual):
            self._srv.server_close()
            raise NonLoopbackError("server bound to a non-loopback address")
        self.app = app
        self.host = bind
        self.port: int = self._srv.server_address[1]
        app.port = self.port
        self._thread = threading.Thread(
            target=self._srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True
        )

    @property
    def url(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host}:{self.port}"

    def start(self) -> ServerHandle:
        self._thread.start()
        return self

    def serve_forever(self) -> None:
        try:
            self._srv.serve_forever()
        finally:
            self.stop()

    def stop(self) -> None:
        if self._thread.is_alive():
            self._srv.shutdown()
            self._thread.join(timeout=5)
        self._srv.server_close()
        self._worker.run(self.app.svc.close)
        self._worker.shutdown()


def wait_until_listening(handle: ServerHandle, timeout: float = 5.0) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with socket.create_connection((handle.host, handle.port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.05)
    raise TimeoutError("server did not start")


__all__ = ["Request", "Response", "ReviewerApp", "ServerHandle", "parse_cookies", "quote"]
