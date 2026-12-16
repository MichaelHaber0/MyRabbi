"""Gateway end-to-end (local fakes only): dedupe, unsupported types, consent, receipts."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from myrabbi.pipeline import MessageProcessor, Outcome
from myrabbi.transport import InboundDeduper, InboundMessage
from myrabbi.transport.whatsapp import PartState, UnsupportedKind
from myrabbi.validation import NoticeKind
from myrabbi.verification.wiring import VerificationStack
from tests.conftest import PINS
from tests.test_whatsapp_support import (
    NOW,
    T0,
    USER_A,
    USER_B,
    Env,
    http_error,
    load_fixture,
    make_env,
    status_payload,
    text_payload,
)


@pytest.fixture
def env(tmp_path: Path) -> Iterator[Env]:
    e = make_env(tmp_path)
    yield e
    e.close()


def sent_texts(env: Env) -> list[str]:
    return env.api.texts


# ---- happy path / dedupe / ordering ------------------------------------------------------------


def test_text_reaches_handler_unmodified_and_answer_is_sent(env: Env) -> None:
    resp = env.post(load_fixture("text_basic.json"))
    assert resp.status == 200
    (m,) = env.handled
    assert (m.provider_message_id, m.sender_id) == ("wamid.FIXTURE_TEXT1", USER_A)
    assert m.text == "Does it come in another color?"
    assert sent_texts(env) == ["SYNTHETIC ANSWER"]
    assert env.deduper.state_of("wamid.FIXTURE_TEXT1") == "DONE"


def test_unicode_text_reaches_handler_byte_for_byte(env: Env) -> None:
    text = "שלום \N{RIGHT-TO-LEFT OVERRIDE}abc\N{POP DIRECTIONAL FORMATTING} x\N{ZERO WIDTH SPACE}y \N{GRINNING FACE}"
    env.post(text_payload(body=text, ts=T0))
    assert env.handled[0].text == text


def test_webhook_redelivery_is_deduplicated(env: Env) -> None:
    body = load_fixture("text_basic.json")
    for _ in range(3):
        assert env.post(body).status == 200
    assert len(env.handled) == 1 and len(env.api.requests) == 1


def test_redelivery_with_reserialised_bytes_is_still_deduplicated_by_message_id(env: Env) -> None:
    env.post(text_payload(mid="wamid.R1", ts=T0))
    env.post(text_payload(mid="wamid.R1", ts=T0, body="hello"))  # different bytes, same id
    assert len(env.handled) == 1


def test_duplicate_within_a_single_payload_processed_once(env: Env) -> None:
    dup = {
        "from": USER_A,
        "id": "wamid.IN1",
        "timestamp": str(int(T0)),
        "type": "text",
        "text": {"body": "hello"},
    }
    env.post(text_payload(mid="wamid.IN1", extra_messages=[dup]))
    assert len(env.handled) == 1 and env.gateway.last_summary.duplicates == 1


def test_stuck_claimed_message_can_be_reclaimed_only_when_nothing_was_sent(env: Env) -> None:
    # CLAIMED (never reached SENDING) is retried after stale_after_s; SENDING never is.
    assert env.deduper.claim("wamid.STUCK")
    env.clock.advance(400)
    assert env.deduper.claim("wamid.STUCK")
    env.deduper.mark_sending("wamid.STUCK")
    env.clock.advance(4000)
    assert not env.deduper.claim("wamid.STUCK")


def test_multi_entry_payload_processed_in_order_for_two_users(env: Env) -> None:
    env.state.touch_inbound(env.uid(USER_B), env.clock())
    env.post(load_fixture("multi_entry.json"))
    assert [m.text for m in env.handled] == ["first", "second", "third"]
    assert env.gateway.last_summary.processed == 3
    assert len(env.api.requests) == 3


def test_malformed_signed_payload_is_rejected_with_no_side_effects(env: Env) -> None:
    for raw in (
        b"{not json",
        b'{"object":"page","entry":[]}',
        b'{"object":"whatsapp_business_account"}',
    ):
        assert env.post(raw).status == 400
    assert env.handled == [] and env.api.requests == []


def test_oversized_body_rejected_before_signature_work(tmp_path: Path) -> None:
    e = make_env(tmp_path, cfg_overrides={"max_body_bytes": 512})
    assert e.gateway.handle_post({}, b"x" * 600).status == 413
    e.close()


def test_payload_for_another_phone_number_is_ignored(env: Env) -> None:
    assert env.post(load_fixture("other_number.json")).status == 200
    assert env.handled == [] and env.api.requests == []


def test_stale_replayed_message_is_dropped(env: Env) -> None:
    old = text_payload(mid="wamid.OLD", ts=NOW - 30 * 86400)
    assert env.post(old).status == 200
    assert env.handled == [] and env.gateway.last_summary.dropped_stale == 1


def test_bsuid_only_sender_is_dropped_without_reply(env: Env) -> None:
    assert env.post(load_fixture("bsuid_only.json")).status == 200
    assert env.handled == [] and env.api.requests == []
    assert env.gateway.last_summary.dropped_malformed == 1


def test_handler_exception_returns_5xx_and_redelivery_is_not_reprocessed(tmp_path: Path) -> None:
    calls: list[str] = []

    def boom(_env: Env, msg: InboundMessage) -> None:
        calls.append(msg.provider_message_id)
        raise RuntimeError("boom with PRIVATE-TEXT")

    e = make_env(tmp_path, handler=boom)
    assert e.post(text_payload(mid="wamid.B1")).status == 500
    assert e.post(text_payload(mid="wamid.B1")).status == 200  # redelivery: at-most-once
    assert calls == ["wamid.B1"]
    e.close()


# ---- unsupported types ------------------------------------------------------------------------


def test_unsupported_types_get_fixed_reply_and_never_reach_handler(env: Env) -> None:
    resp = env.post(load_fixture("unsupported_types.json"))
    assert resp.status == 200 and env.handled == []
    replies = sent_texts(env)
    # image, audio, location, button, interactive, unknown -> 6 replies; reaction + system silent
    assert replies == [env.replies.unsupported_type.text] * 6
    assert env.gateway.last_summary.unsupported_silent == 2
    joined = " ".join(replies)
    for marker in ("CAPTION", "BUTTON TEXT", "INTERACTIVE TITLE", "LOCATION NAME", "SYSTEM BODY"):
        assert marker not in joined


def test_unsupported_reply_is_idempotent_across_redelivery(env: Env) -> None:
    body = load_fixture("unsupported_types.json")
    env.post(body)
    n = len(env.api.requests)
    env.post(body)
    assert len(env.api.requests) == n


def test_oversized_text_gets_oversized_notice_not_truncated_processing(env: Env) -> None:
    env.post(text_payload(mid="wamid.BIG", body="x" * (env.cfg.max_inbound_text_chars + 1)))
    assert env.handled == [] and sent_texts(env) == [env.replies.oversized.text]


def test_unsupported_from_opted_out_user_is_silent(env: Env) -> None:
    env.state.opt_out(env.uid())
    env.post(load_fixture("unsupported_types.json"))
    assert env.api.requests == []


# ---- consent / opt-out ------------------------------------------------------------------------


def _say(env: Env, text: str, mid: str, number: str = USER_A) -> None:
    env.post(text_payload(mid=mid, body=text, sender=number, ts=env.clock()))


def test_stop_suppresses_everything_after_a_single_confirmation(env: Env) -> None:
    _say(env, "STOP", "wamid.S1")
    assert sent_texts(env) == [env.replies.opt_out_confirmation.text]
    assert env.state.consent_of(env.uid()).opted_out and env.handled == []
    _say(env, "What is the source?", "wamid.S2")  # a question after STOP: no answer
    _say(env, "STOP", "wamid.S3")  # repeated STOP: no second confirmation
    assert len(env.api.requests) == 1 and env.handled == []
    assert env.gateway.last_summary.suppressed == 0  # S3 was a (silent) repeat opt-out


@pytest.mark.parametrize(
    "word", ["stop", "Unsubscribe", "הפסק", "הסר אותי", "STOP!", "\N{OCTAGONAL SIGN} stop"]
)
def test_opt_out_keywords_work(env: Env, word: str) -> None:
    _say(env, word, "wamid.K1")
    assert env.state.consent_of(env.uid()).opted_out


def test_sentence_containing_stop_is_not_an_opt_out(env: Env) -> None:
    _say(env, "please do not stop explaining the passage", "wamid.N1")
    assert not env.state.consent_of(env.uid()).opted_out and len(env.handled) == 1


def test_opt_out_is_persistent_across_restart(tmp_path: Path) -> None:
    e1 = make_env(tmp_path)
    _say(e1, "STOP", "wamid.P1")
    e1.close()
    e2 = make_env(tmp_path)
    assert e2.state.consent_of(e2.uid()).opted_out
    e2.state.touch_inbound(e2.uid(), e2.clock())
    assert e2.transport.send_idempotent(USER_A, e2.seal("hi"), "post-restart").reason == "opted_out"
    assert e2.api.requests == []
    e2.close()


def test_opt_out_is_per_user(env: Env) -> None:
    _say(env, "STOP", "wamid.U1")
    _say(env, "hello", "wamid.U2", number=USER_B)
    assert [m.sender_id for m in env.handled] == [USER_B]


def test_start_resumes_service_after_opt_out(env: Env) -> None:
    _say(env, "STOP", "wamid.R1")
    _say(env, "START", "wamid.R2")
    assert not env.state.consent_of(env.uid()).opted_out
    assert sent_texts(env)[-1] == env.replies.resume_confirmation.text
    _say(env, "a question", "wamid.R3")
    assert [m.text for m in env.handled] == ["a question"]


def test_start_from_a_user_who_never_opted_out_is_a_normal_message(env: Env) -> None:
    _say(env, "START", "wamid.R4")
    assert [m.text for m in env.handled] == ["START"]


def test_opt_out_is_audited_by_hash_only(env: Env) -> None:
    _say(env, "STOP", "wamid.A1")
    events = env.audit.events()
    consent = [e for e in events if e["kind"] == "wa_consent"]
    assert consent and consent[0]["user_hash"] == env.uid()
    assert USER_A not in str(events)


def test_proactive_opt_in_is_revoked_by_opt_out_and_cannot_be_set_while_opted_out(env: Env) -> None:
    uid = env.uid()
    assert env.state.set_proactive_opt_in(uid, True)
    _say(env, "STOP", "wamid.O1")
    assert not env.state.consent_of(uid).proactive_opt_in
    assert not env.state.set_proactive_opt_in(uid, True)


# ---- receipts / out-of-order ------------------------------------------------------------------


def _status(env: Env, mid: str, status: str, **kw: object) -> None:
    assert env.post(status_payload(mid, status, **kw)).status == 200  # type: ignore[arg-type]


def test_receipts_progress_sent_delivered_read(env: Env) -> None:
    for st in ("sent", "delivered", "read"):
        _status(env, "wamid.OUT", st)
        assert env.state.receipt("wamid.OUT") == (st, None)


def test_out_of_order_receipts_never_regress(env: Env) -> None:
    _status(env, "wamid.OUT", "read")
    _status(env, "wamid.OUT", "sent")
    _status(env, "wamid.OUT", "delivered")
    assert env.state.receipt("wamid.OUT") == ("read", None)


def test_duplicate_receipt_is_a_noop(env: Env) -> None:
    _status(env, "wamid.OUT", "delivered")
    _status(env, "wamid.OUT", "delivered")
    assert env.gateway.last_summary.statuses_recorded == 0


def test_late_sent_never_replaces_failed_but_delivery_proof_does(env: Env) -> None:
    _status(env, "wamid.OUT", "failed", error_code=131047)
    _status(env, "wamid.OUT", "sent")
    assert env.state.receipt("wamid.OUT") == ("failed", 131047)
    _status(env, "wamid.OUT", "delivered")
    assert env.state.receipt("wamid.OUT") == ("delivered", None)
    _status(env, "wamid.OUT", "failed", error_code=131047)  # cannot undo proof of delivery
    assert env.state.receipt("wamid.OUT") == ("delivered", None)


def test_failed_receipt_records_error_code(env: Env) -> None:
    _status(env, "wamid.OUT", "failed", error_code=131026)
    assert env.state.receipt("wamid.OUT") == ("failed", 131026)


def test_receipts_attach_to_outbound_parts(env: Env) -> None:
    env.open_window()
    env.transport.send_idempotent(USER_A, env.seal("hi"), "rcp1")
    _status(env, "wamid.FAKE1", "delivered", callback="rcp1:1")
    _status(env, "wamid.FAKE1", "read", callback="rcp1:1")
    view = env.state.outbound("rcp1")
    assert view is not None and view.parts[0].state is PartState.ACCEPTED
    assert env.state.receipt("wamid.FAKE1") == ("read", None)


def test_status_before_send_bookkeeping_race_is_reconciled(env: Env) -> None:
    _status(env, "wamid.FAKE1", "sent", callback="race1:1")  # arrives before our own record
    env.open_window()
    env.transport.send_idempotent(USER_A, env.seal("hi"), "race1")
    assert env.state.receipt("wamid.FAKE1") == ("sent", None)


def test_billable_pricing_in_a_status_trips_the_kill_switch_and_blocks_sends(env: Env) -> None:
    env.post(load_fixture("status_billable.json"))
    assert env.guard.tripped and env.gateway.last_summary.charges_reported == 1
    env.open_window()
    r = env.transport.send_idempotent(USER_A, env.seal("hi"), "ks1")
    assert r.reason == "cost:kill_switch" and env.api.requests == []


def test_free_tier_pricing_does_not_trip_the_kill_switch(env: Env) -> None:
    env.post(load_fixture("status_free_tier.json"))
    assert not env.guard.tripped


def test_status_webhook_for_other_phone_number_ignored(env: Env) -> None:
    doc = status_payload("wamid.OUT", "sent")
    doc["entry"][0]["changes"][0]["value"]["metadata"]["phone_number_id"] = "999999999999"
    env.post(doc)
    assert env.state.receipt("wamid.OUT") is None


# ---- logging hygiene ---------------------------------------------------------------------------


def test_logs_contain_no_numbers_or_text_across_a_full_session(
    env: Env, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    private_text = "PRIVATE-QUESTION-TEXT-12345"
    _say(env, private_text, "wamid.L1")
    env.post(load_fixture("unsupported_types.json"))
    _say(env, "STOP", "wamid.L2")
    env.api.queue(http_error(500))
    env.post(b"{broken " + private_text.encode())
    env.gateway.handle_post({}, b"unsigned " + private_text.encode())
    assert caplog.records
    for needle in (USER_A, USER_B, private_text, "SYNTHETIC ANSWER", "16505551234"):
        assert needle not in caplog.text
    assert USER_A not in env.audit.path.read_text()


# ---- integration with the real MessageProcessor -----------------------------------------------


def test_real_message_processor_through_the_adapter(
    tmp_path: Path, stack: VerificationStack, sealer: object
) -> None:
    from myrabbi.audit import AuditLog
    from myrabbi.validation import Sealer

    assert isinstance(sealer, Sealer)
    inner = InboundDeduper(tmp_path / "proc-dedupe.db")
    proc_audit = AuditLog(tmp_path / "proc-audit.jsonl")
    holder: dict[str, Outcome] = {}

    def run(_env: Env, msg: InboundMessage) -> None:
        proc = MessageProcessor(
            hasher=_env.hasher,
            deduper=inner,
            verifier=stack.verifier,
            authorizer=stack.authorizer,
            pins=PINS,
            transport=_env.transport,
            audit=proc_audit,
        )
        outcome = proc.handle(msg)
        holder["outcome"] = outcome

    e = make_env(tmp_path / "wa", handler=run, sealer=sealer)
    e.post(text_payload(mid="wamid.E2E1", body="What is the source?", ts=T0))
    assert holder["outcome"] is Outcome.ABSTAINED
    abstain = sealer.notice(NoticeKind.ABSTAIN).text
    assert e.api.texts == [abstain]
    e.post(text_payload(mid="wamid.E2E1", body="What is the source?", ts=T0))  # redelivery
    assert len(e.api.requests) == 1
    # processor-level notices obey the adapter's opt-out
    e.post(text_payload(mid="wamid.E2E2", body="STOP", ts=T0))
    e.post(text_payload(mid="wamid.E2E3", body="What is the source?", ts=T0))
    assert e.api.texts[1:] == [e.replies.opt_out_confirmation.text]
    e.close()
    inner.close()


def test_unsupported_kind_enum_covers_all_documented_types() -> None:
    assert {
        "image",
        "audio",
        "video",
        "document",
        "sticker",
        "location",
        "contacts",
        "reaction",
        "button",
        "interactive",
        "system",
    } <= {k.value for k in UnsupportedKind}
