"""Adapter configuration with fail-closed startup validation.

Nothing here has a "helpful" default for a security-relevant value. Secrets are
``SecretStr`` and never appear in ``repr``. Error messages name the offending FIELD only.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from pydantic import SecretStr

from myrabbi.errors import ConfigError

ENV_MODE = "MYRABBI_WA_MODE"
ENV_APP_SECRET = "MYRABBI_WA_APP_SECRET"  # noqa: S105 - env var NAME, not a secret
ENV_VERIFY_TOKEN = "MYRABBI_WA_VERIFY_TOKEN"  # noqa: S105
ENV_ACCESS_TOKEN = "MYRABBI_WA_ACCESS_TOKEN"  # noqa: S105
ENV_PHONE_NUMBER_ID = "MYRABBI_WA_PHONE_NUMBER_ID"
ENV_TEST_ALLOWLIST = "MYRABBI_WA_TEST_ALLOWLIST"
ENV_FOUNDER_APPROVAL = "MYRABBI_WA_FOUNDER_APPROVAL_REF"
ENV_BUDGET_USD = "MYRABBI_BUDGET_USD"

MIN_APP_SECRET_LEN = 16
MIN_VERIFY_TOKEN_LEN = 8
WEBHOOK_MAX_BYTES = 3 * 1024 * 1024  # Meta: "Webhook payloads can be up to 3 MB" (public docs)
WEBHOOK_MAX_EVENTS = 1000  # Meta: batches of "a maximum of 1000 updates" (public docs)
SEVEN_DAYS_S = 7 * 24 * 3600  # Meta retries undelivered webhooks "for up to 7 days"

_HEX64 = re.compile(r"[0-9a-f]{64}")
_DIGITS = re.compile(r"[0-9]{5,24}")
_VERSION = re.compile(r"v[0-9]{1,3}\.[0-9]{1,2}")


class OperatingMode(StrEnum):
    """The only two modes that can ever be free. There is deliberately no billable mode."""

    TEST_SANDBOX = "test-sandbox"  # Meta test number, allow-listed recipients only
    FREE_TIER_PRODUCTION = "free-tier-production"  # real number; service replies in free tier only


@dataclass(frozen=True, slots=True)
class WhatsAppConfig:
    mode: OperatingMode
    app_secret: SecretStr = field(repr=False)
    verify_token: SecretStr = field(repr=False)
    access_token: SecretStr = field(repr=False)
    phone_number_id: str
    # Hashed user ids (64 hex, see privacy/ids.py) allowed to receive messages in TEST_SANDBOX.
    test_allowlist: frozenset[str] = frozenset()
    # Reference to the recorded founder approval for live use; required in production mode.
    founder_approval_ref: str | None = None
    budget_usd: Decimal = Decimal(0)
    allow_billable: bool = False
    api_base_url: str = "https://graph.facebook.com"
    api_version: str = "v27.0"
    max_body_bytes: int = WEBHOOK_MAX_BYTES
    max_events_per_payload: int = WEBHOOK_MAX_EVENTS
    max_inbound_text_chars: int = 4096  # must not exceed InboundMessage.text max (8000)
    max_inbound_age_s: float = SEVEN_DAYS_S + 3600
    max_future_skew_s: float = 300.0
    window_s: float = 24 * 3600  # customer service window (repo research: WHATSAPP_PHASE1 s.3)
    request_timeout_s: float = 10.0

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        """Raise :class:`ConfigError` unless this configuration is safe to start with."""
        if not isinstance(self.mode, OperatingMode):
            raise ConfigError("mode is not a known operating mode")
        if len(self.app_secret.get_secret_value().strip()) < MIN_APP_SECRET_LEN:
            raise ConfigError("app_secret missing or too short")
        if len(self.verify_token.get_secret_value().strip()) < MIN_VERIFY_TOKEN_LEN:
            raise ConfigError("verify_token missing or too short")
        if self.app_secret.get_secret_value() == self.verify_token.get_secret_value():
            raise ConfigError("app_secret and verify_token must differ")
        if not self.access_token.get_secret_value().strip():
            raise ConfigError("access_token missing")
        if not _DIGITS.fullmatch(self.phone_number_id):
            raise ConfigError("phone_number_id must be a numeric id")
        if self.budget_usd != 0:
            raise ConfigError("budget_usd must be exactly 0 (project budget is $0)")
        if self.allow_billable:
            raise ConfigError("allow_billable must be false: billable sending is not permitted")
        if not self.api_base_url.startswith("https://") or self.api_base_url.endswith("/"):
            raise ConfigError("api_base_url must be https without trailing slash")
        if not _VERSION.fullmatch(self.api_version):
            raise ConfigError("api_version malformed")
        if not 1 <= self.max_inbound_text_chars <= 8000:
            raise ConfigError("max_inbound_text_chars must be within 1..8000")
        if not 1 <= self.max_body_bytes <= 16 * 1024 * 1024:
            raise ConfigError("max_body_bytes out of range")
        if not 1 <= self.max_events_per_payload <= 10_000:
            raise ConfigError("max_events_per_payload out of range")
        if self.max_inbound_age_s <= 0 or self.max_future_skew_s < 0 or self.window_s <= 0:
            raise ConfigError("time limits must be positive")
        for uid in self.test_allowlist:
            if not _HEX64.fullmatch(uid):
                raise ConfigError("test_allowlist entries must be hashed user ids")
        if self.mode is OperatingMode.TEST_SANDBOX:
            if not self.test_allowlist:
                raise ConfigError("test-sandbox mode requires a non-empty test_allowlist")
            if self.founder_approval_ref:
                raise ConfigError("founder_approval_ref is inconsistent with test-sandbox mode")
        else:  # FREE_TIER_PRODUCTION
            if self.test_allowlist:
                raise ConfigError("test_allowlist is inconsistent with production mode")
            if not (self.founder_approval_ref or "").strip():
                raise ConfigError("production mode requires founder_approval_ref")

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> WhatsAppConfig:
        """Build from an explicit mapping (never reads ``os.environ`` implicitly)."""
        required = (ENV_MODE, ENV_APP_SECRET, ENV_VERIFY_TOKEN, ENV_ACCESS_TOKEN)
        missing = [n for n in (*required, ENV_PHONE_NUMBER_ID, ENV_BUDGET_USD) if not env.get(n)]
        if missing:
            raise ConfigError(f"missing required environment variables: {', '.join(missing)}")
        try:
            mode = OperatingMode(env[ENV_MODE].strip())
        except ValueError:
            raise ConfigError(f"{ENV_MODE} must be test-sandbox or free-tier-production") from None
        try:
            budget = Decimal(env[ENV_BUDGET_USD].strip())
        except InvalidOperation:
            raise ConfigError(f"{ENV_BUDGET_USD} is not a number") from None
        allow = frozenset(
            p.strip() for p in env.get(ENV_TEST_ALLOWLIST, "").split(",") if p.strip()
        )
        return cls(
            mode=mode,
            app_secret=SecretStr(env[ENV_APP_SECRET]),
            verify_token=SecretStr(env[ENV_VERIFY_TOKEN]),
            access_token=SecretStr(env[ENV_ACCESS_TOKEN]),
            phone_number_id=env[ENV_PHONE_NUMBER_ID].strip(),
            test_allowlist=allow,
            founder_approval_ref=env.get(ENV_FOUNDER_APPROVAL) or None,
            budget_usd=budget,
        )
