"""Per-user WhatsApp state in SQLite: consent, service window, outbound/part state, receipts.

Everything is keyed by the project's hashed user id (``privacy/ids.py``); raw phone numbers are
never stored. Message TEXT is never stored: only a SHA-256 of the sealed text (to detect an
outbound id being reused for different content), counters, states and provider message ids.
``erase_user`` removes every row that belongs to a user.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from myrabbi.transport.whatsapp.errors import OutboundIdReuseError
from myrabbi.transport.whatsapp.payload import ReceiptStatus, StatusEvent

_RANK: dict[ReceiptStatus, int] = {
    ReceiptStatus.FAILED: 0,
    ReceiptStatus.SENT: 1,
    ReceiptStatus.DELIVERED: 2,
    ReceiptStatus.READ: 3,
    ReceiptStatus.PLAYED: 4,
}


class PartState(StrEnum):
    PENDING = "PENDING"  # nothing sent for this part (initial, or waiting for a retry)
    SENDING = "SENDING"  # request issued, outcome unknown: NEVER resent automatically
    ACCEPTED = "ACCEPTED"  # API returned a provider message id
    FAILED = "FAILED"  # permanent failure


@dataclass(frozen=True, slots=True)
class ConsentState:
    opted_out: bool = False
    proactive_opt_in: bool = False
    confirmation_pending: bool = False
    platform_blocked: bool = False
    """The PLATFORM reports the number cannot be reached by us (user blocked the business, or a
    block-class delivery error). Unlike ``opted_out`` (the user's own STOP keyword) nothing may be
    sent while it holds, emergency referrals included (B-028 item 8)."""


@dataclass(frozen=True, slots=True)
class PartView:
    index: int
    state: PartState
    attempts: int
    next_attempt_at: float | None
    provider_message_id: str | None
    last_error: int | None


@dataclass(frozen=True, slots=True)
class OutboundView:
    outbound_id: str
    user_id: str
    parts_total: int
    parts: tuple[PartView, ...]

    @property
    def complete(self) -> bool:
        return all(p.state is PartState.ACCEPTED for p in self.parts)

    @property
    def unresolved(self) -> bool:
        return any(p.state is PartState.SENDING for p in self.parts)

    @property
    def failed(self) -> bool:
        return any(p.state is PartState.FAILED for p in self.parts)


@dataclass(frozen=True, slots=True)
class StatusApplied:
    """What applying one status event changed."""

    recorded: bool
    receipt_status: ReceiptStatus | None
    retry: tuple[str, int] | None = None  # (outbound_id, part index) re-queued for retry
    failed_permanently: tuple[str, int] | None = None


_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS consent(user_id TEXT PRIMARY KEY, opted_out INTEGER NOT NULL "
    "DEFAULT 0, proactive_opt_in INTEGER NOT NULL DEFAULT 0, confirmation_pending INTEGER NOT "
    "NULL DEFAULT 0, updated_at REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS window(user_id TEXT PRIMARY KEY, last_inbound_at REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS inbound_ids(provider_message_id TEXT PRIMARY KEY, "
    "user_id TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS outbound(outbound_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, "
    "content_sha256 TEXT NOT NULL, intent TEXT NOT NULL, parts_total INTEGER NOT NULL, "
    "created_at REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS parts(outbound_id TEXT NOT NULL, idx INTEGER NOT NULL, "
    "state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at REAL, "
    "provider_message_id TEXT, last_error INTEGER, PRIMARY KEY(outbound_id, idx))",
    "CREATE TABLE IF NOT EXISTS receipts(provider_message_id TEXT PRIMARY KEY, user_id TEXT, "
    "outbound_id TEXT, part_idx INTEGER, status TEXT NOT NULL, rank INTEGER NOT NULL, "
    "updated_at REAL NOT NULL, error_code INTEGER)",
)


class WhatsAppStateStore:
    def __init__(
        self,
        db_path: Path | str = ":memory:",
        *,
        clock: Callable[[], float] = time.time,
        max_attempts: int = 4,
        retry_codes: frozenset[int] = frozenset(),
        backoff: Callable[[int], float] | None = None,
    ) -> None:
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
        self._lock = threading.RLock()
        self._clock = clock
        self._max_attempts = max_attempts
        self._retry_codes = retry_codes
        self._backoff = backoff or (lambda attempt: 0.0)
        for ddl in _SCHEMA:
            self._conn.execute(ddl)
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(consent)")}
        if "platform_blocked" not in cols:  # databases created before B-028 item 8
            self._conn.execute(
                "ALTER TABLE consent ADD COLUMN platform_blocked INTEGER NOT NULL DEFAULT 0"
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ---- consent -------------------------------------------------------------------------

    def consent_of(self, user_id: str) -> ConsentState:
        with self._lock:
            row = self._conn.execute(
                "SELECT opted_out, proactive_opt_in, confirmation_pending, platform_blocked "
                "FROM consent WHERE user_id=?",
                (user_id,),
            ).fetchone()
        return ConsentState() if row is None else ConsentState(*(bool(v) for v in row))

    def opt_out(self, user_id: str) -> bool:
        """Persist an opt-out NOW. True if this is a NEW opt-out (one confirmation is owed)."""
        now = self._clock()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                prev = self._conn.execute(
                    "SELECT opted_out FROM consent WHERE user_id=?", (user_id,)
                ).fetchone()
                self._conn.execute(
                    "INSERT INTO consent(user_id, opted_out, proactive_opt_in, "
                    "confirmation_pending, updated_at) VALUES(?,1,0,1,?) "
                    "ON CONFLICT(user_id) DO UPDATE SET opted_out=1, proactive_opt_in=0, "
                    "confirmation_pending=CASE WHEN opted_out=1 THEN confirmation_pending "
                    "ELSE 1 END, updated_at=excluded.updated_at",
                    (user_id, now),
                )
                self._conn.execute("COMMIT")
            except sqlite3.Error:
                self._conn.execute("ROLLBACK")
                raise
        return prev is None or not prev[0]

    def resume(self, user_id: str) -> bool:
        """Clear a prior opt-out (reactive service only). True if the user WAS opted out."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE consent SET opted_out=0, confirmation_pending=0, updated_at=? "
                "WHERE user_id=? AND opted_out=1",
                (self._clock(), user_id),
            )
        return cur.rowcount == 1

    def mark_platform_blocked(self, user_id: str) -> bool:
        """Record that the platform reports this user as unreachable/blocking us. True if new."""
        with self._lock:
            prev = self._conn.execute(
                "SELECT platform_blocked FROM consent WHERE user_id=?", (user_id,)
            ).fetchone()
            self._conn.execute(
                "INSERT INTO consent(user_id, platform_blocked, updated_at) VALUES(?,1,?) "
                "ON CONFLICT(user_id) DO UPDATE SET platform_blocked=1, "
                "updated_at=excluded.updated_at",
                (user_id, self._clock()),
            )
        return prev is None or not prev[0]

    def clear_platform_block(self, user_id: str) -> bool:
        """Clear the block flag (delivery proof for this user, or an operator). True if cleared."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE consent SET platform_blocked=0, updated_at=? WHERE user_id=? "
                "AND platform_blocked=1",
                (self._clock(), user_id),
            )
        return cur.rowcount == 1

    def consume_confirmation(self, user_id: str) -> bool:
        """Atomically claim the single post-opt-out confirmation. At most once per opt-out."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE consent SET confirmation_pending=0 WHERE user_id=? AND opted_out=1 "
                "AND confirmation_pending=1",
                (user_id,),
            )
        return cur.rowcount == 1

    def set_proactive_opt_in(self, user_id: str, value: bool) -> bool:
        """Record an explicit proactive opt-in. Refused (False) while opted out."""
        with self._lock:
            self._conn.execute(
                "INSERT INTO consent(user_id, updated_at) VALUES(?,?) "
                "ON CONFLICT(user_id) DO NOTHING",
                (user_id, self._clock()),
            )
            cur = self._conn.execute(
                "UPDATE consent SET proactive_opt_in=?, updated_at=? WHERE user_id=? "
                "AND (opted_out=0 OR ?=0)",
                (int(value), self._clock(), user_id, int(value)),
            )
        return cur.rowcount == 1

    # ---- service window / inbound ids ------------------------------------------------------

    def touch_inbound(self, user_id: str, at: float) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO window(user_id, last_inbound_at) VALUES(?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET last_inbound_at="
                "MAX(last_inbound_at, excluded.last_inbound_at)",
                (user_id, at),
            )

    def window_open(self, user_id: str, now: float, window_s: float) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT last_inbound_at FROM window WHERE user_id=?", (user_id,)
            ).fetchone()
        return row is not None and 0 <= now - float(row[0]) < window_s

    def index_inbound(self, provider_message_id: str, user_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO inbound_ids(provider_message_id, user_id) VALUES(?,?)",
                (provider_message_id, user_id),
            )

    def inbound_ids_of(self, user_id: str) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT provider_message_id FROM inbound_ids WHERE user_id=?", (user_id,)
            ).fetchall()
        return [str(r[0]) for r in rows]

    # ---- outbound ------------------------------------------------------------------------

    def begin_outbound(
        self, outbound_id: str, user_id: str, content_sha256: str, intent: str, parts_total: int
    ) -> OutboundView:
        """Create (or re-open) an outbound record. Idempotent per ``outbound_id``.

        Re-opening with different content, user, or part count raises: an id can never be
        used to smuggle different text through the "already handled" path.
        """
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT user_id, content_sha256, parts_total FROM outbound WHERE outbound_id=?",
                    (outbound_id,),
                ).fetchone()
                if row is None:
                    self._conn.execute(
                        "INSERT INTO outbound(outbound_id, user_id, content_sha256, intent, "
                        "parts_total, created_at) VALUES(?,?,?,?,?,?)",
                        (outbound_id, user_id, content_sha256, intent, parts_total, self._clock()),
                    )
                    self._conn.executemany(
                        "INSERT INTO parts(outbound_id, idx, state) VALUES(?,?,?)",
                        [
                            (outbound_id, i, PartState.PENDING.value)
                            for i in range(1, parts_total + 1)
                        ],
                    )
                elif tuple(row) != (user_id, content_sha256, parts_total):
                    raise OutboundIdReuseError("outbound id reused with different content")
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
        view = self.outbound(outbound_id)
        assert view is not None  # noqa: S101 - just created
        return view

    def outbound(self, outbound_id: str) -> OutboundView | None:
        with self._lock:
            head = self._conn.execute(
                "SELECT user_id, parts_total FROM outbound WHERE outbound_id=?", (outbound_id,)
            ).fetchone()
            if head is None:
                return None
            rows = self._conn.execute(
                "SELECT idx, state, attempts, next_attempt_at, provider_message_id, last_error "
                "FROM parts WHERE outbound_id=? ORDER BY idx",
                (outbound_id,),
            ).fetchall()
        parts = tuple(
            PartView(int(r[0]), PartState(r[1]), int(r[2]), r[3], r[4], r[5]) for r in rows
        )
        return OutboundView(outbound_id, str(head[0]), int(head[1]), parts)

    def mark_part_sending(self, outbound_id: str, idx: int) -> bool:
        """PENDING -> SENDING (attempt+1). False if the part is not PENDING (never double-send)."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE parts SET state=?, attempts=attempts+1, next_attempt_at=NULL "
                "WHERE outbound_id=? AND idx=? AND state=?",
                (PartState.SENDING.value, outbound_id, idx, PartState.PENDING.value),
            )
        return cur.rowcount == 1

    def mark_part_accepted(
        self, outbound_id: str, idx: int, provider_message_id: str, user_id: str
    ) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE parts SET state=?, provider_message_id=?, next_attempt_at=NULL "
                "WHERE outbound_id=? AND idx=? AND state IN (?,?)",
                (
                    PartState.ACCEPTED.value,
                    provider_message_id,
                    outbound_id,
                    idx,
                    PartState.SENDING.value,
                    PartState.PENDING.value,
                ),
            )
            self._conn.execute(
                "INSERT OR IGNORE INTO receipts(provider_message_id, user_id, outbound_id, "
                "part_idx, status, rank, updated_at) VALUES(?,?,?,?,?,?,?)",
                (provider_message_id, user_id, outbound_id, idx, "accepted", -1, self._clock()),
            )
            # a status that raced ahead of our own bookkeeping: attach ownership now
            self._conn.execute(
                "UPDATE receipts SET user_id=COALESCE(user_id, ?), outbound_id=COALESCE("
                "outbound_id, ?), part_idx=COALESCE(part_idx, ?) WHERE provider_message_id=?",
                (user_id, outbound_id, idx, provider_message_id),
            )

    def schedule_retry(self, outbound_id: str, idx: int, error: int | None) -> PartState:
        """SENDING -> PENDING with backoff, or FAILED once attempts are exhausted."""
        with self._lock:
            row = self._conn.execute(
                "SELECT attempts FROM parts WHERE outbound_id=? AND idx=? AND state=?",
                (outbound_id, idx, PartState.SENDING.value),
            ).fetchone()
            if row is None:
                return self._part_state(outbound_id, idx)
            attempts = int(row[0])
            if attempts >= self._max_attempts:
                self._set_failed(outbound_id, idx, error)
                return PartState.FAILED
            self._conn.execute(
                "UPDATE parts SET state=?, next_attempt_at=?, last_error=? "
                "WHERE outbound_id=? AND idx=?",
                (
                    PartState.PENDING.value,
                    self._clock() + self._backoff(attempts),
                    error,
                    outbound_id,
                    idx,
                ),
            )
        return PartState.PENDING

    def mark_part_failed(self, outbound_id: str, idx: int, error: int | None) -> None:
        with self._lock:
            self._set_failed(outbound_id, idx, error)

    def _set_failed(self, outbound_id: str, idx: int, error: int | None) -> None:
        self._conn.execute(
            "UPDATE parts SET state=?, last_error=?, next_attempt_at=NULL "
            "WHERE outbound_id=? AND idx=? AND state IN (?,?,?)",
            (
                PartState.FAILED.value,
                error,
                outbound_id,
                idx,
                PartState.SENDING.value,
                PartState.PENDING.value,
                PartState.ACCEPTED.value,
            ),
        )

    def _part_state(self, outbound_id: str, idx: int) -> PartState:
        row = self._conn.execute(
            "SELECT state FROM parts WHERE outbound_id=? AND idx=?", (outbound_id, idx)
        ).fetchone()
        return PartState(row[0]) if row else PartState.FAILED

    def due_retries(self, now: float) -> list[tuple[str, int]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT outbound_id, idx FROM parts WHERE state=? AND next_attempt_at IS NOT "
                "NULL AND next_attempt_at<=? ORDER BY next_attempt_at",
                (PartState.PENDING.value, now),
            ).fetchall()
        return [(str(r[0]), int(r[1])) for r in rows]

    def unresolved_sends(self) -> list[tuple[str, int]]:
        """Parts stuck in SENDING: outcome unknown, never retried automatically."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT outbound_id, idx FROM parts WHERE state=? ORDER BY outbound_id, idx",
                (PartState.SENDING.value,),
            ).fetchall()
        return [(str(r[0]), int(r[1])) for r in rows]

    # ---- receipts ------------------------------------------------------------------------

    def receipt(self, provider_message_id: str) -> tuple[str, int | None] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT status, error_code FROM receipts WHERE provider_message_id=?",
                (provider_message_id,),
            ).fetchone()
        return None if row is None else (str(row[0]), row[1])

    def apply_status(self, ev: StatusEvent, user_id: str | None) -> StatusApplied:
        """Record a status keeping the furthest-along state (Meta: "Do not let a late webhook
        move the status back"; a late ``sent`` never replaces ``failed``). Out-of-order and
        duplicate receipts are therefore harmless. A ``failed`` status for a part whose error
        code is retryable re-queues exactly that part (bounded by ``max_attempts``)."""
        new_rank = _RANK[ev.status]
        outbound_id, idx = self._owner_from_callback(ev.callback_data)
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT status, rank, user_id, outbound_id, part_idx FROM receipts "
                    "WHERE provider_message_id=?",
                    (ev.provider_message_id,),
                ).fetchone()
                if row is not None:
                    user_id = user_id or row[2]
                    outbound_id = outbound_id or row[3]
                    idx = idx if idx is not None else row[4]
                cur_rank = -1 if row is None else int(row[1])
                cur_status = None if row is None else str(row[0])
                if ev.status is ReceiptStatus.FAILED:
                    # a failure never overrides delivered/read proof, but beats sent/accepted
                    apply = cur_rank < _RANK[ReceiptStatus.DELIVERED]
                elif cur_status == ReceiptStatus.FAILED.value:
                    # a late "sent" never replaces "failed"; delivery proof does
                    apply = new_rank >= _RANK[ReceiptStatus.DELIVERED]
                else:
                    apply = new_rank > cur_rank
                if apply:
                    self._conn.execute(
                        "INSERT INTO receipts(provider_message_id, user_id, outbound_id, "
                        "part_idx, status, rank, updated_at, error_code) VALUES(?,?,?,?,?,?,?,?) "
                        "ON CONFLICT(provider_message_id) DO UPDATE SET status=excluded.status, "
                        "rank=excluded.rank, updated_at=excluded.updated_at, "
                        "error_code=excluded.error_code, user_id=COALESCE(receipts.user_id, "
                        "excluded.user_id), outbound_id=COALESCE(receipts.outbound_id, "
                        "excluded.outbound_id), part_idx=COALESCE(receipts.part_idx, "
                        "excluded.part_idx)",
                        (
                            ev.provider_message_id,
                            user_id,
                            outbound_id,
                            idx,
                            ev.status.value,
                            new_rank,
                            self._clock(),
                            ev.error_code if ev.status is ReceiptStatus.FAILED else None,
                        ),
                    )
                retry = failed = None
                if apply and outbound_id is not None and idx is not None:
                    retry, failed = self._reconcile_part(ev, outbound_id, idx)
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
        return StatusApplied(apply, ev.status if apply else None, retry, failed)

    def _reconcile_part(
        self, ev: StatusEvent, outbound_id: str, idx: int
    ) -> tuple[tuple[str, int] | None, tuple[str, int] | None]:
        # A (non-failed) status carrying our callback data proves the API accepted a part whose
        # response we never saw (crash / timeout / 5xx): resolve it to ACCEPTED so it is never
        # resent, even if a retry had already been scheduled for it.
        if ev.status is not ReceiptStatus.FAILED:
            self._conn.execute(
                "UPDATE parts SET state=?, provider_message_id=COALESCE(provider_message_id, ?), "
                "next_attempt_at=NULL WHERE outbound_id=? AND idx=? AND state IN (?,?) "
                "AND attempts>0",
                (
                    PartState.ACCEPTED.value,
                    ev.provider_message_id,
                    outbound_id,
                    idx,
                    PartState.SENDING.value,
                    PartState.PENDING.value,
                ),
            )
            return None, None
        row = self._conn.execute(
            "SELECT state, attempts FROM parts WHERE outbound_id=? AND idx=?", (outbound_id, idx)
        ).fetchone()
        if row is None or row[0] == PartState.FAILED.value:
            return None, None
        code = ev.error_code
        if code in self._retry_codes and int(row[1]) < self._max_attempts:
            self._conn.execute(
                "UPDATE parts SET state=?, next_attempt_at=?, last_error=?, "
                "provider_message_id=NULL WHERE outbound_id=? AND idx=?",
                (
                    PartState.PENDING.value,
                    self._clock() + self._backoff(int(row[1])),
                    code,
                    outbound_id,
                    idx,
                ),
            )
            return (outbound_id, idx), None
        self._set_failed(outbound_id, idx, code)
        return None, (outbound_id, idx)

    @staticmethod
    def _owner_from_callback(cb: str | None) -> tuple[str | None, int | None]:
        if cb is None or ":" not in cb:
            return None, None
        oid, _, tail = cb.rpartition(":")
        return (oid, int(tail)) if oid and tail.isdigit() else (None, None)

    # ---- retention / erasure -------------------------------------------------------------

    def purge_older_than(self, cutoff: float) -> int:
        """Retention: drop completed/old outbound + receipt rows created before ``cutoff``."""
        with self._lock:
            olds = [
                str(r[0])
                for r in self._conn.execute(
                    "SELECT outbound_id FROM outbound WHERE created_at<?", (cutoff,)
                )
            ]
            n = 0
            for oid in olds:
                n += self._delete_outbound(oid)
            cur = self._conn.execute("DELETE FROM receipts WHERE updated_at<?", (cutoff,))
        return n + cur.rowcount

    def _delete_outbound(self, outbound_id: str) -> int:
        n = self._conn.execute("DELETE FROM parts WHERE outbound_id=?", (outbound_id,)).rowcount
        n += self._conn.execute("DELETE FROM receipts WHERE outbound_id=?", (outbound_id,)).rowcount
        n += self._conn.execute("DELETE FROM outbound WHERE outbound_id=?", (outbound_id,)).rowcount
        return n

    def erase_user(self, user_id: str) -> dict[str, int]:
        """Right-to-erasure for this module's tables. Returns rows deleted per table."""
        counts: dict[str, int] = {}
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                oids = [
                    str(r[0])
                    for r in self._conn.execute(
                        "SELECT outbound_id FROM outbound WHERE user_id=?", (user_id,)
                    )
                ]
                counts["parts"] = counts["outbound"] = 0
                for oid in oids:
                    counts["parts"] += self._conn.execute(
                        "DELETE FROM parts WHERE outbound_id=?", (oid,)
                    ).rowcount
                counts["outbound"] = self._conn.execute(
                    "DELETE FROM outbound WHERE user_id=?", (user_id,)
                ).rowcount
                counts["receipts"] = self._conn.execute(
                    "DELETE FROM receipts WHERE user_id=?", (user_id,)
                ).rowcount
                for oid in oids:
                    counts["receipts"] += self._conn.execute(
                        "DELETE FROM receipts WHERE outbound_id=?", (oid,)
                    ).rowcount
                for table in ("consent", "window", "inbound_ids"):
                    counts[table] = self._conn.execute(
                        f"DELETE FROM {table} WHERE user_id=?",  # noqa: S608 - fixed names
                        (user_id,),
                    ).rowcount
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
        return counts

    def row_count_for(self, user_id: str) -> int:
        """Test/ops helper: how many rows still reference this user."""
        with self._lock:
            total = 0
            for table in ("consent", "window", "inbound_ids", "outbound", "receipts"):
                total += int(
                    self._conn.execute(
                        f"SELECT COUNT(*) FROM {table} WHERE user_id=?",  # noqa: S608
                        (user_id,),
                    ).fetchone()[0]
                )
        return total
