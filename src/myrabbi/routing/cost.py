"""Cost enforcement. The budget is $0; any positive cost trips a permanent kill switch."""

from __future__ import annotations

from decimal import Decimal

from myrabbi.errors import BudgetExceededError


class CostGuard:
    def __init__(self, budget_usd: Decimal = Decimal(0)) -> None:
        if budget_usd != 0:
            raise BudgetExceededError("project budget is $0; a non-zero budget is not permitted")
        self._tripped = False
        self._spent = Decimal(0)

    @property
    def tripped(self) -> bool:
        return self._tripped

    @property
    def spent_usd(self) -> Decimal:
        return self._spent

    def assert_open(self) -> None:
        if self._tripped:
            raise BudgetExceededError("cost kill switch is tripped; all inference is halted")

    def record(self, cost_usd: Decimal) -> None:
        if cost_usd < 0:
            self._tripped = True
            raise BudgetExceededError("negative cost reported; treating as accounting fault")
        if cost_usd > 0:
            self._spent += cost_usd
            self._tripped = True
            raise BudgetExceededError(f"non-zero spend recorded (${cost_usd}); halting")
