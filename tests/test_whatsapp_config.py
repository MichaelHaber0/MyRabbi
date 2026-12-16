"""Start-up validation: refuse to start unsafe or inconsistent configurations."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from pydantic import SecretStr

from myrabbi.errors import ConfigError
from myrabbi.transport.whatsapp import (
    HttpClientNotConfiguredError,
    HttpRequest,
    NullHttpClient,
    OperatingMode,
    WhatsAppConfig,
    WhatsAppCostGuard,
)
from myrabbi.transport.whatsapp.config import (
    ENV_ACCESS_TOKEN,
    ENV_APP_SECRET,
    ENV_BUDGET_USD,
    ENV_FOUNDER_APPROVAL,
    ENV_MODE,
    ENV_PHONE_NUMBER_ID,
    ENV_TEST_ALLOWLIST,
    ENV_VERIFY_TOKEN,
)
from tests.test_whatsapp_support import (
    ACCESS_TOKEN_VALUE,
    APP_SECRET_VALUE,
    PHONE_NUMBER_ID,
    VERIFY_TOKEN_VALUE,
    make_config,
)

HEX = "ab" * 32
SANDBOX: dict[str, Any] = {"mode": OperatingMode.TEST_SANDBOX, "allowlist": frozenset({HEX})}


def test_valid_production_and_sandbox_configs() -> None:
    assert make_config().mode is OperatingMode.FREE_TIER_PRODUCTION
    assert make_config(**SANDBOX).mode is OperatingMode.TEST_SANDBOX


@pytest.mark.parametrize(
    ("override", "fragment"),
    [
        ({"app_secret": SecretStr("")}, "app_secret"),
        ({"app_secret": SecretStr("short")}, "app_secret"),
        ({"verify_token": SecretStr("")}, "verify_token"),
        ({"verify_token": SecretStr("abc")}, "verify_token"),
        ({"verify_token": SecretStr(APP_SECRET_VALUE)}, "must differ"),
        ({"access_token": SecretStr("  ")}, "access_token"),
        ({"phone_number_id": "not-numeric"}, "phone_number_id"),
        ({"budget_usd": Decimal("0.01")}, "budget_usd"),
        ({"allow_billable": True}, "allow_billable"),
        ({"api_base_url": "http://graph.facebook.com"}, "api_base_url"),
        ({"api_base_url": "https://graph.facebook.com/"}, "api_base_url"),
        ({"api_version": "latest"}, "api_version"),
        ({"max_inbound_text_chars": 9000}, "max_inbound_text_chars"),
        ({"max_body_bytes": 0}, "max_body_bytes"),
    ],
)
def test_invalid_values_refuse_to_start(override: dict[str, Any], fragment: str) -> None:
    with pytest.raises(ConfigError, match=fragment):
        make_config(**override)


def test_production_requires_founder_approval_and_forbids_allowlist() -> None:
    with pytest.raises(ConfigError, match="founder_approval_ref"):
        make_config(founder_approval_ref=None)
    with pytest.raises(ConfigError, match="founder_approval_ref"):
        make_config(founder_approval_ref="  ")
    with pytest.raises(ConfigError, match="inconsistent"):
        make_config(allowlist=frozenset({HEX}))


def test_sandbox_requires_allowlist_and_forbids_approval_ref() -> None:
    with pytest.raises(ConfigError, match="allowlist"):
        make_config(OperatingMode.TEST_SANDBOX)
    with pytest.raises(ConfigError, match="inconsistent"):
        make_config(
            OperatingMode.TEST_SANDBOX, allowlist=frozenset({HEX}), founder_approval_ref="x"
        )
    with pytest.raises(ConfigError, match="hashed user ids"):
        make_config(OperatingMode.TEST_SANDBOX, allowlist=frozenset({"+16505551234"}))


def test_repr_never_shows_secrets() -> None:
    text = repr(make_config())
    for secret in (APP_SECRET_VALUE, VERIFY_TOKEN_VALUE, ACCESS_TOKEN_VALUE):
        assert secret not in text


def _env(**kw: str) -> dict[str, str]:
    base = {
        ENV_MODE: "free-tier-production",
        ENV_APP_SECRET: APP_SECRET_VALUE,
        ENV_VERIFY_TOKEN: VERIFY_TOKEN_VALUE,
        ENV_ACCESS_TOKEN: ACCESS_TOKEN_VALUE,
        ENV_PHONE_NUMBER_ID: PHONE_NUMBER_ID,
        ENV_BUDGET_USD: "0",
        ENV_FOUNDER_APPROVAL: "SYNTHETIC-REF",
    }
    base.update(kw)
    return {k: v for k, v in base.items() if v != "<unset>"}


def test_from_env_happy_path() -> None:
    cfg = WhatsAppConfig.from_env(_env())
    assert cfg.mode is OperatingMode.FREE_TIER_PRODUCTION and cfg.budget_usd == 0
    sandbox = WhatsAppConfig.from_env(
        _env(
            **{
                ENV_MODE: "test-sandbox",
                ENV_TEST_ALLOWLIST: f"{HEX}, {'cd' * 32}",
                ENV_FOUNDER_APPROVAL: "<unset>",
            }
        )
    )
    assert len(sandbox.test_allowlist) == 2


@pytest.mark.parametrize(
    "var",
    [
        ENV_MODE,
        ENV_APP_SECRET,
        ENV_VERIFY_TOKEN,
        ENV_ACCESS_TOKEN,
        ENV_PHONE_NUMBER_ID,
        ENV_BUDGET_USD,
    ],
)
def test_from_env_refuses_missing_variable_and_names_only_the_variable(var: str) -> None:
    with pytest.raises(ConfigError) as ei:
        WhatsAppConfig.from_env(_env(**{var: "<unset>"}))
    assert var in str(ei.value) and APP_SECRET_VALUE not in str(ei.value)


def test_from_env_rejects_bad_mode_budget() -> None:
    with pytest.raises(ConfigError):
        WhatsAppConfig.from_env(_env(**{ENV_MODE: "billable"}))
    with pytest.raises(ConfigError):
        WhatsAppConfig.from_env(_env(**{ENV_BUDGET_USD: "five"}))
    with pytest.raises(ConfigError):
        WhatsAppConfig.from_env(_env(**{ENV_BUDGET_USD: "1"}))


def test_null_http_client_refuses_and_is_the_default() -> None:
    req = HttpRequest("POST", "https://graph.facebook.com/x", {"Authorization": "Bearer t"}, b"{}")
    with pytest.raises(HttpClientNotConfiguredError):
        NullHttpClient().request(req)
    assert "Bearer" not in repr(req)


def test_cost_guard_budget_must_be_zero() -> None:
    from myrabbi.errors import BudgetExceededError

    with pytest.raises(BudgetExceededError):
        WhatsAppCostGuard(budget_usd=Decimal("1"))
