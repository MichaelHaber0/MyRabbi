"""WhatsAppCostGuard: zero-spend enforcement. Refuses by default; billable categories never pass."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from myrabbi.transport.whatsapp import (
    CostRefusedError,
    MessageCategory,
    OperatingMode,
    WhatsAppCostGuard,
)
from tests.test_whatsapp_support import Clock

PROD = OperatingMode.FREE_TIER_PRODUCTION
SANDBOX = OperatingMode.TEST_SANDBOX
BILLABLE = [
    MessageCategory.MARKETING,
    MessageCategory.UTILITY,
    MessageCategory.AUTHENTICATION,
    MessageCategory.UNKNOWN,
]


def test_default_guard_refuses_everything() -> None:
    g = WhatsAppCostGuard()
    for cat in MessageCategory:
        with pytest.raises(CostRefusedError) as ei:
            g.authorize(cat)
        assert ei.value.reason == "no_mode_configured"
    assert g.counts() == {}
    g.close()


@pytest.mark.parametrize("category", BILLABLE)
@pytest.mark.parametrize("mode", [PROD, SANDBOX])
def test_billable_categories_refused_in_every_mode(
    category: MessageCategory, mode: OperatingMode
) -> None:
    g = WhatsAppCostGuard(mode=mode)
    with pytest.raises(CostRefusedError) as ei:
        g.authorize(category)
    assert ei.value.reason == "billable_category"
    assert g.counts() == {} and g.refused_counts()[category] == 1
    g.close()


def test_business_initiated_refused_in_production_allowed_only_in_sandbox() -> None:
    prod, sandbox = WhatsAppCostGuard(mode=PROD), WhatsAppCostGuard(mode=SANDBOX)
    with pytest.raises(CostRefusedError):
        prod.authorize(MessageCategory.BUSINESS_INITIATED)
    sandbox.authorize(MessageCategory.BUSINESS_INITIATED)
    prod.close()
    sandbox.close()


def test_service_replies_allowed_and_counted_by_category() -> None:
    g = WhatsAppCostGuard(mode=PROD)
    g.authorize(MessageCategory.SERVICE, 3)
    g.authorize(MessageCategory.SERVICE)
    assert g.counts() == {MessageCategory.SERVICE: 4}
    g.close()


def test_free_tier_cap_is_enforced_with_safety_margin() -> None:
    g = WhatsAppCostGuard(mode=PROD, free_service_per_month=100, safety_margin=10)
    g.authorize(MessageCategory.SERVICE, 90)
    assert g.remaining_free() == 0
    with pytest.raises(CostRefusedError) as ei:
        g.authorize(MessageCategory.SERVICE)
    assert ei.value.reason == "free_tier_exhausted"
    g.close()


def test_multipart_reservation_is_all_or_nothing() -> None:
    g = WhatsAppCostGuard(mode=PROD, free_service_per_month=10, safety_margin=1)
    g.authorize(MessageCategory.SERVICE, 7)
    with pytest.raises(CostRefusedError):
        g.authorize(MessageCategory.SERVICE, 3)  # 7+3 > 9
    assert g.counts() == {MessageCategory.SERVICE: 7}
    g.close()


def test_rolling_window_frees_capacity_after_31_days() -> None:
    clock = Clock(1_750_000_000.0)
    g = WhatsAppCostGuard(mode=PROD, free_service_per_month=10, safety_margin=0, clock=clock)
    g.authorize(MessageCategory.SERVICE, 10)
    clock.advance(30 * 86400)
    with pytest.raises(CostRefusedError):
        g.authorize(MessageCategory.SERVICE)  # still inside the rolling 31 days
    clock.advance(2 * 86400)
    g.authorize(MessageCategory.SERVICE, 10)
    g.close()


def test_counts_persist_across_restart(tmp_path: Path) -> None:
    db = tmp_path / "cost.db"
    g1 = WhatsAppCostGuard(db, mode=PROD, free_service_per_month=10, safety_margin=0)
    g1.authorize(MessageCategory.SERVICE, 10)
    g1.close()
    g2 = WhatsAppCostGuard(db, mode=PROD, free_service_per_month=10, safety_margin=0)
    with pytest.raises(CostRefusedError):
        g2.authorize(MessageCategory.SERVICE)
    g2.close()


def test_release_gives_back_only_definitely_unsent_units() -> None:
    g = WhatsAppCostGuard(mode=PROD, free_service_per_month=10, safety_margin=0)
    r = g.authorize(MessageCategory.SERVICE, 4)
    g.release(r, 3)
    assert g.counts() == {MessageCategory.SERVICE: 1}
    g.release(r, 99)  # cannot release more than was reserved
    assert g.counts() == {MessageCategory.SERVICE: 0}
    g.close()


def test_nonzero_budget_and_nonzero_estimated_cost_refused() -> None:
    from myrabbi.errors import BudgetExceededError

    with pytest.raises(BudgetExceededError):
        WhatsAppCostGuard(mode=PROD, budget_usd=Decimal("0.01"))
    g = WhatsAppCostGuard(mode=PROD)
    with pytest.raises(CostRefusedError) as ei:
        g.authorize(MessageCategory.SERVICE, est_cost_usd=Decimal("0.0053"))
    assert ei.value.reason == "budget_zero_exceeded"
    g.close()


def test_invalid_units_refused() -> None:
    g = WhatsAppCostGuard(mode=PROD)
    for units in (0, -1):
        with pytest.raises(CostRefusedError):
            g.authorize(MessageCategory.SERVICE, units)
    g.close()


def test_reported_charge_trips_persistent_kill_switch(tmp_path: Path) -> None:
    db = tmp_path / "cost.db"
    g = WhatsAppCostGuard(db, mode=PROD)
    assert g.observe_status_pricing(billable=True, pricing_type="regular", category="marketing")
    assert g.tripped
    with pytest.raises(CostRefusedError) as ei:
        g.authorize(MessageCategory.SERVICE)
    assert ei.value.reason == "kill_switch"
    g.close()
    g2 = WhatsAppCostGuard(db, mode=PROD)  # survives restart
    assert g2.tripped
    g2.clear_kill_switch_by_human()
    g2.authorize(MessageCategory.SERVICE)
    g2.close()


@pytest.mark.parametrize(
    ("billable", "ptype", "trips"),
    [
        (False, "free_customer_service", False),
        (False, "free_entry_point", False),
        (None, None, False),
        (True, None, True),
        (None, "regular", True),
        (False, "regular", True),
    ],
)
def test_pricing_observation_matrix(billable: bool | None, ptype: str | None, trips: bool) -> None:
    g = WhatsAppCostGuard(mode=PROD)
    assert (
        g.observe_status_pricing(billable=billable, pricing_type=ptype, category="service") is trips
    )
    g.close()
