"""Rate limiters with per-user erasure. Thin subclasses of ``transport.ratelimit``: they add a
``forget`` hook only (the base classes have no erase path). Subclassing is used rather than
editing ``transport/ratelimit.py``."""

from __future__ import annotations

from typing import Protocol

from myrabbi.transport.ratelimit import PersistentRateLimiter, RateLimiter


class SupportsForget(Protocol):
    def forget(self, user_id: str) -> int: ...


class ErasableRateLimiter(PersistentRateLimiter):
    def forget(self, user_id: str) -> int:
        n = 1 if self._users.pop(user_id, None) is not None else 0
        cur = self._db.execute("DELETE FROM buckets WHERE user=?", (user_id,))
        return n + max(cur.rowcount, 0)


class InMemoryErasableRateLimiter(RateLimiter):
    def forget(self, user_id: str) -> int:
        return 1 if self._users.pop(user_id, None) is not None else 0
