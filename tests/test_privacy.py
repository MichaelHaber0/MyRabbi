"""Cross-user data access and PII handling."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from myrabbi.audit import AuditLog
from myrabbi.errors import CrossUserAccessError, FailClosedError
from myrabbi.privacy import UserContext, UserDataStore, UserIdHasher
from tests.conftest import SENDER_A, SENDER_B


@pytest.fixture
def ustore(tmp_path: Path, audit: AuditLog) -> Iterator[UserDataStore]:
    s = UserDataStore(tmp_path / "u.db", audit)
    yield s
    s.close()


def test_users_are_isolated(ustore: UserDataStore, hasher: UserIdHasher) -> None:
    a, b = hasher.context_for(SENDER_A), hasher.context_for(SENDER_B)
    ustore.put(a, "community", "declared-by-a")
    assert ustore.get(a, "community") == "declared-by-a"
    assert ustore.get(b, "community") is None


def test_explicit_cross_user_read_is_denied_and_audited(
    ustore: UserDataStore, hasher: UserIdHasher, audit: AuditLog
) -> None:
    a, b = hasher.context_for(SENDER_A), hasher.context_for(SENDER_B)
    ustore.put(a, "community", "private-a")
    with pytest.raises(CrossUserAccessError):
        ustore.read_as(b, a.user_id, "community")
    events = audit.events()
    assert events[-1]["kind"] == "cross_user_access" and events[-1]["outcome"] == "denied"
    assert "private-a" not in audit.path.read_text(encoding="utf-8")


def test_same_user_read_as_succeeds(ustore: UserDataStore, hasher: UserIdHasher) -> None:
    a = hasher.context_for(SENDER_A)
    ustore.put(a, "k", "v")
    assert ustore.read_as(a, a.user_id, "k") == "v"


def test_forged_context_with_malformed_id_is_refused() -> None:
    with pytest.raises(FailClosedError):
        UserContext(user_id="../../other-user")
    with pytest.raises(FailClosedError):
        UserContext(user_id="A" * 64)  # uppercase / not canonical


def test_key_is_data_not_sql(ustore: UserDataStore, hasher: UserIdHasher) -> None:
    a, b = hasher.context_for(SENDER_A), hasher.context_for(SENDER_B)
    ustore.put(a, "k", "secret-a")
    assert ustore.get(b, "k' OR user_id = '" + a.user_id) is None
    assert ustore.get(b, "%") is None


def test_erasure_removes_only_that_users_data(ustore: UserDataStore, hasher: UserIdHasher) -> None:
    a, b = hasher.context_for(SENDER_A), hasher.context_for(SENDER_B)
    ustore.put(a, "k", "1")
    ustore.put(b, "k", "2")
    assert ustore.erase_user(a) == 1
    assert ustore.get(a, "k") is None and ustore.get(b, "k") == "2"


def test_user_id_is_deterministic_pepper_dependent_and_not_the_phone(
    hasher: UserIdHasher,
) -> None:
    from pydantic import SecretStr

    a1, a2 = hasher.context_for(SENDER_A), hasher.context_for("+1 555-000-0001")
    assert a1 == a2  # formatting-insensitive
    assert SENDER_A.lstrip("+") not in a1.user_id
    other = UserIdHasher(SecretStr("q" * 40)).context_for(SENDER_A)
    assert other != a1  # different pepper -> different pseudonym


@pytest.mark.parametrize("bad", ["", "not-a-number", "12", "+1555000000112345678901234"])
def test_unrecognisable_sender_ids_are_refused(hasher: UserIdHasher, bad: str) -> None:
    with pytest.raises(FailClosedError):
        hasher.context_for(bad)
