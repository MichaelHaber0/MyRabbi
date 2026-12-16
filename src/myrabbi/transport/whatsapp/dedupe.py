"""Webhook-level inbound de-duplication: the project's ``InboundDeduper`` state machine
(CLAIMED -> SENDING -> DONE, at-most-once answer) plus an erase hook (``forget``)."""

from __future__ import annotations

from collections.abc import Iterable

from myrabbi.transport.dedupe import InboundDeduper


class ErasableDeduper(InboundDeduper):
    def forget(self, provider_message_ids: Iterable[str]) -> int:
        n = 0
        for mid in provider_message_ids:
            n += self._conn.execute("DELETE FROM seen WHERE id=?", (mid,)).rowcount
        self._conn.commit()
        return n
