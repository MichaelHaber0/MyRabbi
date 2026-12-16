"""Inbound webhook parsing. Pure and fail-closed: no I/O, no logging, no message text in errors.

Payload shape modelled (see docs/WHATSAPP_ADAPTER.md for the exact field list), taken from
Meta's public webhook reference pages read on 2026-12-16:
``object`` / ``entry[].changes[].{field,value}``; ``value.metadata.phone_number_id``;
``value.messages[].{id,from,timestamp,type,text.body}``;
``value.statuses[].{id,status,timestamp,recipient_id,biz_opaque_callback_data,errors[].code,
pricing.{billable,type,category}}``.
Live behaviour is UNVERIFIED (no account, no network call was made to Meta by this code).

Rules:
* Only ``type == "text"`` bodies are ever turned into :class:`InboundMessage`. Captions, button
  titles, interactive replies, locations etc. are NEVER read as text.
* Message text is passed through byte-for-byte as decoded from JSON (Hebrew, bidi controls,
  zero-width, emoji): this module does not normalise, strip or case-fold it.
* A structurally invalid payload is rejected as a whole; a single malformed item inside a valid
  payload is dropped and counted.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from myrabbi.transport.base import InboundMessage
from myrabbi.transport.whatsapp.config import WhatsAppConfig
from myrabbi.transport.whatsapp.errors import WebhookRejectedError

_PHONE = re.compile(r"\+?[0-9]{6,20}")
_DIGITS = re.compile(r"[0-9]{1,12}")
_CALLBACK_MAX = 512


class UnsupportedKind(StrEnum):
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    DOCUMENT = "document"
    STICKER = "sticker"
    LOCATION = "location"
    CONTACTS = "contacts"
    REACTION = "reaction"
    BUTTON = "button"
    INTERACTIVE = "interactive"
    SYSTEM = "system"
    ORDER = "order"
    UNSUPPORTED = "unsupported"
    OVERSIZED = "oversized-text"
    UNKNOWN = "unknown"


_KIND_BY_TYPE: dict[str, UnsupportedKind] = {
    "image": UnsupportedKind.IMAGE,
    "audio": UnsupportedKind.AUDIO,
    "voice": UnsupportedKind.AUDIO,
    "video": UnsupportedKind.VIDEO,
    "document": UnsupportedKind.DOCUMENT,
    "sticker": UnsupportedKind.STICKER,
    "location": UnsupportedKind.LOCATION,
    "contacts": UnsupportedKind.CONTACTS,
    "reaction": UnsupportedKind.REACTION,
    "button": UnsupportedKind.BUTTON,
    "interactive": UnsupportedKind.INTERACTIVE,
    "system": UnsupportedKind.SYSTEM,
    "order": UnsupportedKind.ORDER,
    "unsupported": UnsupportedKind.UNSUPPORTED,
}
# Types that must not trigger a user-visible reply (they are not a user asking something).
SILENT_KINDS = frozenset({UnsupportedKind.REACTION, UnsupportedKind.SYSTEM})


class ReceiptStatus(StrEnum):
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    PLAYED = "played"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class UnsupportedInbound:
    provider_message_id: str
    sender_id: str = field(repr=False)  # raw number: never in repr/logs (B-028 item 5)
    kind: UnsupportedKind
    received_at: datetime


@dataclass(frozen=True, slots=True)
class StatusEvent:
    provider_message_id: str
    status: ReceiptStatus
    timestamp: datetime
    recipient_id: str | None = field(repr=False)  # raw number: never in repr/logs
    callback_data: str | None
    error_code: int | None
    pricing_billable: bool | None
    pricing_type: str | None
    pricing_category: str | None


@dataclass(frozen=True, slots=True)
class ParsedWebhook:
    texts: tuple[InboundMessage, ...]
    unsupported: tuple[UnsupportedInbound, ...]
    statuses: tuple[StatusEvent, ...]
    dropped_malformed: int = 0
    dropped_stale: int = 0
    ignored_changes: int = 0
    ignored_foreign_number: int = 0


def _reject(reason: str) -> WebhookRejectedError:
    return WebhookRejectedError(reason)


def _decode(raw: bytes) -> object:
    def _no_constants(_name: str) -> object:
        raise ValueError("non-finite number")

    try:
        text = raw.decode("utf-8")
        return json.loads(text, parse_constant=_no_constants)
    except (UnicodeDecodeError, ValueError, RecursionError):
        # ``from None``: never chain the decoder error, whose ``.doc`` holds the body.
        raise _reject("malformed_json") from None


def _has_lone_surrogate(s: str) -> bool:
    try:
        s.encode("utf-8")
    except UnicodeEncodeError:
        return True
    return False


def _ts(value: object) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, str | int):
        return None
    sval = str(value)
    if not _DIGITS.fullmatch(sval):
        return None
    try:
        return datetime.fromtimestamp(int(sval), UTC)
    except (OverflowError, OSError, ValueError):
        return None


def parse_webhook(raw: bytes, cfg: WhatsAppConfig, now: datetime) -> ParsedWebhook:
    """Parse an ALREADY SIGNATURE-VERIFIED body. Raises :class:`WebhookRejectedError`."""
    if len(raw) > cfg.max_body_bytes:
        raise _reject("body_too_large")
    doc = _decode(raw)
    if not isinstance(doc, dict) or doc.get("object") != "whatsapp_business_account":
        raise _reject("wrong_object")
    entries = doc.get("entry")
    if not isinstance(entries, list):
        raise _reject("bad_structure")

    texts: list[InboundMessage] = []
    unsupported: list[UnsupportedInbound] = []
    statuses: list[StatusEvent] = []
    counters = {"malformed": 0, "stale": 0, "ignored": 0, "foreign": 0, "events": 0}

    for entry in entries:
        changes = entry.get("changes") if isinstance(entry, dict) else None
        if not isinstance(changes, list):
            raise _reject("bad_structure")
        for change in changes:
            if not isinstance(change, dict):
                raise _reject("bad_structure")
            value = change.get("value")
            if change.get("field") != "messages":
                counters["ignored"] += 1
                continue
            if not isinstance(value, dict):
                raise _reject("bad_structure")
            _parse_value(value, cfg, now, texts, unsupported, statuses, counters)

    return ParsedWebhook(
        texts=tuple(texts),
        unsupported=tuple(unsupported),
        statuses=tuple(statuses),
        dropped_malformed=counters["malformed"],
        dropped_stale=counters["stale"],
        ignored_changes=counters["ignored"],
        ignored_foreign_number=counters["foreign"],
    )


def _parse_value(
    value: dict[str, Any],
    cfg: WhatsAppConfig,
    now: datetime,
    texts: list[InboundMessage],
    unsupported: list[UnsupportedInbound],
    statuses: list[StatusEvent],
    counters: dict[str, int],
) -> None:
    meta = value.get("metadata")
    if not isinstance(meta, dict) or not isinstance(meta.get("phone_number_id"), str):
        counters["malformed"] += 1
        return
    if meta["phone_number_id"] != cfg.phone_number_id:
        counters["foreign"] += 1  # a payload for another number of the same app: not ours
        return
    messages = value.get("messages", [])
    sts = value.get("statuses", [])
    if not isinstance(messages, list) or not isinstance(sts, list):
        raise _reject("bad_structure")
    counters["events"] += len(messages) + len(sts)
    if counters["events"] > cfg.max_events_per_payload:
        raise _reject("too_many_events")
    for msg in messages:
        _parse_message(msg, cfg, now, texts, unsupported, counters)
    for st in sts:
        ev = _parse_status(st)
        if ev is None:
            counters["malformed"] += 1
        else:
            statuses.append(ev)


def _parse_message(
    msg: object,
    cfg: WhatsAppConfig,
    now: datetime,
    texts: list[InboundMessage],
    unsupported: list[UnsupportedInbound],
    counters: dict[str, int],
) -> None:
    if not isinstance(msg, dict):
        counters["malformed"] += 1
        return
    mid, sender, mtype = msg.get("id"), msg.get("from"), msg.get("type")
    received = _ts(msg.get("timestamp"))
    if (
        not isinstance(mid, str)
        or not 1 <= len(mid) <= 256
        or _has_lone_surrogate(mid)
        or not isinstance(sender, str)  # BSUID-only senders carry no ``from``: not addressable
        or not _PHONE.fullmatch(sender)
        or not isinstance(mtype, str)
        or received is None
    ):
        counters["malformed"] += 1
        return
    age = (now - received).total_seconds()
    if age > cfg.max_inbound_age_s or age < -cfg.max_future_skew_s:
        counters["stale"] += 1
        return
    if mtype != "text":
        kind = _KIND_BY_TYPE.get(mtype, UnsupportedKind.UNKNOWN)
        unsupported.append(UnsupportedInbound(mid, sender, kind, received))
        return
    body = msg.get("text")
    body = body.get("body") if isinstance(body, dict) else None
    if not isinstance(body, str) or not body.strip() or _has_lone_surrogate(body):
        counters["malformed"] += 1
        return
    if len(body) > cfg.max_inbound_text_chars:
        unsupported.append(UnsupportedInbound(mid, sender, UnsupportedKind.OVERSIZED, received))
        return
    texts.append(
        InboundMessage(provider_message_id=mid, sender_id=sender, text=body, received_at=received)
    )


def _parse_status(st: object) -> StatusEvent | None:
    if not isinstance(st, dict):
        return None
    mid, status = st.get("id"), st.get("status")
    ts = _ts(st.get("timestamp"))
    if not isinstance(mid, str) or not 1 <= len(mid) <= 256 or ts is None:
        return None
    try:
        rstatus = ReceiptStatus(str(status))
    except ValueError:
        return None
    recipient = st.get("recipient_id")
    if recipient is not None and not (isinstance(recipient, str) and _PHONE.fullmatch(recipient)):
        recipient = None
    cb = st.get("biz_opaque_callback_data")
    if not isinstance(cb, str) or len(cb) > _CALLBACK_MAX:
        cb = None
    code: int | None = None
    errors = st.get("errors")
    if isinstance(errors, list) and errors and isinstance(errors[0], dict):
        c = errors[0].get("code")
        code = c if isinstance(c, int) and not isinstance(c, bool) else None
    if rstatus is ReceiptStatus.FAILED and code is None:
        code = 0  # failed without a usable code: still FAILED, code unknown
    billable: bool | None = None
    ptype: str | None = None
    pcat: str | None = None
    pricing = st.get("pricing")
    if isinstance(pricing, dict):
        b = pricing.get("billable")
        billable = b if isinstance(b, bool) else None
        t, c2 = pricing.get("type"), pricing.get("category")
        ptype = t if isinstance(t, str) and len(t) <= 64 else None
        pcat = c2 if isinstance(c2, str) and len(c2) <= 64 else None
    return StatusEvent(mid, rstatus, ts, recipient, cb, code, billable, ptype, pcat)
