"""Regression tests for the B-028 integration defects (items 1, 3-6, 8-10, 12).

Everything is SYNTHETIC: fake numbers, a local fake Cloud API, no network. One test group per
BLOCKERS B-028 item. Items 2, 7 and 11 are deliberately NOT fixed here (see docs).
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import SecretStr

from myrabbi.audit import AuditLog
from myrabbi.errors import FailClosedError, UnverifiedOutboundError
from myrabbi.pipeline import MessageProcessor, Outcome
from myrabbi.privacy import UserIdHasher
from myrabbi.transport import InboundDeduper, InboundMessage, MockWhatsAppTransport
from myrabbi.transport.ratelimit import PersistentRateLimiter, RateDecision, RateLimiter
from myrabbi.transport.whatsapp import (
    SafeReplies,
    SendIntent,
    SendNotCompletedError,
    SendStatus,
    WhatsAppCostGuard,
)
from myrabbi.validation import (
    EMERGENCY_PURPOSE,
    MAX_DIALOG_CHARS,
    NoticeKind,
    OutboundMessage,
    Sealer,
    SealRefusedError,
)
from myrabbi.validation.dialog import DialogReply
from myrabbi.verification.wiring import VerificationStack
from tests.conftest import SENDER_A, SENDER_B
from tests.test_pipeline import GOOD_DRAFT, Scripted, build, msg
from tests.test_whatsapp_support import (
    USER_A,
    USER_B,
    Env,
    http_error,
    make_env,
    status_payload,
    text_payload,
)

HASHER = UserIdHasher(SecretStr("p" * 40))


def uid(number: str) -> str:
    return HASHER.context_for(number).user_id


# ---- item 1: seals bind recipient and purpose -----------------------------------------------


def test_answer_sealed_for_a_is_refused_for_b_on_the_mock_transport() -> None:
    sealer = Sealer(b"k" * 32)
    transport = MockWhatsAppTransport(sealer.verifier(), hasher=HASHER)
    sealed = sealer.seal_answer("for A only", recipient=uid(SENDER_A))
    transport.send(SENDER_A, sealed)
    with pytest.raises(UnverifiedOutboundError):
        transport.send(SENDER_B, sealed)
    assert [m.recipient_id for m in transport.outbox] == [SENDER_A]


def test_bound_message_is_refused_by_a_transport_that_cannot_check_the_recipient() -> None:
    sealer = Sealer(b"k" * 32)
    transport = MockWhatsAppTransport(sealer.verifier())  # no hasher
    with pytest.raises(UnverifiedOutboundError):
        transport.send(SENDER_A, sealer.seal_answer("x", recipient=uid(SENDER_A)))
    assert transport.outbox == []


def test_stripping_or_changing_the_binding_invalidates_the_seal() -> None:
    sealer = Sealer(b"k" * 32)
    v = sealer.verifier()
    sealed = sealer.seal_answer("text", recipient=uid(SENDER_A), purpose="p1")
    assert v.is_valid(sealed)
    assert not v.is_valid(replace(sealed, recipient=""))
    assert not v.is_valid(replace(sealed, recipient=uid(SENDER_B)))
    assert not v.is_valid(replace(sealed, purpose="p2"))
    assert not v.is_valid(replace(sealed, purpose=""))
    assert not v.is_valid(replace(sealed, text="other"))


def test_a_bound_mac_input_cannot_be_replayed_as_an_unbound_message() -> None:
    sealer = Sealer(b"k" * 32)
    sealed = sealer.seal_answer("t", recipient=uid(SENDER_A), purpose="p")
    # kind="v2" with the remaining fields folded into the text would collide if the verifier
    # did not pin the kind to {"answer", "notice"}
    forged = OutboundMessage(
        "v2",  # type: ignore[arg-type]
        f"answer\n{len(sealed.recipient)}:{sealed.recipient}\n1:p\nt",
        sealed.seal,
    )
    assert not sealer.verifier().is_valid(forged)


def test_legacy_unbound_notices_and_seals_are_unchanged_and_deliverable_to_anyone() -> None:
    sealer = Sealer(b"k" * 32)
    transport = MockWhatsAppTransport(sealer.verifier(), hasher=HASHER)
    notice = sealer.notice(NoticeKind.ABSTAIN)
    assert notice.recipient == "" and notice.purpose == ""
    transport.send(SENDER_A, notice)
    transport.send(SENDER_B, notice)
    # the legacy MAC layout (kind + newline + text) still verifies
    assert sealer.verifier().is_valid(OutboundMessage("notice", notice.text, notice.seal))


def test_is_valid_for_checks_recipient_purpose_and_requires_bound_answers() -> None:
    sealer = Sealer(b"k" * 32)
    v = sealer.verifier()
    a, b = uid(SENDER_A), uid(SENDER_B)
    bound = sealer.seal_answer("x", recipient=a, purpose="release:definitive")
    assert v.is_valid_for(bound, recipient=a, purpose="release:definitive")
    assert not v.is_valid_for(bound, recipient=b)
    assert not v.is_valid_for(bound, recipient=a, purpose="other")
    unbound_answer = sealer.seal_answer("x")
    assert not v.is_valid_for(unbound_answer, recipient=a)
    assert v.is_valid_for(unbound_answer, recipient=a, require_bound_answer=False)
    assert v.is_valid_for(sealer.notice(NoticeKind.ESCALATE), recipient=a)
    assert not v.is_valid_for("not a message", recipient=a)


def test_cloud_transport_refuses_unbound_answers_and_other_users_answers(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    try:
        env.open_window(USER_A)
        env.open_window(USER_B)
        with pytest.raises(UnverifiedOutboundError):
            env.transport.send_idempotent(USER_A, env.sealer.seal_answer("unbound"), "u1")
        with pytest.raises(UnverifiedOutboundError):
            env.transport.send_idempotent(USER_B, env.seal("for A", USER_A), "x1")
        assert env.api.requests == []
        assert (
            env.transport.send_idempotent(USER_A, env.seal("ok"), "ok1").status is SendStatus.SENT
        )
    finally:
        env.close()


def test_authorizer_binds_dialogs_to_the_recipient(
    stack: VerificationStack, sealer: Sealer
) -> None:
    a, b = uid(SENDER_A), uid(SENDER_B)
    out = stack.authorizer.dialog(DialogReply("admin.help"), recipient=a)
    assert out.recipient == a and out.purpose == "dialog:admin.help"
    verifier = sealer.verifier()
    assert verifier.is_valid_for(out, recipient=a)
    assert not verifier.is_valid_for(out, recipient=b)


def test_processor_sends_every_answer_bound_to_its_user(
    hasher: UserIdHasher,
    deduper: InboundDeduper,
    stack: VerificationStack,
    transport: MockWhatsAppTransport,
    audit: AuditLog,
) -> None:
    sent: list[OutboundMessage] = []
    real = transport.send

    def spy(recipient_id: str, message: OutboundMessage) -> None:
        sent.append(message)
        real(recipient_id, message)

    transport.send = spy  # type: ignore[method-assign]
    p = build(hasher, deduper, stack, transport, audit, Scripted(GOOD_DRAFT))
    assert p.handle(msg("wamid.b1")) is Outcome.ANSWERED
    (answer,) = sent
    assert answer.kind == "answer"
    assert answer.recipient == hasher.context_for(SENDER_A).user_id
    assert answer.purpose.startswith("release:")
    with pytest.raises(UnverifiedOutboundError):  # replaying A's answer to B is refused
        real(SENDER_B, answer)


def test_emergency_notices_carry_the_sealed_emergency_purpose_and_no_recipient() -> None:
    sealer = Sealer(b"k" * 32)
    for notice in (sealer.emergency_notice("he"), sealer.notice(NoticeKind.EMERGENCY)):
        assert notice.purpose == EMERGENCY_PURPOSE and notice.recipient == ""
        assert sealer.verifier().is_valid(notice)
    with pytest.raises(SealRefusedError):  # dialog text can never claim the emergency purpose
        sealer.dialog("hello", purpose=EMERGENCY_PURPOSE)


# ---- item 3: InboundDeduper thread safety, per-user erase ---------------------------------------


def test_deduper_is_usable_from_other_threads_and_claims_exactly_once() -> None:
    d = InboundDeduper()
    results: list[bool] = []
    errors: list[BaseException] = []
    barrier = threading.Barrier(16)

    def worker() -> None:
        try:
            barrier.wait()
            results.append(d.claim("wamid.same", "u" * 64))
        except BaseException as exc:  # pragma: no cover - the failure we test for
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert results.count(True) == 1 and len(results) == 16
    d.close()


def test_deduper_state_machine_works_across_threads() -> None:
    d = InboundDeduper()
    assert d.claim("m1")
    seen: list[str | None] = []

    def other() -> None:
        d.mark_sending("m1")
        d.complete("m1")
        seen.append(d.state_of("m1"))

    t = threading.Thread(target=other)
    t.start()
    t.join()
    assert seen == ["DONE"]
    d.close()


def test_deduper_forget_user_erases_only_that_users_rows(tmp_path: Path) -> None:
    d = InboundDeduper(tmp_path / "d.db")
    d.claim("a1", "A" * 64)
    d.claim("a2", "A" * 64)
    d.claim("b1", "B" * 64)
    d.claim("late")
    d.attach_user("late", "A" * 64)
    assert d.forget_user("A" * 64) == 3
    assert d.state_of("a1") is None and d.state_of("late") is None
    assert d.state_of("b1") == "CLAIMED"
    assert d.forget_user("A" * 64) == 0  # idempotent
    d.close()


def test_deduper_migrates_a_phase0_database_and_keeps_old_rows_done(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE seen (id TEXT PRIMARY KEY)")
    con.execute("INSERT INTO seen VALUES ('old1')")
    con.commit()
    con.close()
    d = InboundDeduper(path)
    assert d.state_of("old1") == "DONE" and d.claim("old1") is False
    d.close()


# ---- item 4: rate limiter erase and thread safety ------------------------------------------------


def test_rate_limiter_forget_resets_one_user_only() -> None:
    rl = RateLimiter(per_user_burst=1, per_user_per_minute=1.0, clock=lambda: 0.0)
    assert rl.check("a") is RateDecision.ALLOW
    assert rl.check("a") is not RateDecision.ALLOW
    assert rl.check("b") is RateDecision.ALLOW
    assert rl.forget("a") == 1 and rl.forget("a") == 0
    assert rl.check("a") is RateDecision.ALLOW  # a fresh bucket: nothing of "a" remained
    assert rl.check("b") is not RateDecision.ALLOW  # b untouched


def test_persistent_rate_limiter_forget_removes_the_database_row(tmp_path: Path) -> None:
    path = tmp_path / "rl.db"
    rl = PersistentRateLimiter(path, per_user_burst=1, per_user_per_minute=1.0, clock=lambda: 0.0)
    rl.check("a")
    rl.check("b")
    assert rl.forget("a") >= 1
    con = sqlite3.connect(path)
    users = {r[0] for r in con.execute("SELECT user FROM buckets")}
    con.close()
    assert "a" not in users and "b" in users
    rl.close()


def test_rate_limiter_is_race_free_under_threads() -> None:
    rl = RateLimiter(
        per_user_burst=5, per_user_per_minute=1.0, global_burst=1000, clock=lambda: 0.0
    )
    allowed: list[int] = []
    lock = threading.Lock()
    barrier = threading.Barrier(10)

    def worker() -> None:
        barrier.wait()
        n = sum(1 for _ in range(20) if rl.check("u") is RateDecision.ALLOW)
        with lock:
            allowed.append(n)

    threads = [threading.Thread(target=worker) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(allowed) == 5  # exactly the burst, never more


def test_gateway_erasure_reaches_deduper_by_user_and_base_class_limiter(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    try:
        env.post(text_payload(mid="wamid.E1", body="hello", sender=USER_A))
        assert env.deduper.state_of("wamid.E1") == "DONE"
        from myrabbi.privacy import UserContext

        env.gateway.erase_user(UserContext(env.uid(USER_A)))
        assert env.deduper.state_of("wamid.E1") is None
        con = sqlite3.connect(tmp_path / "dedupe.db")
        assert con.execute(
            "SELECT COUNT(*) FROM seen WHERE user_id=?", (env.uid(USER_A),)
        ).fetchone() == (0,)
        con.close()
    finally:
        env.close()


# ---- item 5: raw phone numbers never appear in repr / dumps ---------------------------------------


def test_inbound_message_does_not_leak_number_or_text_in_repr_or_dumps() -> None:
    m = msg(text="PRIVATE QUESTION TEXT")
    for rendered in (repr(m), str(m), str(m.model_dump()), m.model_dump_json()):
        assert SENDER_A not in rendered and "15550000001" not in rendered
        assert "PRIVATE QUESTION TEXT" not in rendered
    assert m.sender_id == SENDER_A and m.text == "PRIVATE QUESTION TEXT"  # still readable in code


def test_inbound_message_validation_errors_do_not_echo_the_input() -> None:
    from datetime import UTC, datetime

    from pydantic import ValidationError

    with pytest.raises(ValidationError) as ei:
        InboundMessage(
            provider_message_id="x",
            sender_id="+15550000009" + "9" * 60,
            text="t",
            received_at=datetime.now(UTC),
        )
    assert "15550000009" not in str(ei.value)


def test_webhook_event_dataclasses_do_not_repr_raw_numbers() -> None:
    from datetime import UTC, datetime

    from myrabbi.transport.whatsapp import (
        ReceiptStatus,
        StatusEvent,
        UnsupportedInbound,
        UnsupportedKind,
    )

    now = datetime.now(UTC)
    ev = StatusEvent("w", ReceiptStatus.SENT, now, USER_A, None, None, None, None, None)
    un = UnsupportedInbound("w", USER_A, UnsupportedKind.IMAGE, now)
    assert USER_A not in repr(ev) and USER_A not in repr(un)


# ---- item 6: a send that raises never leaves the inbound id SENDING by accident --------------------


class RaisingTransport(MockWhatsAppTransport):
    def __init__(self, base: MockWhatsAppTransport, exc: BaseException) -> None:
        super().__init__(base._sealer, hasher=base._recipient_hasher)
        self.exc = exc
        self.attempts = 0

    def send(self, recipient_id: str, message: OutboundMessage) -> None:
        self.attempts += 1
        if self.exc is not None:
            raise self.exc
        super().send(recipient_id, message)


def _processor(
    hasher: UserIdHasher,
    deduper: InboundDeduper,
    stack: VerificationStack,
    transport: MockWhatsAppTransport,
    audit: AuditLog,
) -> MessageProcessor:
    return build(hasher, deduper, stack, transport, audit, Scripted(GOOD_DRAFT))


def test_a_send_that_provably_sent_nothing_becomes_failed_not_sending(
    hasher: UserIdHasher,
    deduper: InboundDeduper,
    stack: VerificationStack,
    transport: MockWhatsAppTransport,
    audit: AuditLog,
) -> None:
    refused = SendNotCompletedError("window_closed", _Report("refused"))
    flaky = RaisingTransport(transport, refused)
    p = _processor(hasher, deduper, stack, flaky, audit)
    assert p.handle(msg("wamid.f1")) is Outcome.ERROR
    assert deduper.state_of("wamid.f1") == "FAILED"
    assert deduper.failed_sends() == ["wamid.f1"] and deduper.unresolved_sends() == []


def test_a_failed_inbound_is_never_reprocessed_or_double_sent_by_redelivery(
    hasher: UserIdHasher,
    deduper: InboundDeduper,
    stack: VerificationStack,
    transport: MockWhatsAppTransport,
    audit: AuditLog,
) -> None:
    flaky = RaisingTransport(transport, SendNotCompletedError("x", _Report("refused")))
    p = _processor(hasher, deduper, stack, flaky, audit)
    p.handle(msg("wamid.f2"))
    flaky.exc = None  # type: ignore[assignment]
    sends_before = flaky.attempts
    assert p.handle(msg("wamid.f2")) is Outcome.DUPLICATE  # redelivery: no second processing
    assert flaky.attempts == sends_before and flaky.outbox == []


def test_an_operator_retry_of_a_failed_inbound_sends_exactly_once(
    hasher: UserIdHasher,
    deduper: InboundDeduper,
    stack: VerificationStack,
    transport: MockWhatsAppTransport,
    audit: AuditLog,
) -> None:
    flaky = RaisingTransport(transport, SendNotCompletedError("x", _Report("refused")))
    p = _processor(hasher, deduper, stack, flaky, audit)
    p.handle(msg("wamid.f3"))
    flaky.exc = None  # type: ignore[assignment]
    assert deduper.retry_failed("wamid.f3") is True
    assert deduper.retry_failed("wamid.f3") is False  # no longer FAILED: no second reopen
    assert p.handle(msg("wamid.f3")) is Outcome.DUPLICATE  # CLAIMED & fresh: still not re-run
    assert flaky.outbox == []


def test_an_ambiguous_send_failure_stays_sending_and_cannot_be_reopened(
    hasher: UserIdHasher,
    deduper: InboundDeduper,
    stack: VerificationStack,
    transport: MockWhatsAppTransport,
    audit: AuditLog,
) -> None:
    unknown = SendNotCompletedError("unknown_outcome", _Report("unresolved"))
    p = _processor(hasher, deduper, stack, RaisingTransport(transport, unknown), audit)
    p.handle(msg("wamid.f4"))
    assert deduper.state_of("wamid.f4") == "SENDING"
    assert deduper.unresolved_sends() == ["wamid.f4"] and deduper.failed_sends() == []
    assert deduper.retry_failed("wamid.f4") is False
    for exc in (RuntimeError("boom"), OSError("net")):
        p2 = _processor(hasher, deduper, stack, RaisingTransport(transport, exc), audit)
        p2.handle(msg(f"wamid.f5-{type(exc).__name__}"))
        assert deduper.state_of(f"wamid.f5-{type(exc).__name__}") == "SENDING"


def test_a_seal_failure_is_recorded_as_failed_because_nothing_was_sent(
    hasher: UserIdHasher,
    deduper: InboundDeduper,
    stack: VerificationStack,
    transport: MockWhatsAppTransport,
    audit: AuditLog,
) -> None:
    p = _processor(
        hasher, deduper, stack, RaisingTransport(transport, UnverifiedOutboundError("x")), audit
    )
    p.handle(msg("wamid.f6"))
    assert deduper.state_of("wamid.f6") == "FAILED"


def test_partial_delivery_is_not_marked_failed() -> None:
    assert SendNotCompletedError("x", _Report("failed", accepted=1)).nothing_sent is False
    assert SendNotCompletedError("x", _Report("failed", accepted=0)).nothing_sent is True
    assert SendNotCompletedError("x", _Report("unresolved")).nothing_sent is False
    assert SendNotCompletedError("x").nothing_sent is False


class _Report:
    def __init__(self, status: str, accepted: int = 0) -> None:
        self.status = status
        self.parts_accepted = accepted


# ---- item 8: emergency policy vs STOP and platform blocks -----------------------------------------

EMERGENCY_TEXT = "my father is not breathing and I need help"


@pytest.fixture
def env(tmp_path: Path) -> Iterator[Env]:
    e = make_env(tmp_path)
    yield e
    e.close()


def _post(env: Env, body: str, mid: str, number: str = USER_A) -> None:
    env.post(text_payload(mid=mid, body=body, sender=number))


def test_stopped_user_who_writes_an_emergency_gets_only_the_fixed_notice(env: Env) -> None:
    _post(env, "STOP", "wamid.S1")
    assert len(env.api.requests) == 1  # the single opt-out confirmation
    _post(env, EMERGENCY_TEXT, "wamid.S2")
    assert len(env.api.requests) == 2
    expected = env.replies.emergency_for("en")
    assert expected is not None and env.api.requests[-1].text == expected.text
    assert env.handled == []  # the message itself was never handed to the handler
    assert env.gateway.last_summary.emergency_referrals == 1


def test_stopped_user_non_emergency_text_stays_suppressed(env: Env) -> None:
    _post(env, "STOP", "wamid.S3")
    before = len(env.api.requests)
    _post(env, "what is the source of this passage", "wamid.S4")
    assert len(env.api.requests) == before and env.handled == []


def test_emergency_referral_to_a_stopped_user_is_idempotent_on_redelivery(env: Env) -> None:
    _post(env, "STOP", "wamid.S5")
    _post(env, EMERGENCY_TEXT, "wamid.S6")
    n = len(env.api.requests)
    _post(env, EMERGENCY_TEXT, "wamid.S6")  # Meta redelivery of the same message
    assert len(env.api.requests) == n


def test_platform_blocked_user_never_gets_anything_even_an_emergency_referral(env: Env) -> None:
    _post(env, "STOP", "wamid.B1")
    n = len(env.api.requests)
    env.post(status_payload("wamid.OUT1", "failed", recipient=USER_A, error_code=131050))
    assert env.state.consent_of(env.uid()).platform_blocked
    _post(env, EMERGENCY_TEXT, "wamid.B2")
    assert len(env.api.requests) == n
    assert env.gateway.last_summary.emergency_referrals == 0


def test_platform_blocked_user_who_never_sent_stop_also_gets_no_emergency_notice(env: Env) -> None:
    env.post(status_payload("wamid.OUT2", "failed", recipient=USER_B, error_code=130403))
    env.open_window(USER_B)
    notice = env.sealer.emergency_notice("en")
    report = env.transport.send_idempotent(USER_B, notice, "em-blocked")
    assert report.status is SendStatus.SUPPRESSED_BLOCKED and env.api.requests == []
    # ... and an ordinary answer is suppressed too
    assert env.transport.send_idempotent(USER_B, env.seal("hi", USER_B), "ans-blocked").status is (
        SendStatus.SUPPRESSED_BLOCKED
    )


def test_a_human_can_clear_a_platform_block(env: Env) -> None:
    env.post(status_payload("wamid.OUT3", "failed", recipient=USER_A, error_code=131050))
    env.open_window()
    assert env.state.clear_platform_block(env.uid()) is True
    assert env.state.clear_platform_block(env.uid()) is False
    assert (
        env.transport.send_idempotent(USER_A, env.seal("hi"), "after-clear").status
        is SendStatus.SENT
    )


def test_non_block_failure_codes_do_not_flag_the_user(env: Env) -> None:
    env.post(status_payload("wamid.OUT4", "failed", recipient=USER_A, error_code=131047))
    assert not env.state.consent_of(env.uid()).platform_blocked


def test_emergency_notice_reaches_a_stopped_user_but_ordinary_answers_do_not(env: Env) -> None:
    env.state.opt_out(env.uid())
    env.open_window()
    assert env.transport.send_idempotent(USER_A, env.seal("an answer"), "a1").status is (
        SendStatus.SUPPRESSED_OPT_OUT
    )
    assert env.transport.send_idempotent(
        USER_A, env.sealer.emergency_notice("en"), "e1"
    ).status is (SendStatus.SENT)


def test_a_dialog_cannot_pose_as_an_emergency_notice_to_a_stopped_user(env: Env) -> None:
    env.state.opt_out(env.uid())
    env.open_window()
    lookalike = env.sealer.dialog(env.sealer.emergency_notice("en").text)  # same text, no purpose
    assert env.transport.send_idempotent(USER_A, lookalike, "e2").status is (
        SendStatus.SUPPRESSED_OPT_OUT
    )


def test_emergency_notice_is_not_available_as_a_proactive_message_to_a_stopped_user(
    env: Env,
) -> None:
    env.state.opt_out(env.uid())
    r = env.transport.send_idempotent(
        USER_A, env.sealer.emergency_notice("en"), "e3", intent=SendIntent.PROACTIVE
    )
    assert r.status is SendStatus.SUPPRESSED_OPT_OUT


def test_hebrew_emergency_from_a_stopped_user_gets_the_hebrew_notice(env: Env) -> None:
    _post(env, "STOP", "wamid.H1")
    _post(env, "אבא שלי לא נושם וצריך עזרה דחופה", "wamid.H2")
    expected = env.replies.emergency_for("he")
    assert expected is not None
    assert env.api.requests[-1].text == expected.text


def test_safe_replies_reject_a_forged_emergency_entry() -> None:
    sealer = Sealer(b"k" * 32)
    base = SafeReplies.build(sealer.dialog, sealer.emergency_notice)
    bad = replace(base, emergency={"en": sealer.dialog("looks like an emergency notice")})
    with pytest.raises(UnverifiedOutboundError):
        bad.verify_all(sealer.verifier())


def test_platform_block_flag_survives_restart_and_is_erased_with_the_user(tmp_path: Path) -> None:
    e1 = make_env(tmp_path)
    e1.post(status_payload("wamid.OUT5", "failed", recipient=USER_A, error_code=131050))
    e1.close()
    e2 = make_env(tmp_path)
    try:
        assert e2.state.consent_of(e2.uid()).platform_blocked
        from myrabbi.privacy import UserContext

        e2.gateway.erase_user(UserContext(e2.uid()))
        assert not e2.state.consent_of(e2.uid()).platform_blocked
    finally:
        e2.close()


def test_failed_status_with_a_block_code_is_recorded_without_http_calls(env: Env) -> None:
    env.api.queue(http_error(500))  # would be consumed by any accidental send
    env.post(status_payload("wamid.OUT6", "failed", recipient=USER_A, error_code=131050))
    assert env.api.requests == []


# ---- item 9: dialog length cap ---------------------------------------------------------------------


def test_sealer_dialog_refuses_over_long_or_empty_text() -> None:
    s = Sealer(b"k" * 32)
    assert s.dialog("x" * MAX_DIALOG_CHARS).kind == "notice"
    for bad in ("x" * (MAX_DIALOG_CHARS + 1), "", "   \n"):
        with pytest.raises(SealRefusedError):
            s.dialog(bad)
    assert issubclass(SealRefusedError, FailClosedError)


# ---- item 10: phone-number normalisation ----------------------------------------------------------------


@pytest.mark.parametrize(
    "spelling",
    [
        "+15550000001",
        "15550000001",
        " +15550000001 ",
        "+1 555 000 0001",
        "+1-555-000-0001",
        "+1.555.000.0001",
        "+1 (555) 000-0001",
        "1 (555) 000-0001",
        "1.555.000.0001",
    ],
)
def test_all_spellings_of_one_number_hash_to_the_same_user(spelling: str) -> None:
    assert HASHER.context_for(spelling).user_id == uid("+15550000001")


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "abc",
        "12345",
        "+",
        "++15550000001",
        "1555+0000001",
        "(555",
        "555)",
        "((555)) 000-0001",
        "(555)(000) 0001",
        "+1 (555 000-0001",
        "() 555 000 0001",
        "+1 (5a5) 000 0001",
        "+44 (0) 20 7946 0958",  # trunk prefix: dialled or not? ambiguous -> refused
        "-15550000001",
        ".15550000001",
        "15550000001-",
        "15550000001.",
        "+1 555 000 0001 ext 5",
        "1" * 21,
        "+1 ٥٥٥ 000 0001",  # non-ASCII digits
    ],
)
def test_ambiguous_or_malformed_numbers_fail_closed(bad: str) -> None:
    with pytest.raises(FailClosedError):
        HASHER.context_for(bad)


# ---- item 12: the two CostGuard classes no longer share a name --------------------------------------------


def test_the_whatsapp_cost_guard_has_its_own_name() -> None:
    import myrabbi.transport.whatsapp as wa
    from myrabbi.routing.cost import CostGuard as RoutingCostGuard

    assert WhatsAppCostGuard.__module__ != RoutingCostGuard.__module__
    assert WhatsAppCostGuard.__name__ == "WhatsAppCostGuard"
    assert not hasattr(wa, "CostGuard")
