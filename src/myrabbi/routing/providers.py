"""Provider specs. A provider is usable only if it is *evidenced* free.

Phase 0 ships an EMPTY allowlist: no provider has been verified free by an
architect-approved process yet (see MODEL_RESEARCH.md / BLOCKERS.md). Tests use
fixture specs. No real provider client or network call exists in Phase 0.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, HttpUrl, model_validator


class CostTier(StrEnum):
    FREE = "free"
    PAID = "paid"
    UNKNOWN = "unknown"


# Provider-specific rules for what a free model id looks like. Missing rule => no extra check.
FREE_ID_RULES: dict[str, Callable[[str], bool]] = {
    "openrouter": lambda model_id: model_id.endswith(":free"),
}


class ProviderSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider: str
    model_id: str
    tier: CostTier
    free_evidence_url: HttpUrl | None = None
    verified_on: date | None = None

    @model_validator(mode="after")
    def _free_requires_evidence(self) -> ProviderSpec:
        if self.tier == CostTier.FREE:
            if self.free_evidence_url is None or self.verified_on is None:
                raise ValueError("a FREE provider needs free_evidence_url and verified_on")
            rule = FREE_ID_RULES.get(self.provider)
            if rule is not None and not rule(self.model_id):
                raise ValueError(f"{self.provider} model id {self.model_id!r} is not a free id")
        return self

    @property
    def identity(self) -> str:
        return f"{self.provider}/{self.model_id}"


class ModelResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    cost_usd: Decimal = Decimal(0)


class ModelClient(Protocol):
    def complete(self, prompt: str) -> ModelResult: ...


class ProviderUnavailableError(Exception):
    """Transient provider failure (rate limit/outage). Router may try another FREE one."""
