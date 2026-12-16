"""Token-bucket rate limiting (per pseudonymous user and global). In-process state.

Fails closed: a limited request is not processed. To avoid amplification, the user gets the
fixed "slow down" notice at most once per ``notice_every_s``; further excess is dropped silently.
Limitation: this base class is per process and resets on restart; production uses
``PersistentRateLimiter`` below. All state is guarded by a lock (thread-safe) and ``forget``
erases one user's bucket (B-028 items 3-4).
"""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any


class RateDecision(StrEnum):
    ALLOW = "allow"
    LIMITED_NOTIFY = "limited-notify"
    LIMITED_SILENT = "limited-silent"


@dataclass
class _Bucket:
    tokens: float
    updated: float
    last_notice: float = float("-inf")


class RateLimiter:
    def __init__(
        self,
        *,
        per_user_burst: int = 5,
        per_user_per_minute: float = 10.0,
        global_burst: int = 100,
        global_per_minute: float = 600.0,
        notice_every_s: float = 60.0,
        max_users: int = 100_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if (
            min(per_user_burst, global_burst) < 1
            or min(per_user_per_minute, global_per_minute) <= 0
        ):
            raise ValueError("rate limits must be positive")
        self._u = (float(per_user_burst), per_user_per_minute / 60.0)
        self._g = (float(global_burst), global_per_minute / 60.0)
        self._notice_every, self._max_users, self._clock = notice_every_s, max_users, clock
        self._lock = threading.RLock()
        self._users: dict[str, _Bucket] = {}
        now = clock()
        self._global = _Bucket(self._g[0], now)

    @staticmethod
    def _refill(b: _Bucket, cap_rate: tuple[float, float], now: float) -> None:
        cap, rate = cap_rate
        b.tokens = min(cap, b.tokens + (now - b.updated) * rate)
        b.updated = now

    def check(self, user_id: str) -> RateDecision:
        with self._lock:
            return self._check(user_id)

    def forget(self, user_id: str) -> int:
        """Erase this user's bucket (right to erasure, C10). Returns how many records went."""
        with self._lock:
            return 1 if self._users.pop(user_id, None) is not None else 0

    def _check(self, user_id: str) -> RateDecision:
        now = self._clock()
        if len(self._users) >= self._max_users and user_id not in self._users:
            self._evict(now)
            if len(self._users) >= self._max_users:
                return RateDecision.LIMITED_SILENT  # bounded memory: fail closed
        b = self._users.setdefault(user_id, _Bucket(self._u[0], now))
        self._refill(b, self._u, now)
        self._refill(self._global, self._g, now)
        if b.tokens >= 1.0 and self._global.tokens >= 1.0:
            b.tokens -= 1.0
            self._global.tokens -= 1.0
            return RateDecision.ALLOW
        if now - b.last_notice >= self._notice_every:
            b.last_notice = now
            return RateDecision.LIMITED_NOTIFY
        return RateDecision.LIMITED_SILENT

    def _evict(self, now: float) -> None:
        full = [
            u
            for u, b in self._users.items()
            if b.tokens + (now - b.updated) * self._u[1] >= self._u[0]
        ]
        for u in full[: max(1, len(full))]:
            del self._users[u]


class PersistentRateLimiter(RateLimiter):
    """RateLimiter whose bucket state survives restarts (SQLite, wall-clock time).

    Without this a restart (or crash loop) refills every bucket, which defeats the limit.
    State holds only pseudonymous user hashes, token counts and timestamps: no message text.
    Storage failure fails CLOSED (the request is limited), never open. Emergency messages are
    routed before the limiter and are unaffected.
    """

    _GLOBAL = "\x00global"

    def __init__(self, path: Path, *, clock: Callable[[], float] = time.time, **kw: Any) -> None:
        super().__init__(clock=clock, **kw)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS buckets("
            "user TEXT PRIMARY KEY, tokens REAL NOT NULL, updated REAL NOT NULL, "
            "last_notice REAL NOT NULL)"
        )
        g = self._load(self._GLOBAL)
        if g is not None:
            self._global = g

    def _load(self, key: str) -> _Bucket | None:
        row = self._db.execute(
            "SELECT tokens, updated, last_notice FROM buckets WHERE user=?", (key,)
        ).fetchone()
        return None if row is None else _Bucket(float(row[0]), float(row[1]), float(row[2]))

    def _save(self, key: str, b: _Bucket) -> None:
        ln = -1e18 if b.last_notice == float("-inf") else b.last_notice
        self._db.execute(
            "INSERT OR REPLACE INTO buckets(user, tokens, updated, last_notice) VALUES(?,?,?,?)",
            (key, b.tokens, b.updated, ln),
        )

    def check(self, user_id: str) -> RateDecision:
        with self._lock:
            try:
                if user_id not in self._users:
                    b = self._load(user_id)
                    if b is not None:
                        self._users[user_id] = b
                decision = self._check(user_id)
                if user_id in self._users:
                    self._save(user_id, self._users[user_id])
                self._save(self._GLOBAL, self._global)
                return decision
            except sqlite3.Error:
                return RateDecision.LIMITED_SILENT  # fail closed

    def forget(self, user_id: str) -> int:
        """Erase this user's bucket from memory AND the database."""
        with self._lock:
            n = super().forget(user_id)
            cur = self._db.execute("DELETE FROM buckets WHERE user=?", (user_id,))
            return n + max(cur.rowcount, 0)

    def close(self) -> None:
        with self._lock:
            self._db.close()
