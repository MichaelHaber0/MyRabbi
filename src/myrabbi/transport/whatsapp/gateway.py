"""Webhook gateway: GET challenge + signed POST ingestion for the WhatsApp adapter.

Framework-agnostic (plain bytes/mappings in, ``WebhookResponse`` out): no HTTP server is
started or shipped here. Order of work for a POST (each step can only make the outcome safer):

  size cap -> signature (raw body, constant time) -> strict parse -> receipts/status ->
  per inbound message: pseudonymise -> webhook de-duplication -> opt-out / resume keywords ->
  opted-out suppression -> service-window bookkeeping -> unsupported-type safe reply OR
  hand the UNMODIFIED text to the downstream handler (``MessageProcessor.handle``).

No message text, phone number or secret is logged or put in an audit event.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from myrabbi.audit import AuditEvent, AuditLog
from myrabbi.emergency import detect_emergency
from myrabbi.errors import FailClosedError
from myrabbi.privacy.ids import UserContext, UserIdHasher
from myrabbi.transport.base import InboundMessage
from myrabbi.transport.whatsapp.config import WhatsAppConfig
from myrabbi.transport.whatsapp.consent import (
    PLATFORM_BLOCK_CODES,
    ConsentIntent,
    classify_consent_intent,
)
from myrabbi.transport.whatsapp.cost import WhatsAppCostGuard
from myrabbi.transport.whatsapp.dedupe import ErasableDeduper
from myrabbi.transport.whatsapp.errors import WebhookRejectedError
from myrabbi.transport.whatsapp.payload import (
    SILENT_KINDS,
    ParsedWebhook,
    ReceiptStatus,
    StatusEvent,
    UnsupportedInbound,
    UnsupportedKind,
    parse_webhook,
)
from myrabbi.transport.whatsapp.ratelimit import SupportsForget
from myrabbi.transport.whatsapp.safe_replies import SafeReplies
from myrabbi.transport.whatsapp.signature import verification_challenge, verify_signature
from myrabbi.transport.whatsapp.state import WhatsAppStateStore
from myrabbi.transport.whatsapp.transport import (
    SendIntent,
    WhatsAppCloudTransport,
    derive_outbound_id,
)
from myrabbi.validation.outbound import OutboundMessage

log = logging.getLogger("myrabbi.transport.whatsapp")

SIGNATURE_HEADER = "x-hub-signature-256"
InboundHandler = Callable[[InboundMessage], object]


@dataclass(frozen=True, slots=True)
class WebhookResponse:
    status: int
    body: str = ""
    content_type: str = "text/plain"


@dataclass(slots=True)
class WebhookSummary:
    processed: int = 0
    duplicates: int = 0
    opt_outs: int = 0
    resumes: int = 0
    suppressed: int = 0
    unsupported_replied: int = 0
    unsupported_silent: int = 0
    statuses_recorded: int = 0
    dropped_malformed: int = 0
    dropped_stale: int = 0
    errors: int = 0
    charges_reported: int = 0
    platform_blocks: int = 0
    emergency_referrals: int = 0


@dataclass(frozen=True, slots=True)
class ErasureReport:
    state_rows: Mapping[str, int] = field(default_factory=dict)
    dedupe_rows: int = 0
    limiter_buckets: int = 0
    in_memory_retries: int = 0


class WhatsAppGateway:
    def __init__(
        self,
        *,
        config: WhatsAppConfig,
        hasher: UserIdHasher,
        state: WhatsAppStateStore,
        deduper: ErasableDeduper,
        transport: WhatsAppCloudTransport,
        guard: WhatsAppCostGuard,
        replies: SafeReplies,
        handler: InboundHandler,
        audit: AuditLog | None = None,
        erasable_limiters: Sequence[SupportsForget] = (),
        platform_block_codes: frozenset[int] = PLATFORM_BLOCK_CODES,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._block_codes = platform_block_codes
        self._cfg, self._hasher, self._state, self._deduper = config, hasher, state, deduper
        self._transport, self._guard, self._replies = transport, guard, replies
        self._handler, self._audit, self._limiters = handler, audit, tuple(erasable_limiters)
        self._clock = clock
        self.last_summary = WebhookSummary()

    # ---- GET ---------------------------------------------------------------------------------

    def handle_get(self, query: Mapping[str, Any]) -> WebhookResponse:
        challenge = verification_challenge(query, self._cfg.verify_token)
        if challenge is None:
            self._audit_event("wa_verify", None, "rejected")
            return WebhookResponse(403, "forbidden")
        return WebhookResponse(200, challenge)

    # ---- POST --------------------------------------------------------------------------------

    def handle_post(self, headers: Mapping[str, str], raw_body: bytes) -> WebhookResponse:
        summary = WebhookSummary()
        self.last_summary = summary
        try:
            return self._handle_post(headers, raw_body, summary)
        except Exception as exc:  # never leak: fixed body, class name only in the log
            log.error("webhook internal error type=%s", type(exc).__name__)
            return WebhookResponse(500, "internal_error")

    def _handle_post(
        self, headers: Mapping[str, str], raw_body: bytes, summary: WebhookSummary
    ) -> WebhookResponse:
        if len(raw_body) > self._cfg.max_body_bytes:
            self._audit_event("wa_webhook", None, "rejected", reason="body_too_large")
            return WebhookResponse(413, "payload_too_large")
        sig = {k.lower(): v for k, v in headers.items()}.get(SIGNATURE_HEADER)
        if not verify_signature(self._cfg.app_secret, raw_body, sig):
            log.warning("webhook rejected reason=bad_signature")
            self._audit_event("wa_webhook", None, "rejected", reason="bad_signature")
            return WebhookResponse(403, "forbidden")
        now = datetime.fromtimestamp(self._clock(), UTC)
        try:
            parsed = parse_webhook(raw_body, self._cfg, now)
        except WebhookRejectedError as exc:
            log.warning("webhook rejected reason=%s", exc.reason)
            self._audit_event("wa_webhook", None, "rejected", reason=exc.reason)
            return WebhookResponse(400, "bad_request")
        summary.dropped_malformed = parsed.dropped_malformed
        summary.dropped_stale = parsed.dropped_stale
        self._process(parsed, summary)
        log.info(
            "webhook ok processed=%d dup=%d optout=%d suppressed=%d unsupported=%d "
            "statuses=%d dropped=%d errors=%d",
            summary.processed,
            summary.duplicates,
            summary.opt_outs,
            summary.suppressed,
            summary.unsupported_replied + summary.unsupported_silent,
            summary.statuses_recorded,
            summary.dropped_malformed + summary.dropped_stale,
            summary.errors,
        )
        # 5xx only for internal faults, so Meta redelivers; redelivery is de-duplicated.
        return (
            WebhookResponse(500, "internal_error") if summary.errors else WebhookResponse(200, "ok")
        )

    def _process(self, parsed: ParsedWebhook, summary: WebhookSummary) -> None:
        for ev in parsed.statuses:
            self._guarded(summary, self._on_status, ev, summary)
        for msg in parsed.texts:
            self._guarded(summary, self._on_text, msg, summary)
        for un in parsed.unsupported:
            self._guarded(summary, self._on_unsupported, un, summary)

    @staticmethod
    def _guarded(summary: WebhookSummary, fn: Callable[..., None], *args: object) -> None:
        try:
            fn(*args)
        except Exception as exc:  # isolate one bad item from the rest of the batch
            summary.errors += 1
            log.error("webhook item error type=%s", type(exc).__name__)

    # ---- statuses ------------------------------------------------------------------------------

    def _on_status(self, ev: StatusEvent, summary: WebhookSummary) -> None:
        if self._guard.observe_status_pricing(
            billable=ev.pricing_billable, pricing_type=ev.pricing_type, category=ev.pricing_category
        ):
            summary.charges_reported += 1
            log.critical("charge reported by provider: cost kill switch tripped")
        user_id: str | None = None
        if ev.recipient_id is not None:
            try:
                user_id = self._hasher.context_for(ev.recipient_id).user_id
            except FailClosedError:
                user_id = None
        # The platform says it will not deliver to this user: from now on NOTHING is sent to them
        # (emergency referral included) until a human clears the flag (B-028 item 8).
        if (
            user_id is not None
            and ev.status is ReceiptStatus.FAILED
            and ev.error_code in self._block_codes
            and self._state.mark_platform_blocked(user_id)
        ):
            summary.platform_blocks += 1
            self._audit_event("wa_consent", user_id, "platform-block", code=ev.error_code or 0)
        applied = self._state.apply_status(ev, user_id)
        if applied.recorded:
            summary.statuses_recorded += 1
        if applied.retry is not None or applied.failed_permanently is not None:
            self._audit_event(
                "wa_status",
                user_id,
                "retry-queued" if applied.retry else "failed",
                code=ev.error_code if ev.error_code is not None else -1,
            )

    # ---- inbound text --------------------------------------------------------------------------

    def _on_text(self, msg: InboundMessage, summary: WebhookSummary) -> None:
        try:
            ctx = self._hasher.context_for(msg.sender_id)
        except FailClosedError:
            summary.dropped_malformed += 1
            return
        mid = msg.provider_message_id
        if not self._deduper.claim(mid, ctx.user_id):
            summary.duplicates += 1
            self._audit_event("wa_inbound", ctx.user_id, "duplicate")
            return
        self._state.index_inbound(mid, ctx.user_id)
        intent = classify_consent_intent(msg.text)
        if intent is ConsentIntent.OPT_OUT:
            self._on_opt_out(msg, ctx, summary)
            return
        consent = self._state.consent_of(ctx.user_id)
        if intent is ConsentIntent.RESUME and consent.opted_out:
            self._on_resume(msg, ctx, summary)
            return
        if consent.opted_out:
            summary.suppressed += 1
            self._audit_event("wa_inbound", ctx.user_id, "suppressed-opt-out")
            if not consent.platform_blocked:
                self._emergency_referral(msg, ctx, summary)
            self._deduper.complete(mid)
            return
        self._touch_window(ctx, msg)
        self._deduper.mark_sending(mid)  # from here a crash must not cause a second answer
        with self._transport.reply_scope(mid):
            self._handler(msg)
        self._deduper.complete(mid)
        summary.processed += 1

    def _emergency_referral(
        self, msg: InboundMessage, ctx: UserContext, summary: WebhookSummary
    ) -> None:
        """A user who sent STOP (and is NOT platform-blocked) writes something that looks like an
        emergency: answer with the FIXED emergency notice only (docs/WHATSAPP_ADAPTER.md 6.1).
        Nothing else about the message is processed, stored or answered. Any failure here means
        silence (the STOP stands); the detector is pure and the notice is pre-sealed."""
        mid = msg.provider_message_id
        try:
            det = detect_emergency(msg.text)
            notice = self._replies.emergency_for(det.lang) if det is not None else None
        except Exception:  # detector bug: STOP stands, nothing is sent
            return
        if notice is None:
            return
        self._touch_window(ctx, msg)
        self._deduper.mark_sending(mid)
        report = self._transport.send_idempotent(
            msg.sender_id, notice, derive_outbound_id(mid, 0), intent=SendIntent.REPLY
        )
        summary.emergency_referrals += 1
        self._audit_event("wa_emergency_referral", ctx.user_id, report.status.value)

    def _on_opt_out(self, msg: InboundMessage, ctx: UserContext, summary: WebhookSummary) -> None:
        mid = msg.provider_message_id
        self._state.opt_out(ctx.user_id)  # persisted BEFORE anything else: immediate suppression
        summary.opt_outs += 1
        self._audit_event("wa_consent", ctx.user_id, "opt-out")
        self._touch_window(ctx, msg)
        self._deduper.mark_sending(mid)
        self._reply(msg.sender_id, mid, self._replies.opt_out_confirmation)
        self._deduper.complete(mid)

    def _on_resume(self, msg: InboundMessage, ctx: UserContext, summary: WebhookSummary) -> None:
        mid = msg.provider_message_id
        self._state.resume(ctx.user_id)
        summary.resumes += 1
        self._audit_event("wa_consent", ctx.user_id, "resume")
        self._touch_window(ctx, msg)
        self._deduper.mark_sending(mid)
        self._reply(msg.sender_id, mid, self._replies.resume_confirmation)
        self._deduper.complete(mid)

    # ---- unsupported types ---------------------------------------------------------------------

    def _on_unsupported(self, un: UnsupportedInbound, summary: WebhookSummary) -> None:
        try:
            ctx = self._hasher.context_for(un.sender_id)
        except FailClosedError:
            summary.dropped_malformed += 1
            return
        mid = un.provider_message_id
        if not self._deduper.claim(mid, ctx.user_id):
            summary.duplicates += 1
            return
        self._state.index_inbound(mid, ctx.user_id)
        consent = self._state.consent_of(ctx.user_id)
        if consent.opted_out or un.kind in SILENT_KINDS:
            summary.unsupported_silent += 1
            self._deduper.complete(mid)
            return
        self._state.touch_inbound(ctx.user_id, min(un.received_at.timestamp(), self._clock()))
        self._deduper.mark_sending(mid)
        reply = (
            self._replies.oversized
            if un.kind is UnsupportedKind.OVERSIZED
            else self._replies.unsupported_type
        )
        self._reply(un.sender_id, mid, reply)
        self._deduper.complete(mid)
        summary.unsupported_replied += 1
        self._audit_event("wa_inbound", ctx.user_id, "unsupported", kind=un.kind.value)

    # ---- helpers -------------------------------------------------------------------------------

    def _reply(self, recipient: str, inbound_id: str, message: OutboundMessage) -> None:
        self._transport.send_idempotent(
            recipient, message, derive_outbound_id(inbound_id, 0), intent=SendIntent.REPLY
        )

    def _touch_window(self, ctx: UserContext, msg: InboundMessage) -> None:
        self._state.touch_inbound(ctx.user_id, min(msg.received_at.timestamp(), self._clock()))

    def _audit_event(
        self, event: str, user_hash: str | None, outcome: str, **detail: str | int
    ) -> None:
        if self._audit is not None:
            self._audit.append(
                AuditEvent(kind=event, user_hash=user_hash, outcome=outcome, detail=detail)
            )

    # ---- erasure -------------------------------------------------------------------------------

    def erase_user(self, ctx: UserContext) -> ErasureReport:
        """Remove every record this adapter holds for the user (consent incl. opt-out flag,
        window, receipts, outbound state, inbound-id index, webhook de-dup rows, rate-limit
        buckets, in-memory retry material). Idempotent."""
        ids: Iterable[str] = self._state.inbound_ids_of(ctx.user_id)
        dedupe_rows = self._deduper.forget(ids) + self._deduper.forget_user(ctx.user_id)
        rows = self._state.erase_user(ctx.user_id)
        buckets = sum(lim.forget(ctx.user_id) for lim in self._limiters)
        retries = self._transport.forget_user(ctx.user_id)
        self._audit_event("wa_erasure", ctx.user_id, "erased")
        return ErasureReport(rows, dedupe_rows, buckets, retries)
