"""Authentication primitives: loopback-only binding, sessions, CSRF tokens, login lockout.

* Tokens come from :mod:`secrets`; session ids are stored only as SHA-256 digests; every
  comparison of a secret/token uses :func:`hmac.compare_digest`.
* Sessions expire after an idle timeout (default 30 minutes) and an absolute lifetime.
* Failed logins (and failed signing-passphrase entries) lock the reviewer id after N attempts.
  Unknown ids are counted too, so the lockout does not reveal which ids exist.
* Nothing here ever sees, stores or logs a passphrase.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from myrabbi.errors import FailClosedError

Clock = Callable[[], float]
Role = Literal["reviewer", "admin", "observer"]
REVIEWER_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/_.@-]{0,79}$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,128}$")
SESSION_COOKIE = "mr_session"
LOGIN_CSRF_COOKIE = "mr_login"
LANG_COOKIE = "mr_lang"

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; "
    "frame-ancestors 'none'; object-src 'none'"
)
SECURITY_HEADERS: tuple[tuple[str, str], ...] = (
    ("Content-Security-Policy", CSP),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "same-origin"),
    ("Cache-Control", "no-store"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"),
)


class NonLoopbackError(FailClosedError):
    """Refused: the reviewer application only ever listens on a loopback address."""


def require_loopback(host: str) -> str:
    """Return the normalised loopback address, or raise. ``localhost`` maps to 127.0.0.1;
    ``0.0.0.0``, ``::``, empty strings, LAN/public addresses and other names are refused."""
    h = host.strip()
    if h.casefold() == "localhost":
        return "127.0.0.1"
    try:
        ip = ipaddress.ip_address(h)
    except ValueError as exc:
        raise NonLoopbackError("host must be a loopback IP address (127.0.0.1 or ::1)") from exc
    if not ip.is_loopback:
        raise NonLoopbackError("refusing to bind to a non-loopback address")
    return str(ip)


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def tokens_equal(a: str, b: str) -> bool:
    """Constant-time equality for secrets/tokens (encodes so non-ASCII cannot raise)."""
    return hmac.compare_digest(a.encode("utf-8", "replace"), b.encode("utf-8", "replace"))


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()


@dataclass(slots=True)
class Session:
    sid: str  # SHA-256 of the cookie token
    reviewer_id: str
    role: Role
    csrf: str
    created: float
    last_seen: float


class SessionStore:
    def __init__(
        self,
        *,
        idle_timeout_s: float,
        absolute_timeout_s: float,
        clock: Clock = time.monotonic,
        max_sessions: int = 16,
    ) -> None:
        self._idle, self._abs, self._clock, self._max = (
            idle_timeout_s,
            absolute_timeout_s,
            clock,
            max_sessions,
        )
        self._by_sid: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self, reviewer_id: str, role: Role = "reviewer") -> tuple[str, Session]:
        """Returns (cookie token, session). Always a fresh token (no session fixation)."""
        token = new_token(32)
        now = self._clock()
        s = Session(_digest(token), reviewer_id, role, new_token(32), now, now)
        with self._lock:
            self._sweep(now)
            while len(self._by_sid) >= self._max:  # bounded memory: evict the oldest
                oldest = min(self._by_sid.values(), key=lambda x: x.last_seen)
                del self._by_sid[oldest.sid]
            self._by_sid[s.sid] = s
        return token, s

    def get(self, token: str | None) -> Session | None:
        """Look up and touch a session; expired sessions are destroyed and read as absent."""
        if not token or not TOKEN_RE.match(token):
            return None
        now = self._clock()
        with self._lock:
            s = self._by_sid.get(_digest(token))
            if s is None:
                return None
            if now - s.last_seen > self._idle or now - s.created > self._abs:
                del self._by_sid[s.sid]
                return None
            s.last_seen = now
            return s

    def destroy(self, token: str | None) -> None:
        if token:
            with self._lock:
                self._by_sid.pop(_digest(token), None)

    def destroy_for(self, reviewer_id: str) -> None:
        with self._lock:
            for sid in [k for k, v in self._by_sid.items() if v.reviewer_id == reviewer_id]:
                del self._by_sid[sid]

    def remaining_idle(self, s: Session) -> int:
        return max(0, int(self._idle - (self._clock() - s.last_seen)))

    def _sweep(self, now: float) -> None:
        for sid in [
            k
            for k, v in self._by_sid.items()
            if now - v.last_seen > self._idle or now - v.created > self._abs
        ]:
            del self._by_sid[sid]

    def __len__(self) -> int:
        return len(self._by_sid)


class LoginThrottle:
    """Counts consecutive failures per id; ``max_failures`` locks that id for ``lockout_s``."""

    def __init__(
        self,
        *,
        max_failures: int,
        lockout_s: float,
        clock: Clock = time.monotonic,
        max_tracked: int = 1000,
    ) -> None:
        self._max, self._lockout, self._clock, self._cap = (
            max_failures,
            lockout_s,
            clock,
            max_tracked,
        )
        self._state: dict[str, tuple[int, float]] = {}  # key -> (failures, locked_until)
        self._lock = threading.Lock()

    @staticmethod
    def _key(reviewer_id: str) -> str:
        return _digest(reviewer_id.strip().casefold())

    def is_locked(self, reviewer_id: str) -> bool:
        with self._lock:
            st = self._state.get(self._key(reviewer_id))
            if st is None:
                return False
            _failures, until = st
            if until and self._clock() >= until:
                del self._state[self._key(reviewer_id)]  # lock elapsed: start afresh
                return False
            return bool(until)

    def record_failure(self, reviewer_id: str) -> bool:
        """Returns True if this failure caused (or continues) a lockout."""
        k = self._key(reviewer_id)
        with self._lock:
            if len(self._state) >= self._cap and k not in self._state:
                self._state.pop(next(iter(self._state)))
            failures, until = self._state.get(k, (0, 0.0))
            if until and self._clock() < until:
                return True
            failures += 1
            until = self._clock() + self._lockout if failures >= self._max else 0.0
            self._state[k] = (failures, until)
            return bool(until)

    def record_success(self, reviewer_id: str) -> None:
        with self._lock:
            self._state.pop(self._key(reviewer_id), None)
