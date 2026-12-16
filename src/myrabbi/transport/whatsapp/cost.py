"""Zero-spend enforcement for WhatsApp sending (project budget: $0, see COST_POLICY.md).

Design:
* The guard REFUSES by default. Constructed without a mode it allows nothing.
* Only ``service`` replies (free-form text inside the customer service window) can ever be
  free, and only up to the free tier: the repo research (docs/research/WHATSAPP_PHASE1.md s.3,
  from Meta's public pricing page) records 1,000 free service messages per business phone
  number per month, no rollover, and billing from the 1,001st. The cap is applied over a
  ROLLING 31 DAYS (stricter than any calendar month in any timezone, because Meta's month
  boundary is UNVERIFIED) minus a safety margin. Every message PART counts as one message.
* Business-initiated (template), marketing, utility, authentication and unknown categories are
  billable; they are refused in production and only the ``test-sandbox`` mode (Meta test
  number, allow-listed recipients, documented as needing no payment method) may use
  business-initiated templates.
* A status webhook that reports a charge (``pricing.billable`` true or ``pricing.type`` ==
  ``regular``) trips a PERSISTENT kill switch: all further sends are refused until a human
  clears it. This mirrors ``routing.cost.WhatsAppCostGuard`` (any reported charge halts everything).
* Counters persist (SQLite) so a restart cannot reset the free-tier count. No user ids here.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from myrabbi.errors import BudgetExceededError
from myrabbi.transport.whatsapp.config import OperatingMode
from myrabbi.transport.whatsapp.errors import CostRefusedError

ROLLING_DAYS = 31


class MessageCategory(StrEnum):
    SERVICE = "service"  # free-form reply inside the 24h customer service window
    BUSINESS_INITIATED = "business-initiated"  # template message outside any window
    MARKETING = "marketing"
    UTILITY = "utility"
    AUTHENTICATION = "authentication"
    UNKNOWN = "unknown"


_FREE_BY_MODE: dict[OperatingMode, frozenset[MessageCategory]] = {
    OperatingMode.FREE_TIER_PRODUCTION: frozenset({MessageCategory.SERVICE}),
    OperatingMode.TEST_SANDBOX: frozenset(
        {MessageCategory.SERVICE, MessageCategory.BUSINESS_INITIATED}
    ),
}


@dataclass(frozen=True, slots=True)
class Reservation:
    day: str
    category: MessageCategory
    units: int


class WhatsAppCostGuard:
    def __init__(
        self,
        db_path: Path | str = ":memory:",
        *,
        mode: OperatingMode | None = None,
        budget_usd: Decimal = Decimal(0),
        free_service_per_month: int = 1000,
        safety_margin: int = 50,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if budget_usd != 0:
            raise BudgetExceededError("project budget is $0; a non-zero budget is not permitted")
        if not 0 <= safety_margin < free_service_per_month:
            raise ValueError("safety_margin must be within 0..free_service_per_month-1")
        self._mode = mode
        self._cap = free_service_per_month - safety_margin
        self._clock = clock
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS cost_counts(day TEXT NOT NULL, category TEXT NOT NULL, "
            "n INTEGER NOT NULL, PRIMARY KEY(day, category))"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS cost_refused(category TEXT PRIMARY KEY, n INTEGER NOT NULL)"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS cost_kill(id INTEGER PRIMARY KEY CHECK(id=1), "
            "at REAL NOT NULL, reason TEXT NOT NULL)"
        )

    # ---- inspection ------------------------------------------------------------------------

    @property
    def tripped(self) -> bool:
        with self._lock:
            return self._conn.execute("SELECT 1 FROM cost_kill").fetchone() is not None

    def is_free(self, category: MessageCategory) -> bool:
        return self._mode is not None and category in _FREE_BY_MODE[self._mode]

    def counts(self) -> dict[MessageCategory, int]:
        """Allowed outbound counted per category over the rolling window."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT category, SUM(n) FROM cost_counts WHERE day>=? GROUP BY category",
                (self._since(),),
            ).fetchall()
        return {MessageCategory(r[0]): int(r[1]) for r in rows}

    def refused_counts(self) -> dict[MessageCategory, int]:
        with self._lock:
            rows = self._conn.execute("SELECT category, n FROM cost_refused").fetchall()
        return {MessageCategory(r[0]): int(r[1]) for r in rows}

    def remaining_free(self) -> int:
        used = sum(
            n
            for c, n in self.counts().items()
            if c in (MessageCategory.SERVICE, MessageCategory.BUSINESS_INITIATED)
        )
        return max(0, self._cap - used)

    # ---- decisions -------------------------------------------------------------------------

    def authorize(
        self,
        category: MessageCategory,
        units: int = 1,
        *,
        est_cost_usd: Decimal = Decimal(0),
    ) -> Reservation:
        """Reserve ``units`` messages or raise :class:`CostRefusedError`. Fails closed."""
        if units < 1:
            raise CostRefusedError("invalid_units")
        with self._lock:
            try:
                if self.tripped:
                    raise CostRefusedError("kill_switch")
                if est_cost_usd != 0:
                    raise CostRefusedError("budget_zero_exceeded")
                if self._mode is None:
                    raise CostRefusedError("no_mode_configured")
                if not self.is_free(category):
                    raise CostRefusedError("billable_category")
                if units > self.remaining_free():
                    raise CostRefusedError("free_tier_exhausted")
            except CostRefusedError:
                self._conn.execute(
                    "INSERT INTO cost_refused(category, n) VALUES(?,1) "
                    "ON CONFLICT(category) DO UPDATE SET n=n+1",
                    (category.value,),
                )
                raise
            day = self._today()
            self._conn.execute(
                "INSERT INTO cost_counts(day, category, n) VALUES(?,?,?) "
                "ON CONFLICT(day, category) DO UPDATE SET n=n+excluded.n",
                (day, category.value, units),
            )
        return Reservation(day, category, units)

    def release(self, reservation: Reservation, units: int) -> None:
        """Give back ``units`` of a reservation for sends that DEFINITELY did not happen
        (rejected before processing). Ambiguous outcomes must NOT be released."""
        n = max(0, min(units, reservation.units))
        with self._lock:
            self._conn.execute(
                "UPDATE cost_counts SET n=MAX(0, n-?) WHERE day=? AND category=?",
                (n, reservation.day, reservation.category.value),
            )

    def observe_status_pricing(
        self, *, billable: bool | None, pricing_type: str | None, category: str | None
    ) -> bool:
        """Feed a status webhook's pricing block. Returns True if it tripped the kill switch."""
        charged = billable is True or pricing_type == "regular"
        if charged:
            self.trip(f"charge_reported:{(category or 'unknown')[:32]}")
        return charged

    def trip(self, reason: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO cost_kill(id, at, reason) VALUES(1, ?, ?)",
                (self._clock(), reason[:64]),
            )

    def clear_kill_switch_by_human(self) -> None:
        """Operator action (never called by the adapter itself)."""
        with self._lock:
            self._conn.execute("DELETE FROM cost_kill")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ---- helpers ---------------------------------------------------------------------------

    def _today(self) -> str:
        return datetime.fromtimestamp(self._clock(), UTC).strftime("%Y-%m-%d")

    def _since(self) -> str:
        d = datetime.fromtimestamp(self._clock(), UTC) - timedelta(days=ROLLING_DAYS - 1)
        return d.strftime("%Y-%m-%d")
