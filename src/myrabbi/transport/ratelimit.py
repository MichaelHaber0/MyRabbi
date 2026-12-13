"""Token-bucket rate limiting (per pseudonymous user and global). In-process state.

Fails closed: a limited request is not processed. To avoid amplification, the user gets the
fixed "slow down" notice at most once per ``notice_every_s``; further excess is dropped silently.
Limitation: state is per process and resets on restart (documented in SECURITY.md).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum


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
        self._users: dict[str, _Bucket] = {}
        now = clock()
        self._global = _Bucket(self._g[0], now)

    @staticmethod
    def _refill(b: _Bucket, cap_rate: tuple[float, float], now: float) -> None:
        cap, rate = cap_rate
        b.tokens = min(cap, b.tokens + (now - b.updated) * rate)
        b.updated = now

    def check(self, user_id: str) -> RateDecision:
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
