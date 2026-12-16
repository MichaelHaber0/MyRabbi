"""Resource limits of the research agent.

A frozen :class:`ResearchBudget` states the limits; a :class:`BudgetMeter` enforces them with an
INJECTABLE clock (tests drive time by hand). Exceeding a limit is never an exception: the meter
refuses the next unit of work, remembers WHICH limit was hit, and the agent stops cleanly with an
incomplete dossier and a recorded gap.

Semantics (each is tested):

* ``max_rounds``    follow-up rounds AFTER the initial retrieval pass (0 = initial pass only).
* ``max_queries``   search calls to the natural-language retriever, all passes included.
* ``max_passages``  distinct passages (ref + edition) admitted into the dossier pool.
* ``max_seconds``   wall time since the meter was created, read from the injected clock.
* ``max_chars``     characters of source text read (passages and neighbouring segments). A segment
                    that would push the total above the limit is NOT admitted, so the admitted
                    total never exceeds the limit.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

Clock = Callable[[], float]


class Limit(StrEnum):
    ROUNDS = "rounds"
    QUERIES = "queries"
    PASSAGES = "passages"
    SECONDS = "seconds"
    CHARS = "chars"


class ResearchBudget(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_rounds: int = Field(default=3, ge=0, le=20)
    max_queries: int = Field(default=24, ge=1, le=500)
    max_passages: int = Field(default=12, ge=1, le=200)
    max_seconds: float = Field(default=20.0, gt=0.0, le=600.0)
    max_chars: int = Field(default=60_000, ge=1, le=5_000_000)


class BudgetUsage(BaseModel):
    """What was actually consumed (counts only)."""

    model_config = ConfigDict(frozen=True)

    rounds: int = 0
    queries: int = 0
    passages: int = 0
    seconds: float = 0.0
    chars: int = 0
    limit_hit: Limit | None = None  # the FIRST limit that stopped work, if any
    limits_hit: tuple[Limit, ...] = ()


class BudgetMeter:
    """Mutable counters for ONE run. Not shared between runs."""

    def __init__(
        self,
        budget: ResearchBudget,
        clock: Clock = time.monotonic,
        *,
        reserved_queries: int = 0,
    ) -> None:
        self.budget = budget
        self._clock = clock
        self._t0 = clock()
        self.rounds = 0
        self.queries = 0
        self.passages = 0
        self.chars = 0
        # Queries kept back for the contradictory-evidence pass; never the whole budget.
        self._reserve = max(0, min(reserved_queries, budget.max_queries - 1))
        self._hit: list[Limit] = []

    # ---- time ------------------------------------------------------------------------------

    def elapsed(self) -> float:
        return max(0.0, self._clock() - self._t0)

    def time_ok(self) -> bool:
        """Reads the clock once. False (and SECONDS recorded) once the allowance is used up."""
        if self.elapsed() >= self.budget.max_seconds:
            self._note(Limit.SECONDS)
            return False
        return True

    # ---- charges ---------------------------------------------------------------------------

    def charge_query(self, *, reserved: bool = False) -> bool:
        if not self.time_ok():
            return False
        cap = self.budget.max_queries if reserved else self.budget.max_queries - self._reserve
        if self.queries >= cap:
            self._note(Limit.QUERIES)
            return False
        self.queries += 1
        return True

    def charge_round(self) -> bool:
        if self.rounds >= self.budget.max_rounds:
            self._note(Limit.ROUNDS)
            return False
        self.rounds += 1
        return True

    def admit(self, n_chars: int) -> bool:
        """Atomically admit one passage of ``n_chars`` characters (both limits or neither)."""
        if self.passages >= self.budget.max_passages:
            self._note(Limit.PASSAGES)
            return False
        if self.chars + n_chars > self.budget.max_chars:
            self._note(Limit.CHARS)
            return False
        self.passages += 1
        self.chars += n_chars
        return True

    def charge_chars(self, n_chars: int) -> bool:
        """Charge text read that is not itself a passage (neighbouring segments)."""
        if self.chars + n_chars > self.budget.max_chars:
            self._note(Limit.CHARS)
            return False
        self.chars += n_chars
        return True

    # ---- state -----------------------------------------------------------------------------

    @property
    def limit_hit(self) -> Limit | None:
        return self._hit[0] if self._hit else None

    def hit(self, *limits: Limit) -> bool:
        """True if any of ``limits`` has been hit during this run."""
        return any(lim in self._hit for lim in limits)

    def usage(self) -> BudgetUsage:
        return BudgetUsage(
            rounds=self.rounds,
            queries=self.queries,
            passages=self.passages,
            seconds=round(self.elapsed(), 3),
            chars=self.chars,
            limit_hit=self.limit_hit,
            limits_hit=tuple(self._hit),
        )

    def _note(self, limit: Limit) -> None:
        if limit not in self._hit:
            self._hit.append(limit)
