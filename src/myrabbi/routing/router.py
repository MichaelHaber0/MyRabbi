"""Model router: allowlist-only, free-only, fail closed, never silently falls back to paid."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from myrabbi.audit import AuditEvent, AuditLog
from myrabbi.errors import NoFreeProviderAvailableError, PaidProviderBlockedError
from myrabbi.routing.cost import CostGuard
from myrabbi.routing.providers import (
    CostTier,
    ModelClient,
    ModelResult,
    ProviderSpec,
    ProviderUnavailableError,
)


class ModelRouter:
    def __init__(
        self,
        specs: Iterable[ProviderSpec],
        clients: Mapping[str, ModelClient],
        cost_guard: CostGuard,
        audit: AuditLog | None = None,
    ) -> None:
        self._specs: list[ProviderSpec] = []
        for spec in specs:
            if spec.tier != CostTier.FREE:
                # Activation of a paid/unknown provider is a hard error, not a skip.
                raise PaidProviderBlockedError(
                    f"provider {spec.identity} is tier={spec.tier.value}; only verified-free "
                    "providers can be activated"
                )
            if spec.identity not in clients:
                raise PaidProviderBlockedError(f"no client registered for {spec.identity}")
            self._specs.append(spec)
        self._clients = dict(clients)
        self._cost = cost_guard
        self._audit = audit

    def complete(self, prompt: str) -> tuple[ProviderSpec, ModelResult]:
        """Try verified-free providers in order. Never anything else.

        Raises NoFreeProviderAvailableError if none can serve (caller must abstain).
        """
        self._cost.assert_open()
        for spec in self._specs:
            client = self._clients[spec.identity]
            try:
                result = client.complete(prompt)
            except ProviderUnavailableError:
                self._log("provider_unavailable", spec, "skipped")
                continue
            # A free provider that reports a charge trips the kill switch (raises).
            self._cost.record(result.cost_usd)
            self._log("inference", spec, "ok")
            return spec, result
        raise NoFreeProviderAvailableError("no verified-free provider could serve the request")

    def _log(self, kind: str, spec: ProviderSpec, outcome: str) -> None:
        if self._audit is not None:
            self._audit.append(
                AuditEvent(
                    kind=kind,
                    rule_ids=("C13",),
                    outcome=outcome,
                    detail={"provider": spec.identity},
                )
            )
