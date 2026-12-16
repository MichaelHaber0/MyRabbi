"""Account isolation, erasure and privacy of logs/audit."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from myrabbi.errors import FailClosedError
from myrabbi.privacy import UserContext
from myrabbi.transport.ratelimit import RateDecision
from myrabbi.transport.whatsapp import (
    ErasableDeduper,
    ErasableRateLimiter,
    InMemoryErasableRateLimiter,
)
from tests.test_whatsapp_support import (
    T0,
    USER_A,
    USER_B,
    Env,
    http_error,
    make_env,
    status_payload,
    text_payload,
)


@pytest.fixture
def env(tmp_path: Path) -> Iterator[Env]:
    e = make_env(tmp_path)
    yield e
    e.close()


def _traffic(env: Env, number: str, tag: str) -> None:
    env.post(text_payload(mid=f"wamid.{tag}", body="hello", sender=number, ts=T0))
    env.post(
        status_payload(f"wamid.FAKE-{tag}", "delivered", recipient=number, callback=f"x{tag}:1")
    )


def test_all_state_is_keyed_by_hashed_ids_never_raw_numbers(env: Env, tmp_path: Path) -> None:
    _traffic(env, USER_A, "A")
    blobs = {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    assert any(env.uid().encode() in raw for raw in blobs.values())  # positive control
    for name, raw in blobs.items():
        assert USER_A.encode() not in raw, name


def test_erasure_removes_every_trace_for_that_user_only(env: Env) -> None:
    _traffic(env, USER_A, "A")
    _traffic(env, USER_B, "B")
    env.post(text_payload(mid="wamid.STOPA", body="STOP", sender=USER_A, ts=T0))
    ua, ub = env.uid(USER_A), env.uid(USER_B)
    assert env.state.row_count_for(ua) > 0  # sanity
    report = env.gateway.erase_user(UserContext(ua))
    assert env.state.row_count_for(ua) == 0
    assert env.state.inbound_ids_of(ua) == []
    assert report.dedupe_rows >= 2 and report.state_rows["consent"] == 1
    assert env.deduper.state_of("wamid.A") is None and env.deduper.state_of("wamid.STOPA") is None
    # the other user is untouched
    assert env.state.row_count_for(ub) > 0
    assert env.deduper.state_of("wamid.B") == "DONE"
    assert env.state.window_open(ub, env.clock(), 86400.0)


def test_erasure_removes_receipts_outbound_and_rate_limit_bucket(env: Env) -> None:
    env.post(text_payload(mid="wamid.A1", ts=T0))
    ua = env.uid()
    assert env.state.outbound(next(iter(_outbound_ids(env)))) is not None
    assert env.limiter.check(ua) is RateDecision.ALLOW  # creates the persistent bucket
    env.post(
        status_payload("wamid.FAKE1", "delivered", callback=f"{next(iter(_outbound_ids(env)))}:1")
    )
    report = env.gateway.erase_user(UserContext(ua))
    assert report.limiter_buckets >= 1
    assert env.state.receipt("wamid.FAKE1") is None
    assert list(_outbound_ids(env)) == []
    row = env.limiter._db.execute("SELECT COUNT(*) FROM buckets WHERE user=?", (ua,)).fetchone()
    assert row[0] == 0


def _outbound_ids(env: Env) -> Iterator[str]:
    rows = env.state._conn.execute("SELECT outbound_id FROM outbound").fetchall()
    for r in rows:
        yield str(r[0])


def test_erasure_drops_in_memory_retry_material(env: Env) -> None:
    env.post(text_payload(mid="wamid.A1", ts=T0))
    env.api.queue(http_error(429))
    env.post(text_payload(mid="wamid.A2", ts=T0))  # answer hits 429 -> held for retry
    n_before = len(env.api.requests)
    report = env.gateway.erase_user(UserContext(env.uid()))
    assert report.in_memory_retries >= 1
    env.clock.advance(3600)
    assert env.transport.process_due_retries() == []
    assert len(env.api.requests) == n_before


def test_erasure_is_idempotent_and_safe_for_unknown_users(env: Env) -> None:
    ctx = UserContext(env.uid(USER_A))
    first = env.gateway.erase_user(ctx)
    second = env.gateway.erase_user(ctx)
    assert sum(first.state_rows.values()) == 0 and sum(second.state_rows.values()) == 0


def test_erased_user_is_a_stranger_again_no_window_no_consent(env: Env) -> None:
    env.post(text_payload(mid="wamid.A1", body="STOP", ts=T0))
    env.gateway.erase_user(UserContext(env.uid()))
    st = env.state.consent_of(env.uid())
    assert not st.opted_out and not st.proactive_opt_in
    sent_before = len(env.api.requests)
    r = env.transport.send_idempotent(USER_A, env.seal("hi"), "after-erase")
    assert r.reason == "window_closed" and len(env.api.requests) == sent_before


def test_erasure_is_audited_by_hash_only(env: Env) -> None:
    env.gateway.erase_user(UserContext(env.uid()))
    events = env.audit.events()
    assert any(e["kind"] == "wa_erasure" and e["user_hash"] == env.uid() for e in events)
    assert USER_A not in env.audit.path.read_text()


def test_user_context_requires_hashed_id() -> None:
    with pytest.raises(FailClosedError):
        UserContext(USER_A)


def test_no_phone_number_or_text_in_logs_or_audit_for_whole_lifecycle(
    env: Env, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    private_text = "PRIVATE-QUESTION-TEXT-98765"
    env.post(text_payload(mid="wamid.Z1", body=private_text, ts=T0))
    env.post(status_payload("wamid.FAKE1", "failed", error_code=131047, callback="zzz:1"))
    env.post(text_payload(mid="wamid.Z2", body="STOP", ts=T0))
    env.post(text_payload(mid="wamid.Z3", body="again", ts=T0))
    env.gateway.erase_user(UserContext(env.uid()))
    assert caplog.records
    blob = caplog.text + env.audit.path.read_text()
    for needle in (USER_A, private_text, "SYNTHETIC ANSWER", "again"):
        assert needle not in blob


def test_log_lines_use_hashed_prefix_for_users(env: Env, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    env.post(text_payload(mid="wamid.H1", ts=T0))
    assert any(env.uid()[:12] in r.getMessage() for r in caplog.records)
    assert not any(env.uid() in r.getMessage() for r in caplog.records)  # prefix only


def test_erasable_limiters_forget_users(tmp_path: Path) -> None:
    mem = InMemoryErasableRateLimiter(per_user_burst=2)
    mem.check("u1")
    assert mem.forget("u1") == 1 and mem.forget("u1") == 0
    per = ErasableRateLimiter(tmp_path / "rl.db", per_user_burst=2)
    per.check("u2")
    assert per.forget("u2") >= 1
    per.close()


def test_erasable_deduper_forget(tmp_path: Path) -> None:
    d = ErasableDeduper(tmp_path / "d.db")
    assert d.claim("m1") and d.claim("m2")
    assert d.forget(["m1", "nope"]) == 1
    assert d.state_of("m1") is None and d.state_of("m2") == "CLAIMED"
    assert d.claim("m1")  # forgotten ids are new again (documented residual risk)
    d.close()


def test_purge_older_than_applies_retention(env: Env) -> None:
    env.post(text_payload(mid="wamid.R1", ts=T0))
    env.post(status_payload("wamid.FAKE1", "delivered", callback="nope:1"))
    env.clock.advance(100 * 86400)
    removed = env.state.purge_older_than(env.clock() - 30 * 86400)
    assert removed > 0 and list(_outbound_ids(env)) == []
