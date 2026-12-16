"""Persistent inbound idempotency with an explicit crash-recovery state machine.

States per provider message id::

    CLAIMED  processing started; NOTHING has been sent to the user yet
    SENDING  an outbound send was attempted (outcome unknown if we crash here)
    DONE     processing and send finished
    FAILED   the send raised and the transport PROVED nothing was sent (B-028 item 6): terminal
             for automatic processing (a redelivery is still a duplicate, so nothing can be sent
             twice), listed by ``failed_sends`` and re-opened only by an explicit
             ``retry_failed`` call. An AMBIGUOUS failure stays SENDING (``unresolved_sends``).

Guarantees:
* A message that reached SENDING or DONE is never processed again: *at-most-once* delivery of an
  answer to a religious question (a crash mid-send may leave the user unanswered; they can
  re-ask; we prefer that to a possibly different second answer).
* A message stuck in CLAIMED for longer than ``stale_after_s`` (process died before sending
  anything) may be claimed again when the provider redelivers the webhook, at most
  ``max_attempts`` times. Nothing was sent, so reprocessing cannot double-answer.
* The message TEXT is never stored here - only the provider id, state, timestamps, a counter and
  (optionally) the pseudonymous user id so ``forget_user`` can erase one user's rows.
* Thread-safe: one connection shared across threads behind a lock (``check_same_thread=False``).

Limitation: provider ids are stored in clear (needed for matching). They are not user ids.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path

CLAIMED, SENDING, DONE, FAILED = "CLAIMED", "SENDING", "DONE", "FAILED"


class InboundDeduper:
    def __init__(
        self,
        db_path: Path | str = ":memory:",
        *,
        stale_after_s: float = 300.0,
        max_attempts: int = 3,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._stale, self._max, self._clock = stale_after_s, max_attempts, clock
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS seen (id TEXT PRIMARY KEY, state TEXT NOT NULL "
                "DEFAULT 'DONE', updated_at REAL NOT NULL DEFAULT 0, attempts INTEGER NOT NULL "
                "DEFAULT 1, user_id TEXT)"
            )
            cols = {r[1] for r in self._conn.execute("PRAGMA table_info(seen)")}
            for name, ddl in (
                ("state", "ALTER TABLE seen ADD COLUMN state TEXT NOT NULL DEFAULT 'DONE'"),
                ("updated_at", "ALTER TABLE seen ADD COLUMN updated_at REAL NOT NULL DEFAULT 0"),
                ("attempts", "ALTER TABLE seen ADD COLUMN attempts INTEGER NOT NULL DEFAULT 1"),
                ("user_id", "ALTER TABLE seen ADD COLUMN user_id TEXT"),
            ):
                if name not in cols:  # Phase 0 databases had only (id): treat old rows as DONE
                    self._conn.execute(ddl)
            self._conn.execute("CREATE INDEX IF NOT EXISTS seen_user ON seen(user_id)")
            self._conn.commit()

    def claim(self, provider_message_id: str, user_id: str | None = None) -> bool:
        """True if this delivery should be processed (new, or a stale never-sent claim).
        ``user_id`` (pseudonymous) lets ``forget_user`` erase the row later."""
        with self._lock:
            now = self._clock()
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO seen(id, state, updated_at, attempts, user_id) "
                "VALUES (?,?,?,1,?)",
                (provider_message_id, CLAIMED, now, user_id),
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

    def attach_user(self, provider_message_id: str, user_id: str) -> None:
        """Record which (pseudonymous) user a claimed id belongs to, if not yet known."""
        with self._lock:
            self._conn.execute(
                "UPDATE seen SET user_id=? WHERE id=? AND user_id IS NULL",
                (user_id, provider_message_id),
            )
            self._conn.commit()

    def mark_sending(self, provider_message_id: str) -> None:
        self._set(provider_message_id, SENDING, only_from=(CLAIMED, SENDING))

    def complete(self, provider_message_id: str) -> None:
        self._set(provider_message_id, DONE, only_from=(CLAIMED, SENDING))

    def mark_failed(self, provider_message_id: str) -> None:
        """SENDING -> FAILED: the transport proved nothing was sent. Never auto-retried."""
        self._set(provider_message_id, FAILED, only_from=(SENDING,))

    def retry_failed(self, provider_message_id: str) -> bool:
        """EXPLICIT operator retry of a FAILED id: back to CLAIMED (attempt counted, bounded by
        ``max_attempts``). True means the caller may process the message again; a message that
        is not FAILED (in particular an ambiguous SENDING one) is never re-opened."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE seen SET state=?, updated_at=?, attempts=attempts+1 WHERE id=? "
                "AND state=? AND attempts<?",
                (CLAIMED, self._clock(), provider_message_id, FAILED, self._max),
            )
            self._conn.commit()
            return cur.rowcount == 1

    def _set(self, mid: str, state: str, *, only_from: tuple[str, ...]) -> None:
        marks = ",".join("?" for _ in only_from)
        with self._lock:
            self._conn.execute(
                f"UPDATE seen SET state=?, updated_at=? WHERE id=? AND state IN ({marks})",  # noqa: S608
                (state, self._clock(), mid, *only_from),
            )
            self._conn.commit()

    def state_of(self, provider_message_id: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT state FROM seen WHERE id=?", (provider_message_id,)
            ).fetchone()
        return None if row is None else str(row[0])

    def unresolved_sends(self) -> list[str]:
        """Ids stuck in SENDING: outcome unknown, never retried automatically."""
        with self._lock:
            return [
                r[0] for r in self._conn.execute("SELECT id FROM seen WHERE state=?", (SENDING,))
            ]

    def failed_sends(self) -> list[str]:
        """Ids whose send provably did not happen (see :meth:`retry_failed`)."""
        with self._lock:
            return [
                r[0] for r in self._conn.execute("SELECT id FROM seen WHERE state=?", (FAILED,))
            ]

    def forget(self, provider_message_ids: Iterable[str]) -> int:
        """Erase the rows for these provider ids. Returns the number of rows deleted."""
        n = 0
        with self._lock:
            for mid in provider_message_ids:
                n += self._conn.execute("DELETE FROM seen WHERE id=?", (mid,)).rowcount
            self._conn.commit()
        return n

    def forget_user(self, user_id: str) -> int:
        """Erase every row recorded for one pseudonymous user (right to erasure, C10)."""
        with self._lock:
            n = self._conn.execute("DELETE FROM seen WHERE user_id=?", (user_id,)).rowcount
            self._conn.commit()
        return n

    def close(self) -> None:
        with self._lock:
            self._conn.close()
