"""Rate limiters with per-user erasure. ``forget`` now lives on the base classes in
``transport.ratelimit`` (B-028 item 4); these subclasses are kept for existing imports."""

from __future__ import annotations

from typing import Protocol

from myrabbi.transport.ratelimit import PersistentRateLimiter, RateLimiter


class SupportsForget(Protocol):
    def forget(self, user_id: str) -> int: ...


class ErasableRateLimiter(PersistentRateLimiter):
    """Alias of :class:`PersistentRateLimiter` (which is itself erasable)."""


class InMemoryErasableRateLimiter(RateLimiter):
    """Alias of :class:`RateLimiter` (which is itself erasable)."""
