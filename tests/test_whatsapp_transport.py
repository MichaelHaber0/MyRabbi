"""WhatsAppCloudTransport: seal gate, split, idempotency, retries, crash safety, policy gates."""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from myrabbi.errors import UnverifiedOutboundError
from myrabbi.transport.whatsapp import (
    OperatingMode,
    PartState,
    SendIntent,
    SendNotCompletedError,
    SendStatus,
    WhatsAppCloudTransport,
    derive_outbound_id,
)
from myrabbi.transport.whatsapp.payload import ReceiptStatus, StatusEvent
from myrabbi.validation.outbound import OutboundMessage, SealVerifier
from tests.test_whatsapp_support import (
    ACCESS_TOKEN_VALUE,
    OK,
    USER_A,
    USER_B,
    Behavior,
    Env,
    http_error,
    make_env,
    status_payload,
)

LONG = " ".join(f"word{i}" for i in range(2500))  # needs several parts


@pytest.fixture
def env(tmp_path: Path) -> Iterator[Env]:
    e = make_env(tmp_path)
    e.open_window()
    yield e
    e.close()


# ---- seal gate (I1) ------------------------------------------------------------------------


def test_sealed_message_is_sent_with_expected_request_shape(env: Env) -> None:
    env.transport.send(USER_A, env.seal("hello"))
    (req,) = env.api.requests
    assert req.url == "https://graph.facebook.com/v27.0/106540352242922/messages"
    assert req.headers["Authorization"] == "Bearer " + ACCESS_TOKEN_VALUE
    assert req.body["to"] == USER_A and req.body["type"] == "text"
    assert req.body["messaging_product"] == "whatsapp"
    assert req.body["text"] == {"preview_url": False, "body": "hello"}
    assert req.callback.endswith(":1")


def test_unsealed_message_is_never_sent(env: Env) -> None:
    with pytest.raises(UnverifiedOutboundError):
        env.transport.send(USER_A, OutboundMessage("answer", "forged", "0" * 64))
    assert env.api.requests == []


def test_altered_text_after_sealing_is_never_sent(env: Env) -> None:
    sealed = env.seal("original")
    with pytest.raises(UnverifiedOutboundError):
        env.transport.send(USER_A, dataclasses.replace(sealed, text="altered"))
    assert env.api.requests == []


def test_altered_kind_or_seal_is_never_sent(env: Env) -> None:
    sealed = env.seal("original")
    for bad in (
        dataclasses.replace(sealed, kind="notice"),
        dataclasses.replace(
            sealed, seal=sealed.seal[:-1] + ("0" if sealed.seal[-1] != "0" else "1")
        ),
    ):
        with pytest.raises(UnverifiedOutboundError):
            env.transport.send(USER_A, bad)
    assert env.api.requests == []


def test_message_sealed_by_another_key_is_never_sent(env: Env) -> None:
    from myrabbi.validation import Sealer

    foreign = Sealer(b"z" * 32).seal_answer("hello")
    with pytest.raises(UnverifiedOutboundError):
        env.transport.send(USER_A, foreign)
    assert env.api.requests == []


def test_non_message_objects_are_never_sent(env: Env) -> None:
    for bogus in ("plain text", {"text": "x"}, None):
        with pytest.raises(UnverifiedOutboundError):
            env.transport.send(USER_A, bogus)  # type: ignore[arg-type]
    assert env.api.requests == []


def test_send_idempotent_also_rejects_unsealed(env: Env) -> None:
    with pytest.raises(UnverifiedOutboundError):
        env.transport.send_idempotent(USER_A, OutboundMessage("answer", "x", "0" * 64), "id1")
    assert env.api.requests == []


class _SpyVerifier(SealVerifier):
    calls = 0

    def is_valid(self, message: object) -> bool:
        type(self).calls += 1
        return super().is_valid(message)


def test_every_retry_reverifies_the_seal(tmp_path: Path) -> None:
    e = make_env(tmp_path)
    e.open_window()
    spy = _SpyVerifier(b"k" * 32)
    t = WhatsAppCloudTransport(
        config=e.cfg,
        verifier=spy,
        hasher=e.hasher,
        state=e.state,
        guard=e.guard,
        replies=e.replies,
        http=e.api,
        clock=e.clock,
    )
    e.api.queue(http_error(429))
    t.send_idempotent(USER_A, e.seal("hi"), "retryme")
    before = _SpyVerifier.calls
    e.clock.advance(5)
    t.process_due_retries()
    assert _SpyVerifier.calls > before and len(e.api.requests) == 2
    e.close()


# ---- splitting (I2) ------------------------------------------------------------------------


def test_long_answer_sent_as_numbered_parts_whose_text_is_the_sealed_text(env: Env) -> None:
    report = env.transport.send_idempotent(USER_A, env.seal(LONG), "longmsg")
    n = len(env.api.requests)
    assert n >= 2 and report.status is SendStatus.SENT and report.parts_accepted == n
    bodies = []
    for i, req in enumerate(env.api.requests, start=1):
        head, _, body = req.text.partition("\n")
        assert f"({i}/{n})" in head
        assert req.callback == f"longmsg:{i}"
        bodies.append(body)
    assert "".join(bodies) == LONG


def test_unsplittable_sealed_text_is_refused_not_sent(env: Env) -> None:
    report = env.transport.send_idempotent(USER_A, env.seal("x" * 6000), "unsplit")
    assert report.status is SendStatus.REFUSED and report.reason == "unsplittable"
    assert env.api.requests == [] and env.guard.counts() == {}


def test_partial_delivery_failure_sends_fixed_error_notice(env: Env) -> None:
    env.api.queue(OK, http_error(400, 131047))  # part 1 ok, part 2 permanently rejected
    report = env.transport.send_idempotent(USER_A, env.seal(LONG), "partial")
    assert report.status is SendStatus.FAILED
    assert env.api.requests[-1].text == env.replies.error.text
    assert env.state.outbound("partial") is not None


# ---- idempotency and crash safety (I3) -----------------------------------------------------


def test_same_outbound_id_never_sends_twice(env: Env) -> None:
    first = env.transport.send_idempotent(USER_A, env.seal("hello"), "dup1")
    second = env.transport.send_idempotent(USER_A, env.seal("hello"), "dup1")
    assert first.status is SendStatus.SENT
    assert second.status is SendStatus.DUPLICATE_SUPPRESSED
    assert len(env.api.requests) == 1 and env.guard.counts()


def test_outbound_id_cannot_be_reused_for_different_text(env: Env) -> None:
    env.transport.send_idempotent(USER_A, env.seal("hello"), "reuse1")
    report = env.transport.send_idempotent(USER_A, env.seal("DIFFERENT"), "reuse1")
    assert report.status is SendStatus.REFUSED and report.reason == "outbound_id_reuse"
    assert len(env.api.requests) == 1


def test_outbound_id_cannot_be_reused_for_another_user(env: Env) -> None:
    env.open_window(USER_B)
    env.transport.send_idempotent(USER_A, env.seal("hello"), "reuse2")
    report = env.transport.send_idempotent(USER_B, env.seal("hello", USER_B), "reuse2")
    assert report.status is SendStatus.REFUSED and len(env.api.requests) == 1


@pytest.mark.parametrize(
    "bad_id", ["", "has space", "a" * 49, "semi;colon", "\N{HEBREW LETTER ALEF}"]
)
def test_invalid_outbound_ids_refused(env: Env, bad_id: str) -> None:
    assert env.transport.send_idempotent(USER_A, env.seal("x"), bad_id).status is SendStatus.REFUSED
    assert env.api.requests == []


@pytest.mark.parametrize(
    "behavior",
    [Behavior("timeout"), Behavior("transport"), Behavior("ok_no_id"), http_error(504)],
)
def test_ambiguous_outcome_is_never_resent_automatically(env: Env, behavior: Behavior) -> None:
    env.api.queue(behavior)
    first = env.transport.send_idempotent(USER_A, env.seal("hi"), "amb1")
    assert first.status is SendStatus.UNRESOLVED
    again = env.transport.send_idempotent(USER_A, env.seal("hi"), "amb1")
    env.clock.advance(3600)
    env.transport.process_due_retries()
    assert again.status is SendStatus.UNRESOLVED
    assert len(env.api.requests) == 1  # exactly one wire attempt, ever
    assert env.state.unresolved_sends() == [("amb1", 1)]


def test_crash_after_sending_mark_never_double_sends_on_restart(tmp_path: Path) -> None:
    e = make_env(tmp_path)
    e.open_window()
    # Simulate a crash: the part was marked SENDING, the process died before the response.
    uid = e.uid()
    e.state.begin_outbound(
        "crash1", uid, __import__("hashlib").sha256(b"answer\nhi").hexdigest(), "reply", 1
    )
    assert e.state.mark_part_sending("crash1", 1)
    report = e.transport.send_idempotent(USER_A, e.seal("hi"), "crash1")  # redelivery / retry
    assert report.status is SendStatus.UNRESOLVED and e.api.requests == []
    e.close()


def test_status_webhook_with_callback_resolves_unknown_outcome(env: Env) -> None:
    env.api.queue(Behavior("timeout"))
    env.transport.send_idempotent(USER_A, env.seal("hi"), "resolve1")
    assert env.post(status_payload("wamid.REAL1", "sent", callback="resolve1:1")).status == 200
    view = env.state.outbound("resolve1")
    assert view is not None and view.parts[0].state is PartState.ACCEPTED
    assert env.transport.send_idempotent(USER_A, env.seal("hi"), "resolve1").status is (
        SendStatus.DUPLICATE_SUPPRESSED
    )
    assert len(env.api.requests) == 1


def test_late_acceptance_proof_cancels_a_scheduled_retry(env: Env) -> None:
    env.api.queue(http_error(503))
    env.transport.send_idempotent(USER_A, env.seal("hi"), "late1")  # retry scheduled
    env.post(status_payload("wamid.REAL2", "sent", callback="late1:1"))  # it WAS accepted
    env.clock.advance(3600)
    assert env.transport.process_due_retries() == []
    assert len(env.api.requests) == 1


# ---- retries (I4) --------------------------------------------------------------------------


def test_429_schedules_retry_with_bounded_exponential_backoff(env: Env) -> None:
    env.api.queue(http_error(429), http_error(429), http_error(429))
    r1 = env.transport.send_idempotent(USER_A, env.seal("hi"), "rt1")
    assert r1.status is SendStatus.RETRY_SCHEDULED
    # not due yet: an early explicit resend does nothing on the wire
    assert env.transport.send_idempotent(USER_A, env.seal("hi"), "rt1").reason == "not_due"
    assert len(env.api.requests) == 1
    delays = []
    for _ in range(2):
        view = env.state.outbound("rt1")
        assert view is not None
        due = view.parts[0].next_attempt_at
        assert due is not None
        delays.append(due - env.clock())
        env.clock.t = due
        env.transport.process_due_retries()
    assert delays == [2.0, 4.0]  # doubling
    view = env.state.outbound("rt1")
    assert view is not None and view.parts[0].attempts == 3


def test_retry_eventually_succeeds_and_reports_sent(env: Env) -> None:
    env.api.queue(http_error(500), OK)
    env.transport.send_idempotent(USER_A, env.seal("hi"), "rt2")
    env.clock.advance(10)
    (report,) = env.transport.process_due_retries()
    assert report.status is SendStatus.SENT and len(env.api.requests) == 2


def test_max_attempts_is_enforced_then_failed_permanently(tmp_path: Path) -> None:
    e = make_env(tmp_path, max_attempts=3)
    e.open_window()
    e.api.queue(*[http_error(503)] * 10)
    e.transport.send_idempotent(USER_A, e.seal("hi"), "rt3")
    last = None
    for _ in range(6):
        e.clock.advance(120)
        for r in e.transport.process_due_retries():
            last = r
    assert last is not None and last.status is SendStatus.FAILED
    assert len(e.api.requests) == 3
    e.clock.advance(3600)
    assert e.transport.process_due_retries() == []
    e.close()


def test_backoff_delay_is_capped(env: Env) -> None:
    assert env.transport.backoff_delay(1) == 2.0
    assert env.transport.backoff_delay(3) == 8.0
    assert env.transport.backoff_delay(50) == 60.0


@pytest.mark.parametrize("code", [130429, 131056, 131016, 80007, 131000])
def test_documented_try_again_error_codes_are_retried(env: Env, code: int) -> None:
    env.api.queue(http_error(400, code), OK)
    first = env.transport.send_idempotent(USER_A, env.seal("hi"), f"code{code}")
    assert first.status is SendStatus.RETRY_SCHEDULED
    env.clock.advance(10)
    assert env.transport.process_due_retries()[0].status is SendStatus.SENT


@pytest.mark.parametrize("code", [131047, 131026, 130403, 131050, 131049, 190, None])
def test_other_failures_are_permanent_and_never_retried(env: Env, code: int | None) -> None:
    env.api.queue(http_error(400, code))
    r = env.transport.send_idempotent(USER_A, env.seal("hi"), "perm1")
    assert r.status is SendStatus.FAILED
    env.clock.advance(3600)
    assert env.transport.process_due_retries() == []
    assert len(env.api.requests) == 1
    assert sum(env.guard.counts().values()) == 0


def test_failed_send_raises_for_template_method_callers(env: Env) -> None:
    env.api.queue(http_error(400, 131047))
    with pytest.raises(SendNotCompletedError) as ei:
        env.transport.send(USER_A, env.seal("hi"))
    assert ei.value.reason.startswith("failed")


def test_failed_status_webhook_with_retryable_code_requeues_the_part(env: Env) -> None:
    env.transport.send_idempotent(USER_A, env.seal("hi"), "wh1")
    env.post(status_payload("wamid.FAKE1", "failed", callback="wh1:1", error_code=131056))
    env.clock.advance(10)
    (report,) = env.transport.process_due_retries()
    assert report.status is SendStatus.SENT and len(env.api.requests) == 2


def test_failed_status_webhook_with_permanent_code_is_not_retried(env: Env) -> None:
    env.transport.send_idempotent(USER_A, env.seal("hi"), "wh2")
    env.post(status_payload("wamid.FAKE1", "failed", callback="wh2:1", error_code=131047))
    env.clock.advance(3600)
    assert env.transport.process_due_retries() == []
    view = env.state.outbound("wh2")
    assert view is not None and view.parts[0].state is PartState.FAILED
    assert view.parts[0].last_error == 131047


# ---- policy gates (I5, I6) -----------------------------------------------------------------


def test_window_closed_refuses_reply_and_open_window_boundary(env: Env) -> None:
    env.state.touch_inbound(env.uid(), env.clock() - (24 * 3600 - 60))
    assert env.transport.send_idempotent(USER_A, env.seal("a"), "w1").status is SendStatus.SENT
    env.state.erase_user(env.uid())
    env.state.touch_inbound(env.uid(), env.clock() - (24 * 3600 + 60))
    r = env.transport.send_idempotent(USER_A, env.seal("b"), "w2")
    assert r.status is SendStatus.REFUSED and r.reason == "window_closed"
    assert len(env.api.requests) == 1


def test_no_inbound_means_no_window(env: Env) -> None:
    r = env.transport.send_idempotent(USER_B, env.seal("x", USER_B), "nowin")
    assert r.status is SendStatus.REFUSED and env.api.requests == []


def test_opted_out_user_receives_nothing(env: Env) -> None:
    env.state.opt_out(env.uid())
    r = env.transport.send_idempotent(USER_A, env.seal("hello"), "oo1")
    assert r.status is SendStatus.SUPPRESSED_OPT_OUT and env.api.requests == []
    env.transport.send(USER_A, env.seal("hello"))  # base-class path: silent, no exception
    assert env.api.requests == []


def test_single_opt_out_confirmation_is_allowed_exactly_once(env: Env) -> None:
    env.state.opt_out(env.uid())
    c = env.replies.opt_out_confirmation
    assert env.transport.send_idempotent(USER_A, c, "conf1").status is SendStatus.SENT
    assert env.transport.send_idempotent(USER_A, c, "conf2").status is SendStatus.SUPPRESSED_OPT_OUT
    assert len(env.api.requests) == 1


def test_sandbox_mode_only_sends_to_allowlisted_users(tmp_path: Path) -> None:
    e = make_env(tmp_path, OperatingMode.TEST_SANDBOX, allow_numbers=(USER_A,))
    e.open_window(USER_A)
    e.open_window(USER_B)
    assert e.transport.send_idempotent(USER_A, e.seal("a"), "sb1").status is SendStatus.SENT
    r = e.transport.send_idempotent(USER_B, e.seal("b", USER_B), "sb2")
    assert r.status is SendStatus.REFUSED and r.reason == "not_allowlisted"
    assert len(e.api.requests) == 1
    e.close()


def test_proactive_needs_opt_in_and_a_free_mode(tmp_path: Path) -> None:
    prod = make_env(tmp_path / "p")
    r = prod.transport.send_idempotent(USER_A, prod.seal("x"), "pro1", intent=SendIntent.PROACTIVE)
    assert r.reason == "no_proactive_opt_in"
    prod.state.set_proactive_opt_in(prod.uid(), True)
    r = prod.transport.send_idempotent(USER_A, prod.seal("x"), "pro2", intent=SendIntent.PROACTIVE)
    assert r.status is SendStatus.REFUSED and r.reason == "cost:billable_category"
    assert prod.api.requests == []
    prod.close()
    sb = make_env(tmp_path / "s", OperatingMode.TEST_SANDBOX)
    sb.state.set_proactive_opt_in(sb.uid(), True)
    r = sb.transport.send_idempotent(USER_A, sb.seal("x"), "pro3", intent=SendIntent.PROACTIVE)
    assert r.status is SendStatus.SENT
    sb.close()


def test_cost_guard_blocks_sends_once_free_tier_is_used(tmp_path: Path) -> None:
    e = make_env(tmp_path)
    e.open_window()
    e.use_cost_guard(free_service_per_month=3, safety_margin=1)
    assert e.transport.send_idempotent(USER_A, e.seal("1"), "c1").status is SendStatus.SENT
    assert e.transport.send_idempotent(USER_A, e.seal("2"), "c2").status is SendStatus.SENT
    r = e.transport.send_idempotent(USER_A, e.seal("3"), "c3")
    assert r.status is SendStatus.REFUSED and r.reason == "cost:free_tier_exhausted"
    assert len(e.api.requests) == 2
    e.close()


def test_multipart_message_refused_whole_when_parts_exceed_remaining_free_tier(
    tmp_path: Path,
) -> None:
    e = make_env(tmp_path)
    e.open_window()
    e.use_cost_guard(free_service_per_month=3, safety_margin=1)
    r = e.transport.send_idempotent(USER_A, e.seal(LONG * 2), "big")  # needs > 2 parts
    assert r.status is SendStatus.REFUSED and e.api.requests == []
    e.close()


def test_billable_reservation_is_released_when_send_definitely_failed(env: Env) -> None:
    env.api.queue(http_error(400, 131047))
    env.transport.send_idempotent(USER_A, env.seal("hi"), "rel1")
    assert sum(env.guard.counts().values()) == 0


def test_ambiguous_send_stays_counted_against_the_free_tier(env: Env) -> None:
    env.api.queue(Behavior("timeout"))
    env.transport.send_idempotent(USER_A, env.seal("hi"), "cnt1")
    assert sum(env.guard.counts().values()) == 1


def test_default_transport_without_http_client_cannot_send(tmp_path: Path) -> None:
    e = make_env(tmp_path)
    e.open_window()
    t = WhatsAppCloudTransport(
        config=e.cfg,
        verifier=e.sealer.verifier(),
        hasher=e.hasher,
        state=e.state,
        guard=e.guard,
        replies=e.replies,
        clock=e.clock,
    )
    r = t.send_idempotent(USER_A, e.seal("hi"), "null1")
    assert r.status is SendStatus.FAILED and e.api.requests == []
    assert sum(e.guard.counts().values()) == 0
    e.close()


def test_malformed_recipient_is_refused(env: Env) -> None:
    for bad in ("", "abc", "12", "1" * 40):
        assert (
            env.transport.send_idempotent(bad, env.replies.error, "badrcpt").reason
            == "bad_recipient"
        )
        # a message sealed for a user cannot be sent to an unrecognisable recipient at all
        with pytest.raises(UnverifiedOutboundError):
            env.transport.send_idempotent(bad, env.seal("x"), "badrcpt2")
    assert env.api.requests == []


def test_outbound_rate_limit_applies_per_user(tmp_path: Path) -> None:
    from myrabbi.transport.whatsapp import InMemoryErasableRateLimiter

    e = make_env(tmp_path)
    e.open_window()
    lim = InMemoryErasableRateLimiter(per_user_burst=2, per_user_per_minute=1.0, clock=e.clock)
    e.transport._limiter = lim
    statuses = [
        e.transport.send_idempotent(USER_A, e.seal(str(i)), f"rl{i}").status for i in range(4)
    ]
    assert statuses[:2] == [SendStatus.SENT] * 2
    assert SendStatus.RATE_LIMITED in statuses[2:]
    e.close()


# ---- reply scope: deterministic ids make handler re-runs idempotent -----------------------------


def test_reply_scope_makes_a_rerun_of_the_handler_idempotent(env: Env) -> None:
    for _ in range(2):  # simulates webhook redelivery re-running the same handler
        with env.transport.reply_scope("wamid.IN-X"):
            env.transport.send(USER_A, env.seal("answer one"))
            env.transport.send(USER_A, env.seal("answer two"))
    assert env.api.texts == ["answer one", "answer two"]
    assert env.state.outbound(derive_outbound_id("wamid.IN-X", 1)) is not None


def test_secrets_and_numbers_never_logged(env: Env, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    env.api.queue(http_error(429), http_error(400, 131047))
    env.transport.send_idempotent(USER_A, env.seal("PRIVATE ANSWER TEXT"), "log1")
    env.clock.advance(10)
    env.transport.process_due_retries()
    for needle in (ACCESS_TOKEN_VALUE, USER_A, "PRIVATE ANSWER TEXT"):
        assert needle not in caplog.text
    assert caplog.records  # something WAS logged


def test_forget_user_drops_retry_material(env: Env) -> None:
    env.api.queue(http_error(429))
    env.transport.send_idempotent(USER_A, env.seal("hi"), "fg1")
    assert env.transport.forget_user(env.uid()) == 1
    env.clock.advance(10)
    assert env.transport.process_due_retries() == []  # nothing left to resend
    assert len(env.api.requests) == 1


def test_status_event_dataclass_is_what_state_consumes() -> None:
    assert StatusEvent.__dataclass_fields__.keys() >= {"provider_message_id", "status"}
    assert ReceiptStatus("read") is ReceiptStatus.READ
