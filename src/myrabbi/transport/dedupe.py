"""Persistent inbound idempotency with an explicit crash-recovery state machine.

States per provider message id::

    CLAIMED  processing started; NOTHING has been sent to the user yet
    SENDING  an outbound send was attempted (outcome unknown if we crash here)
    DONE     processing and send finished

Guarantees:
* A message that reached SENDING or DONE is never processed again: *at-most-once* delivery of an
  answer to a religious question (a crash mid-send may leave the user unanswered; they can
  re-ask; we prefer that to a possibly different second answer).
* A message stuck in CLAIMED for longer than ``stale_after_s`` (process died before sending
  anything) may be claimed again when the provider redelivers the webhook, at most
  ``max_attempts`` times. Nothing was sent, so reprocessing cannot double-answer.
* The message TEXT is never stored here - only the provider id, state, timestamps and a counter.

Limitation: provider ids are stored in clear (needed for matching). They are not user ids.
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

CLAIMED, SENDING, DONE = "CLAIMED", "SENDING", "DONE"


class InboundDeduper:
    def __init__(
        self,
        db_path: Path | str = ":memory:",
        *,
        stale_after_s: float = 300.0,
        max_attempts: int = 3,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._conn = sqlite3.connect(str(db_path))
        self._stale, self._max, self._clock = stale_after_s, max_attempts, clock
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS seen (id TEXT PRIMARY KEY, state TEXT NOT NULL "
            "DEFAULT 'DONE', updated_at REAL NOT NULL DEFAULT 0, attempts INTEGER NOT NULL "
            "DEFAULT 1)"
        )
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(seen)")}
        for name, ddl in (
            ("state", "ALTER TABLE seen ADD COLUMN state TEXT NOT NULL DEFAULT 'DONE'"),
            ("updated_at", "ALTER TABLE seen ADD COLUMN updated_at REAL NOT NULL DEFAULT 0"),
            ("attempts", "ALTER TABLE seen ADD COLUMN attempts INTEGER NOT NULL DEFAULT 1"),
        ):
            if name not in cols:  # Phase 0 databases had only (id): treat old rows as DONE
                self._conn.execute(ddl)
        self._conn.commit()

    def claim(self, provider_message_id: str) -> bool:
        """True if this delivery should be processed (new, or a stale never-sent claim)."""
        now = self._clock()
        cur = self._conn.execute(
            "INSERT OR IGNORE INTO seen(id, state, updated_at, attempts) VALUES (?,?,?,1)",
            (provider_message_id, CLAIMED, now),
        )
        if cur.rowcount == 1:
            self._conn.commit()
            return True
        cur = self._conn.execute(
            "UPDATE seen SET updated_at=?, attempts=attempts+1 WHERE id=? AND state=? "
            "AND updated_at<=? AND attempts<?",
            (now, provider_message_id, CLAIMED, now - self._stale, self._max),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def mark_sending(self, provider_message_id: str) -> None:
        self._set(provider_message_id, SENDING, only_from=(CLAIMED, SENDING))

    def complete(self, provider_message_id: str) -> None:
        self._set(provider_message_id, DONE, only_from=(CLAIMED, SENDING))

    def _set(self, mid: str, state: str, *, only_from: tuple[str, ...]) -> None:
        marks = ",".join("?" for _ in only_from)
        self._conn.execute(
            f"UPDATE seen SET state=?, updated_at=? WHERE id=? AND state IN ({marks})",  # noqa: S608
            (state, self._clock(), mid, *only_from),
        )
        self._conn.commit()

    def state_of(self, provider_message_id: str) -> str | None:
        row = self._conn.execute(
            "SELECT state FROM seen WHERE id=?", (provider_message_id,)
        ).fetchone()
        return None if row is None else str(row[0])

    def unresolved_sends(self) -> list[str]:
        """Ids stuck in SENDING: outcome unknown, never retried automatically."""
        return [r[0] for r in self._conn.execute("SELECT id FROM seen WHERE state=?", (SENDING,))]

    def close(self) -> None:
        self._conn.close()
