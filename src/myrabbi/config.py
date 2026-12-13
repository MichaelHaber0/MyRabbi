"""Environment-driven configuration. Fails closed: missing/invalid values raise.

Secrets are wrapped in :class:`pydantic.SecretStr` so they never appear in ``repr``/logs.
Nothing here ever has a "helpful" default for a security-relevant value.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, SecretStr

from myrabbi.errors import ConfigError

ENV_ENVIRONMENT = "MYRABBI_ENV"
ENV_DATA_DIR = "MYRABBI_DATA_DIR"
ENV_USER_ID_PEPPER = "MYRABBI_USER_ID_PEPPER"
ENV_BUDGET_USD = "MYRABBI_BUDGET_USD"
ENV_TRANSPORT = "MYRABBI_TRANSPORT"

REQUIRED_ENV_VARS: tuple[str, ...] = (
    ENV_ENVIRONMENT,
    ENV_DATA_DIR,
    ENV_USER_ID_PEPPER,
    ENV_BUDGET_USD,
    ENV_TRANSPORT,
)

MIN_PEPPER_LENGTH = 32


class Environment(StrEnum):
    DEV = "dev"
    TEST = "test"
    PROD = "prod"


class TransportKind(StrEnum):
    MOCK = "mock"
    # Real transports are intentionally absent in Phase 0 (see BLOCKERS.md).


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    environment: Environment
    data_dir: Path
    user_id_pepper: SecretStr
    budget_usd: Decimal
    transport: TransportKind

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        source = os.environ if env is None else env
        missing = [name for name in REQUIRED_ENV_VARS if not source.get(name, "").strip()]
        if missing:
            # Names only, never values.
            raise ConfigError(f"missing required environment variables: {', '.join(missing)}")

        try:
            environment = Environment(source[ENV_ENVIRONMENT].strip())
        except ValueError as exc:
            raise ConfigError(f"{ENV_ENVIRONMENT} must be one of dev|test|prod") from exc

        try:
            transport = TransportKind(source[ENV_TRANSPORT].strip())
        except ValueError as exc:
            raise ConfigError(
                f"{ENV_TRANSPORT} must be one of: {', '.join(t.value for t in TransportKind)}"
            ) from exc

        try:
            budget = Decimal(source[ENV_BUDGET_USD].strip())
        except InvalidOperation as exc:
            raise ConfigError(f"{ENV_BUDGET_USD} must be a decimal number") from exc
        if budget != 0:
            raise ConfigError(f"{ENV_BUDGET_USD} must be exactly 0 (project budget is $0)")

        pepper = source[ENV_USER_ID_PEPPER].strip()
        if len(pepper) < MIN_PEPPER_LENGTH:
            raise ConfigError(f"{ENV_USER_ID_PEPPER} must be at least {MIN_PEPPER_LENGTH} chars")

        return cls(
            environment=environment,
            data_dir=Path(source[ENV_DATA_DIR].strip()),
            user_id_pepper=SecretStr(pepper),
            budget_usd=budget,
            transport=transport,
        )
