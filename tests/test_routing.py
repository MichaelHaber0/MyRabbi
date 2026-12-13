"""Unauthorized paid-provider activation must be impossible; no silent paid fallback."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from myrabbi.audit import AuditLog
from myrabbi.errors import (
    BudgetExceededError,
    NoFreeProviderAvailableError,
    PaidProviderBlockedError,
)
from myrabbi.routing import CostGuard, CostTier, ModelResult, ModelRouter, ProviderSpec
from myrabbi.routing.providers import ProviderUnavailableError

EVIDENCE = "https://example.invalid/pricing"


def free(provider: str = "fakeprov", model: str = "m1") -> ProviderSpec:
    return ProviderSpec(
        provider=provider,
        model_id=model,
        tier=CostTier.FREE,
        free_evidence_url=EVIDENCE,
        verified_on=date(2026, 12, 1),
    )


class Fake:
    def __init__(self, cost: str = "0", fail: bool = False) -> None:
        self.cost, self.fail, self.calls = Decimal(cost), fail, 0

    def complete(self, prompt: str) -> ModelResult:
        self.calls += 1
        if self.fail:
            raise ProviderUnavailableError
        return ModelResult(text="ok", cost_usd=self.cost)


@pytest.mark.parametrize("tier", [CostTier.PAID, CostTier.UNKNOWN])
def test_paid_or_unknown_provider_cannot_be_activated(tier: CostTier) -> None:
    spec = ProviderSpec(provider="p", model_id="m", tier=tier)
    client = Fake()
    with pytest.raises(PaidProviderBlockedError):
        ModelRouter([spec], {spec.identity: client}, CostGuard())
    assert client.calls == 0


def test_free_claim_without_evidence_is_invalid() -> None:
    with pytest.raises(ValidationError):
        ProviderSpec(provider="p", model_id="m", tier=CostTier.FREE)


def test_openrouter_free_requires_free_suffix() -> None:
    with pytest.raises(ValidationError):
        free("openrouter", "vendor/model")  # paid variant id
    assert free("openrouter", "vendor/model:free").identity == "openrouter/vendor/model:free"


def test_spec_without_registered_client_is_refused() -> None:
    with pytest.raises(PaidProviderBlockedError):
        ModelRouter([free()], {}, CostGuard())


def test_empty_allowlist_means_abstain_not_guess() -> None:
    router = ModelRouter([], {}, CostGuard())
    with pytest.raises(NoFreeProviderAvailableError):
        router.complete("q")


def test_falls_back_only_to_another_verified_free_provider() -> None:
    a, b = free(model="a"), free(model="b")
    ca, cb = Fake(fail=True), Fake()
    router = ModelRouter([a, b], {a.identity: ca, b.identity: cb}, CostGuard())
    spec, res = router.complete("q")
    assert spec == b and res.text == "ok" and ca.calls == 1 and cb.calls == 1


def test_all_free_providers_down_fails_closed_never_reaching_paid() -> None:
    a = free(model="a")
    ca = Fake(fail=True)
    paid_client = Fake()  # registered nowhere reachable: router only knows `a`
    router = ModelRouter([a], {a.identity: ca, "paid/x": paid_client}, CostGuard())
    with pytest.raises(NoFreeProviderAvailableError):
        router.complete("q")
    assert paid_client.calls == 0


def test_free_provider_that_reports_a_charge_trips_the_kill_switch() -> None:
    a = free()
    guard = CostGuard()
    router = ModelRouter([a], {a.identity: Fake(cost="0.0001")}, guard)
    with pytest.raises(BudgetExceededError):
        router.complete("q")
    assert guard.tripped
    # permanently halted afterwards, even for a now-free response
    with pytest.raises(BudgetExceededError):
        router.complete("q")


def test_negative_cost_is_treated_as_accounting_fault() -> None:
    guard = CostGuard()
    with pytest.raises(BudgetExceededError):
        guard.record(Decimal("-1"))
    assert guard.tripped


@pytest.mark.parametrize("budget", ["1", "0.01"])
def test_nonzero_budget_cannot_be_constructed(budget: str) -> None:
    with pytest.raises(BudgetExceededError):
        CostGuard(Decimal(budget))


def test_inference_is_audited_without_prompt_text(audit: AuditLog) -> None:
    a = free()
    router = ModelRouter([a], {a.identity: Fake()}, CostGuard(), audit)
    router.complete("SECRET USER QUESTION")
    assert "SECRET USER QUESTION" not in audit.path.read_text(encoding="utf-8")
    assert audit.verify() == 1
