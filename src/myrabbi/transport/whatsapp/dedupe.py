"""Webhook-level inbound de-duplication: the project's ``InboundDeduper`` state machine
(CLAIMED -> SENDING -> DONE, at-most-once answer). ``forget`` / ``forget_user`` (erase hooks) now
live on the base class (B-028 items 3-4); this subclass is kept so existing imports keep working."""

from __future__ import annotations

from myrabbi.transport.dedupe import InboundDeduper


class ErasableDeduper(InboundDeduper):
    """Alias of :class:`InboundDeduper` (which is itself erasable and thread-safe)."""
