"""Inbound parsing: text, unsupported types, Unicode, limits, malformed input (fail closed)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

import pytest

from myrabbi.transport.whatsapp import (
    ReceiptStatus,
    UnsupportedKind,
    WebhookRejectedError,
    parse_webhook,
)
from tests.test_whatsapp_support import (
    NOW,
    T0,
    load_fixture,
    make_config,
    status_payload,
    text_payload,
    to_body,
    wrap_value,
)

CFG = make_config()
DT_NOW = datetime.fromtimestamp(NOW, UTC)


def parse(doc: object | bytes, cfg: Any = CFG) -> Any:
    raw = doc if isinstance(doc, bytes) else to_body(doc)
    return parse_webhook(raw, cfg, DT_NOW)


def test_basic_text_message_maps_to_inbound_message() -> None:
    p = parse(load_fixture("text_basic.json"))
    (m,) = p.texts
    assert m.provider_message_id == "wamid.FIXTURE_TEXT1"
    assert m.sender_id == "16505551234"
    assert m.text == "Does it come in another color?"
    assert m.received_at == datetime.fromtimestamp(T0, UTC)
    assert p.unsupported == () and p.statuses == ()


def test_unicode_passes_through_unmodified() -> None:
    p = parse(load_fixture("text_unicode.json"))
    (m,) = p.texts
    want = json.loads(load_fixture("text_unicode.json"))["entry"][0]["changes"][0]["value"][
        "messages"
    ][0]["text"]["body"]
    assert m.text == want  # byte-for-byte what JSON decoding produced
    for ch in (
        "\N{RIGHT-TO-LEFT OVERRIDE}",
        "\N{POP DIRECTIONAL FORMATTING}",
        "\N{ZERO WIDTH SPACE}",
        "\N{ZERO WIDTH JOINER}",
        "\N{GRINNING FACE}",
        "\N{COMBINING ACUTE ACCENT}",
        "שלום",
    ):
        assert ch in m.text


def test_multiple_entries_changes_and_messages() -> None:
    p = parse(load_fixture("multi_entry.json"))
    assert [m.text for m in p.texts] == ["first", "second", "third"]
    assert p.ignored_changes == 1  # the account_update change is ignored, not parsed
    assert {m.sender_id for m in p.texts} == {"16505551234", "16505559999"}


def test_unsupported_types_never_become_text() -> None:
    p = parse(load_fixture("unsupported_types.json"))
    assert p.texts == ()
    kinds = {u.provider_message_id: u.kind for u in p.unsupported}
    assert kinds == {
        "wamid.FIXTURE_U_IMG": UnsupportedKind.IMAGE,
        "wamid.FIXTURE_U_AUD": UnsupportedKind.AUDIO,
        "wamid.FIXTURE_U_LOC": UnsupportedKind.LOCATION,
        "wamid.FIXTURE_U_REA": UnsupportedKind.REACTION,
        "wamid.FIXTURE_U_BTN": UnsupportedKind.BUTTON,
        "wamid.FIXTURE_U_INT": UnsupportedKind.INTERACTIVE,
        "wamid.FIXTURE_U_SYS": UnsupportedKind.SYSTEM,
        "wamid.FIXTURE_U_NEW": UnsupportedKind.UNKNOWN,
    }
    dumped = repr(p)
    for marker in ("CAPTION", "BUTTON TEXT", "INTERACTIVE TITLE", "SYSTEM BODY", "LOCATION NAME"):
        assert marker not in dumped


def test_status_events_parsed() -> None:
    for name, status in (
        ("sent", ReceiptStatus.SENT),
        ("delivered", ReceiptStatus.DELIVERED),
        ("read", ReceiptStatus.READ),
    ):
        (ev,) = parse(load_fixture(f"status_{name}.json")).statuses
        assert ev.status is status and ev.recipient_id == "16505551234"
    (failed,) = parse(load_fixture("status_failed.json")).statuses
    assert failed.status is ReceiptStatus.FAILED and failed.error_code == 131047


def test_status_pricing_and_callback_data_parsed() -> None:
    doc = status_payload(
        "wamid.O",
        "sent",
        callback="out1:2",
        pricing={"billable": True, "type": "regular", "category": "marketing"},
    )
    (ev,) = parse(doc).statuses
    assert (ev.callback_data, ev.pricing_billable, ev.pricing_type) == ("out1:2", True, "regular")


def test_other_phone_number_id_is_ignored_for_account_isolation() -> None:
    p = parse(load_fixture("other_number.json"))
    assert p.texts == () and p.ignored_foreign_number == 1


def test_bsuid_only_sender_is_dropped_not_guessed() -> None:
    p = parse(load_fixture("bsuid_only.json"))
    assert p.texts == () and p.dropped_malformed == 1


def test_oversized_text_becomes_unsupported_not_truncated() -> None:
    p = parse(text_payload(body="x" * (CFG.max_inbound_text_chars + 1)))
    assert p.texts == ()
    assert [u.kind for u in p.unsupported] == [UnsupportedKind.OVERSIZED]
    ok = parse(text_payload(body="x" * CFG.max_inbound_text_chars))
    assert len(ok.texts[0].text) == CFG.max_inbound_text_chars


def test_body_larger_than_limit_rejected() -> None:
    cfg = make_config(max_body_bytes=1024)
    with pytest.raises(WebhookRejectedError) as ei:
        parse(b" " * 2000, cfg)
    assert ei.value.reason == "body_too_large"


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"not json",
        b"{",
        b'{"object": "whatsapp_business_account", "entry": [',
        b"\xff\xfe\x00",
        b"[]",
        b"null",
        b'"str"',
        b"123",
        b'{"object":"page","entry":[]}',
        b'{"object":"whatsapp_business_account"}',
        b'{"object":"whatsapp_business_account","entry":{}}',
        b'{"object":"whatsapp_business_account","entry":[1]}',
        b'{"object":"whatsapp_business_account","entry":[{"changes":{}}]}',
        b'{"object":"whatsapp_business_account","entry":[{"changes":[5]}]}',
        b'{"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages","value":5}]}]}',
        b'{"object":"whatsapp_business_account","entry":[],"x":NaN}',
        b"[" * 100000,
        b'{"a":' * 5000,
    ],
)
def test_malformed_structure_fails_closed(raw: bytes) -> None:
    with pytest.raises(WebhookRejectedError):
        parse(raw)


def test_rejection_carries_reason_code_only_no_body_text(caplog: pytest.LogCaptureFixture) -> None:
    secret_text = "PRIVATE-QUESTION-TEXT-XYZ"
    structurally_bad = (
        '{"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages",'
        '"value":{"metadata":{"phone_number_id":"106540352242922"},"messages":"'
        + secret_text
        + '"}}]}]}'
    ).encode()
    broken_json = ('{"text": "' + secret_text + '", ').encode()
    caplog.set_level(logging.DEBUG)
    for raw in (structurally_bad, broken_json):
        with pytest.raises(WebhookRejectedError) as ei:
            parse(raw)
        assert secret_text not in str(ei.value) and secret_text not in repr(ei.value)
        assert ei.value.__cause__ is None
        assert ei.value.__context__ is None or ei.value.__suppress_context__
    assert secret_text not in caplog.text


def test_too_many_events_rejected() -> None:
    cfg = make_config(max_events_per_payload=3)
    extra = [
        {
            "from": "16505551234",
            "id": f"wamid.E{i}",
            "timestamp": str(int(T0)),
            "type": "text",
            "text": {"body": "x"},
        }
        for i in range(5)
    ]
    with pytest.raises(WebhookRejectedError) as ei:
        parse(text_payload(extra_messages=extra), cfg)
    assert ei.value.reason == "too_many_events"


@pytest.mark.parametrize(
    "msg",
    [
        {
            "id": "wamid.A",
            "type": "text",
            "timestamp": str(int(T0)),
            "text": {"body": "x"},
        },  # no from
        {"from": "16505551234", "type": "text", "timestamp": str(int(T0)), "text": {"body": "x"}},
        {"from": "16505551234", "id": "wamid.A", "type": "text", "text": {"body": "x"}},  # no ts
        {
            "from": "not-a-number",
            "id": "wamid.A",
            "type": "text",
            "timestamp": str(int(T0)),
            "text": {"body": "x"},
        },
        {
            "from": "16505551234",
            "id": "wamid.A",
            "type": "text",
            "timestamp": "abc",
            "text": {"body": "x"},
        },
        {"from": "16505551234", "id": "wamid.A", "type": "text", "timestamp": str(int(T0))},
        {
            "from": "16505551234",
            "id": "wamid.A",
            "type": "text",
            "timestamp": str(int(T0)),
            "text": {"body": 5},
        },
        {
            "from": "16505551234",
            "id": "wamid.A",
            "type": "text",
            "timestamp": str(int(T0)),
            "text": {"body": "   "},
        },
        {
            "from": "16505551234",
            "id": "",
            "type": "text",
            "timestamp": str(int(T0)),
            "text": {"body": "x"},
        },
        {
            "from": "16505551234",
            "id": "i" * 257,
            "type": "text",
            "timestamp": str(int(T0)),
            "text": {"body": "x"},
        },
        {
            "from": 16505551234,
            "id": "wamid.A",
            "type": "text",
            "timestamp": str(int(T0)),
            "text": {"body": "x"},
        },
        "just a string",
        None,
    ],
)
def test_individual_malformed_message_is_dropped_and_counted(msg: object) -> None:
    doc = wrap_value(
        {
            "messaging_product": "whatsapp",
            "metadata": {"phone_number_id": CFG.phone_number_id},
            "messages": [
                msg,
                {
                    "from": "16505551234",
                    "id": "wamid.GOOD",
                    "timestamp": str(int(T0)),
                    "type": "text",
                    "text": {"body": "kept"},
                },
            ],
        }
    )
    p = parse(doc)
    assert [m.provider_message_id for m in p.texts] == ["wamid.GOOD"]
    assert p.dropped_malformed == 1


def test_lone_surrogate_text_is_dropped() -> None:
    raw = (
        b'{"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages",'
        b'"value":{"metadata":{"phone_number_id":"106540352242922"},"messages":[{"from":'
        b'"16505551234","id":"wamid.S","timestamp":"1749416383","type":"text","text":'
        b'{"body":"a\\ud800b"}}]}}]}]}'
    )
    p = parse(raw)
    assert p.texts == () and p.dropped_malformed == 1


def test_stale_and_future_messages_dropped() -> None:
    old = parse(text_payload(ts=NOW - CFG.max_inbound_age_s - 10))
    future = parse(text_payload(ts=NOW + CFG.max_future_skew_s + 10))
    fresh = parse(text_payload(ts=NOW - 3600))
    assert old.texts == () and old.dropped_stale == 1
    assert future.texts == () and future.dropped_stale == 1
    assert len(fresh.texts) == 1


def test_unknown_status_value_is_dropped() -> None:
    p = parse(status_payload("wamid.O", "teleported"))
    assert p.statuses == () and p.dropped_malformed == 1


def test_failed_status_without_code_still_failed() -> None:
    (ev,) = parse(status_payload("wamid.O", "failed")).statuses
    assert ev.status is ReceiptStatus.FAILED and ev.error_code == 0


def test_boolean_is_not_accepted_as_timestamp_or_code() -> None:
    doc = status_payload("wamid.O", "failed")
    st = doc["entry"][0]["changes"][0]["value"]["statuses"][0]
    st["errors"] = [{"code": True}]
    (ev,) = parse(doc).statuses
    assert ev.error_code == 0
