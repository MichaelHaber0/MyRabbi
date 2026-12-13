"""Missing / invalid environment variables must fail closed."""

from __future__ import annotations

import pytest

from myrabbi.config import REQUIRED_ENV_VARS, Environment, Settings
from myrabbi.errors import ConfigError, FailClosedError

VALID = {
    "MYRABBI_ENV": "test",
    "MYRABBI_DATA_DIR": "/tmp/myrabbi-test",  # noqa: S108
    "MYRABBI_USER_ID_PEPPER": "x" * 40,
    "MYRABBI_BUDGET_USD": "0",
    "MYRABBI_TRANSPORT": "mock",
}


def test_valid_environment_loads() -> None:
    s = Settings.from_env(VALID)
    assert s.environment is Environment.TEST
    assert s.budget_usd == 0


@pytest.mark.parametrize("name", REQUIRED_ENV_VARS)
def test_each_missing_variable_fails_closed(name: str) -> None:
    env = {k: v for k, v in VALID.items() if k != name}
    with pytest.raises(ConfigError, match=name):
        Settings.from_env(env)


@pytest.mark.parametrize("name", REQUIRED_ENV_VARS)
def test_blank_variable_is_treated_as_missing(name: str) -> None:
    with pytest.raises(ConfigError, match=name):
        Settings.from_env({**VALID, name: "   "})


def test_all_missing_lists_every_name_but_no_values() -> None:
    with pytest.raises(ConfigError) as exc:
        Settings.from_env({})
    for name in REQUIRED_ENV_VARS:
        assert name in str(exc.value)


def test_config_error_is_fail_closed_type() -> None:
    assert issubclass(ConfigError, FailClosedError)


@pytest.mark.parametrize("bad", ["5", "0.01", "-1", "abc", "NaN"])
def test_nonzero_or_garbage_budget_rejected(bad: str) -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({**VALID, "MYRABBI_BUDGET_USD": bad})


def test_short_pepper_rejected() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({**VALID, "MYRABBI_USER_ID_PEPPER": "short"})


def test_unknown_environment_and_transport_rejected() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({**VALID, "MYRABBI_ENV": "staging"})
    with pytest.raises(ConfigError):
        Settings.from_env({**VALID, "MYRABBI_TRANSPORT": "whatsapp-web-js"})


def test_secret_never_appears_in_repr() -> None:
    s = Settings.from_env(VALID)
    assert "x" * 40 not in repr(s)
    assert "x" * 40 not in str(s.model_dump())
