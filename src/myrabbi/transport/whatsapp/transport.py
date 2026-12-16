"""WhatsApp Cloud API transport (talks only through a pluggable ``HttpClient``).

Invariants (all tested in tests/test_whatsapp_transport.py and friends):

I1  Nothing is sent unless the ORIGINAL ``OutboundMessage`` passes ``SealVerifier.is_valid``.
    ``send`` is inherited from ``transport.base.WhatsAppTransport`` (template method), so the
    check cannot be skipped; every retry re-enters ``send`` and is re-verified.
I2  Split parts are exact slices of the verified text (see ``splitter``); concatenated parts ==
    original text. The only added characters are the fixed ``(i/n)`` framing.
I3  An outbound id is sent at most once per part. A part that reached SENDING (request issued,
    outcome unknown: crash, timeout, 504, unparseable 2xx) is NEVER resent automatically; it is
    resolved only by a status webhook carrying our ``biz_opaque_callback_data``.
I4  Only definite non-delivery (429 / 500 / 502 / 503 / documented "try again" error codes) is
    retried, with bounded exponential backoff and ``max_attempts``.
I5  Opted-out users receive nothing, except the single fixed confirmation and the FIXED emergency
    notice (sealed purpose). A platform-blocked user receives nothing at all (B-028 item 8).
I6  The WhatsAppCostGuard authorises every send (all parts reserved up front); billable => refused.
I7  Raw phone numbers live only in memory (retry queue); state, logs and audit use hashed ids.

Live Cloud API behaviour is UNVERIFIED: this class has only ever talked to a local fake.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import StrEnum

from myrabbi.errors import FailClosedError
from myrabbi.privacy.ids import UserIdHasher
from myrabbi.transport.base import WhatsAppTransport
from myrabbi.transport.ratelimit import RateDecision, RateLimiter
from myrabbi.transport.whatsapp.config import OperatingMode, WhatsAppConfig
from myrabbi.transport.whatsapp.cost import MessageCategory, Reservation, WhatsAppCostGuard
from myrabbi.transport.whatsapp.errors import (
    CostRefusedError,
    HttpClientNotConfiguredError,
    HttpTimeoutError,
    HttpTransportError,
    OutboundIdReuseError,
    SendNotCompletedError,
    UnsplittableMessageError,
)
from myrabbi.transport.whatsapp.http import HttpClient, HttpRequest, HttpResponse, NullHttpClient
from myrabbi.transport.whatsapp.safe_replies import SafeReplies
from myrabbi.transport.whatsapp.splitter import TEXT_LIMIT_UTF16, TextPart, split_sealed_text
from myrabbi.transport.whatsapp.state import PartState, WhatsAppStateStore
from myrabbi.validation.outbound import EMERGENCY_PURPOSE, OutboundMessage, SealVerifier

log = logging.getLogger("myrabbi.transport.whatsapp")

_ID = re.compile(r"[A-Za-z0-9_.-]{1,48}")
# "Try again" guidance on Meta's public error-codes page (read 2026-12-16): 80007 rate limit,
# 130429 throughput, 131000 unknown error, 131016 / 133004 service unavailable, 131056 pair rate
# limit, 2494100 maintenance. Our classification; live behaviour UNVERIFIED.
DEFAULT_RETRY_CODES: frozenset[int] = frozenset(
    {80007, 130429, 131000, 131016, 131056, 133004, 2494100}
)
_RETRY_HTTP = frozenset({429, 500, 502, 503})
_AMBIGUOUS_HTTP = frozenset({504})


class SendIntent(StrEnum):
    REPLY = "reply"  # answer to a user message inside the 24h service window
    PROACTIVE = "proactive"  # business-initiated; needs explicit opt-in and a free mode


class SendStatus(StrEnum):
    SENT = "sent"
    DUPLICATE_SUPPRESSED = "duplicate-suppressed"
    SUPPRESSED_OPT_OUT = "suppressed-opt-out"
    SUPPRESSED_BLOCKED = "suppressed-blocked"  # platform block: nothing is sent, ever
    RETRY_SCHEDULED = "retry-scheduled"
    REFUSED = "refused"
    FAILED = "failed"
    UNRESOLVED = "unresolved"
    RATE_LIMITED = "rate-limited"


_RAISING = frozenset(
    {SendStatus.REFUSED, SendStatus.FAILED, SendStatus.UNRESOLVED, SendStatus.RATE_LIMITED}
)


@dataclass(frozen=True, slots=True)
class SendReport:
    outbound_id: str
    status: SendStatus
    reason: str = ""
    parts_total: int = 0
    parts_accepted: int = 0


class _Outcome(StrEnum):
    ACCEPTED = "accepted"
    RETRYABLE = "retryable"
    PERMANENT = "permanent"
    AMBIGUOUS = "ambiguous"


@dataclass(slots=True)
class _Scope:
    key: str | None = None
    explicit_id: str | None = None
    intent: SendIntent = SendIntent.REPLY
    seq: int = 0
    reports: list[SendReport] = field(default_factory=list)


@dataclass(slots=True)
class _Inflight:
    recipient_id: str
    user_id: str
    message: OutboundMessage
    intent: SendIntent
    expires: float


_SCOPE: ContextVar[_Scope | None] = ContextVar("wa_send_scope", default=None)
_MESSAGE: ContextVar[OutboundMessage | None] = ContextVar("wa_send_message", default=None)


def derive_outbound_id(key: str, seq: int) -> str:
    """Deterministic, PII-free outbound id for the ``seq``-th send caused by ``key``."""
    return "r" + hashlib.sha256(key.encode()).hexdigest()[:24] + f"-{seq}"


class WhatsAppCloudTransport(WhatsAppTransport):
    def __init__(
        self,
        *,
        config: WhatsAppConfig,
        verifier: SealVerifier,
        hasher: UserIdHasher,
        state: WhatsAppStateStore,
        guard: WhatsAppCostGuard,
        replies: SafeReplies,
        http: HttpClient | None = None,
        limiter: RateLimiter | None = None,
        clock: Callable[[], float] = time.time,
        max_attempts: int = 4,
        backoff_base_s: float = 2.0,
        backoff_cap_s: float = 60.0,
        retry_codes: frozenset[int] = DEFAULT_RETRY_CODES,
        max_parts: int = 10,
        text_limit: int = TEXT_LIMIT_UTF16,
        inflight_ttl_s: float = 3600.0,
        inflight_max: int = 1000,
    ) -> None:
        # every answer must be sealed FOR its recipient (B-028 item 1); fixed notices may be unbound
        super().__init__(verifier, hasher=hasher, require_bound_answers=True)
        replies.verify_all(verifier)  # fail closed at start-up, not at first use
        self._cfg, self._hasher, self._state, self._guard = config, hasher, state, guard
        self._replies = replies
        self._http: HttpClient = http if http is not None else NullHttpClient()
        self._limiter = limiter
        self._clock = clock
        self._max_attempts = max_attempts
        self._base, self._cap = backoff_base_s, backoff_cap_s
        self._retry_codes = retry_codes
        self._max_parts, self._text_limit = max_parts, text_limit
        self._ttl, self._inflight_max = inflight_ttl_s, inflight_max
        self._inflight: dict[str, _Inflight] = {}
        self._lock = threading.RLock()
        self._url = f"{config.api_base_url}/{config.api_version}/{config.phone_number_id}/messages"

    # ---- public API --------------------------------------------------------------------------

    def backoff_delay(self, attempts: int) -> float:
        """Delay before attempt ``attempts + 1``: base * 2**(attempts-1), capped."""
        return float(min(self._cap, self._base * (2 ** max(0, attempts - 1))))

    def send(self, recipient_id: str, message: OutboundMessage) -> None:
        # Template method from the base class does the seal check; we only carry the original
        # message to ``_deliver`` so a retry can be re-verified from the same object.
        token = _MESSAGE.set(message)
        try:
            super().send(recipient_id, message)
        finally:
            _MESSAGE.reset(token)

    def send_idempotent(
        self,
        recipient_id: str,
        message: OutboundMessage,
        outbound_id: str,
        *,
        intent: SendIntent = SendIntent.REPLY,
    ) -> SendReport:
        """Send keyed by ``outbound_id``. Never raises for send-level outcomes: inspect the
        report. A message that fails the seal check still raises ``UnverifiedOutboundError``."""
        if not _ID.fullmatch(outbound_id):
            return SendReport(outbound_id[:16], SendStatus.REFUSED, "invalid_outbound_id")
        scope = _Scope(explicit_id=outbound_id, intent=intent)
        token = _SCOPE.set(scope)
        try:
            self.send(recipient_id, message)
        except SendNotCompletedError as exc:
            if isinstance(exc.report, SendReport):
                return exc.report
            raise
        finally:
            _SCOPE.reset(token)
        return scope.reports[0] if scope.reports else SendReport(outbound_id, SendStatus.SENT)

    @contextlib.contextmanager
    def reply_scope(self, key: str, intent: SendIntent = SendIntent.REPLY) -> Iterator[None]:
        """Within the scope, plain ``send()`` calls get deterministic outbound ids derived from
        ``key`` (e.g. the inbound provider message id), so re-running the same handler after a
        webhook redelivery is idempotent instead of double-sending."""
        token = _SCOPE.set(_Scope(key=key, intent=intent))
        try:
            yield
        finally:
            _SCOPE.reset(token)

    def process_due_retries(self) -> list[SendReport]:
        """Run retries whose backoff has elapsed. Call from a scheduler/timer. Each retry is
        re-verified (seal) and re-authorised (cost guard, consent, window) like a first send."""
        reports: list[SendReport] = []
        with self._lock:
            self._expire_inflight()
            for oid in dict.fromkeys(o for o, _ in self._state.due_retries(self._clock())):
                item = self._inflight.get(oid)
                if item is None:
                    log.warning("retry due but message no longer held outbound=%s", oid)
                    continue
                reports.append(
                    self.send_idempotent(item.recipient_id, item.message, oid, intent=item.intent)
                )
        return reports

    def forget_user(self, user_id: str) -> int:
        """Drop in-memory retry material (sealed text, raw number) for a user (erasure)."""
        with self._lock:
            gone = [o for o, i in self._inflight.items() if i.user_id == user_id]
            for o in gone:
                del self._inflight[o]
        return len(gone)

    # ---- template-method hook -----------------------------------------------------------------

    def _deliver(self, recipient_id: str, text: str) -> None:
        scope = _SCOPE.get()
        message = _MESSAGE.get()
        if message is None or message.text != text:  # defensive: must be the verified message
            raise SendNotCompletedError("message_context_lost")
        if scope is None:
            outbound_id, intent = "u" + uuid.uuid4().hex[:24], SendIntent.REPLY
        elif scope.explicit_id is not None:
            outbound_id, intent = scope.explicit_id, scope.intent
        elif scope.key is not None:
            scope.seq += 1
            outbound_id, intent = derive_outbound_id(scope.key, scope.seq), scope.intent
        else:
            outbound_id, intent = "u" + uuid.uuid4().hex[:24], scope.intent
        with self._lock:
            report = self._attempt(recipient_id, message, outbound_id, intent)
        if scope is not None:
            scope.reports.append(report)
        if report.status in _RAISING:
            raise SendNotCompletedError(report.reason or report.status.value, report)

    # ---- core --------------------------------------------------------------------------------

    def _attempt(
        self, recipient_id: str, message: OutboundMessage, oid: str, intent: SendIntent
    ) -> SendReport:
        text = message.text
        try:
            user = self._hasher.context_for(recipient_id).user_id
        except FailClosedError:
            return self._done(oid, "?", SendStatus.REFUSED, "bad_recipient")
        if self._cfg.mode is OperatingMode.TEST_SANDBOX and user not in self._cfg.test_allowlist:
            return self._done(oid, user, SendStatus.REFUSED, "not_allowlisted")

        existing = self._state.outbound(oid)
        consent = self._state.consent_of(user)
        # Emergency policy (B-028 item 8, docs/WHATSAPP_ADAPTER.md 6.1): the FIXED emergency
        # notice (sealed purpose) may reach a user who sent STOP, but never a user the platform
        # reports as blocking/unreachable.
        emergency = (
            intent is SendIntent.REPLY
            and message.purpose == EMERGENCY_PURPOSE
            and message.kind == "notice"
            and not message.recipient
        )
        if consent.platform_blocked:
            return self._done(oid, user, SendStatus.SUPPRESSED_BLOCKED, "platform_blocked")
        if consent.opted_out and not emergency:
            # The single post-opt-out confirmation is the only other thing an opted-out user may
            # get (once; a retry of that same outbound id is the same single confirmation).
            if not (
                text == self._replies.opt_out_confirmation.text
                and (existing is not None or self._state.consume_confirmation(user))
            ):
                return self._done(oid, user, SendStatus.SUPPRESSED_OPT_OUT, "opted_out")
        elif intent is SendIntent.PROACTIVE and not consent.proactive_opt_in:
            return self._done(oid, user, SendStatus.REFUSED, "no_proactive_opt_in")

        try:
            parts = split_sealed_text(text, limit=self._text_limit, max_parts=self._max_parts)
        except UnsplittableMessageError:
            return self._done(oid, user, SendStatus.REFUSED, "unsplittable")
        sha = hashlib.sha256(f"{message.kind}\n{text}".encode()).hexdigest()
        category = (
            MessageCategory.SERVICE
            if intent is SendIntent.REPLY
            else MessageCategory.BUSINESS_INITIATED
        )
        now = self._clock()

        if existing is None:
            if intent is SendIntent.REPLY and not self._state.window_open(
                user, now, self._cfg.window_s
            ):
                return self._done(oid, user, SendStatus.REFUSED, "window_closed")
            if (
                self._limiter is not None
                and not emergency  # a referral is never rate limited (cost guard still applies)
                and self._limiter.check(user) is not RateDecision.ALLOW
            ):
                return self._done(oid, user, SendStatus.RATE_LIMITED, "rate_limited")
            pending = list(parts)
            reservation = self._authorize(category, len(pending))
            if isinstance(reservation, str):
                return self._done(oid, user, SendStatus.REFUSED, reservation)
            try:
                self._state.begin_outbound(oid, user, sha, intent.value, len(parts))
            except BaseException:
                self._guard.release(reservation, reservation.units)
                raise
        else:
            try:
                view = self._state.begin_outbound(oid, user, sha, intent.value, len(parts))
            except OutboundIdReuseError:
                return self._done(oid, user, SendStatus.REFUSED, "outbound_id_reuse")
            if view.complete:
                return self._done(oid, user, SendStatus.DUPLICATE_SUPPRESSED, "already_sent")
            if view.unresolved:
                return self._done(oid, user, SendStatus.UNRESOLVED, "unknown_outcome")
            if view.failed:
                return self._done(oid, user, SendStatus.FAILED, "previous_failure")
            due_at = max(
                (p.next_attempt_at or 0.0) for p in view.parts if p.state is PartState.PENDING
            )
            if due_at > now:
                return self._done(oid, user, SendStatus.RETRY_SCHEDULED, "not_due")
            todo = {p.index for p in view.parts if p.state is PartState.PENDING}
            pending = [p for p in parts if p.index in todo]
            if intent is SendIntent.REPLY and not self._state.window_open(
                user, now, self._cfg.window_s
            ):
                return self._abandon(oid, user, "window_closed")
            reservation = self._authorize(category, len(pending))
            if isinstance(reservation, str):
                return self._abandon(oid, user, reservation)
        self._hold(oid, recipient_id, user, message, intent)
        return self._send_parts(recipient_id, user, oid, pending, reservation)

    def _authorize(self, category: MessageCategory, units: int) -> Reservation | str:
        try:
            return self._guard.authorize(category, units)
        except CostRefusedError as exc:
            return f"cost:{exc.reason}"

    def _send_parts(
        self, recipient_id: str, user: str, oid: str, pending: list[TextPart], res: Reservation
    ) -> SendReport:
        remaining = len(pending)
        for part in pending:
            if not self._state.mark_part_sending(oid, part.index):
                self._guard.release(res, remaining)
                return self._done(oid, user, SendStatus.UNRESOLVED, "part_not_pending")
            outcome, detail = self._post(recipient_id, oid, part)
            remaining -= 1
            if outcome is _Outcome.ACCEPTED:
                self._state.mark_part_accepted(oid, part.index, str(detail), user)
                continue
            if outcome is _Outcome.AMBIGUOUS:  # counted, never released, never resent
                self._guard.release(res, remaining)
                return self._done(oid, user, SendStatus.UNRESOLVED, "unknown_outcome")
            code = detail if isinstance(detail, int) else None
            self._guard.release(res, remaining + 1)  # definitely not sent: give back
            if outcome is _Outcome.RETRYABLE:
                if self._state.schedule_retry(oid, part.index, code) is PartState.PENDING:
                    return self._done(oid, user, SendStatus.RETRY_SCHEDULED, f"retry:{code}")
            else:
                self._state.mark_part_failed(oid, part.index, code)
            return self._finish_failed(recipient_id, user, oid, f"failed:{code}")
        return self._done(oid, user, SendStatus.SENT, "")

    def _finish_failed(self, recipient_id: str, user: str, oid: str, reason: str) -> SendReport:
        view = self._state.outbound(oid)
        partial = view is not None and any(p.state is PartState.ACCEPTED for p in view.parts)
        self._inflight.pop(oid, None)
        if partial:  # the user already saw "(1/3)": tell them it is incomplete
            err = self.send_idempotent(recipient_id, self._replies.error, oid + "-err")
            log.warning("partial delivery notice outcome=%s outbound=%s", err.status.value, oid)
        return self._done(oid, user, SendStatus.FAILED, reason)

    def _abandon(self, oid: str, user: str, reason: str) -> SendReport:
        view = self._state.outbound(oid)
        if view is not None:
            for p in view.parts:
                if p.state is PartState.PENDING:
                    self._state.mark_part_failed(oid, p.index, None)
        self._inflight.pop(oid, None)
        return self._done(oid, user, SendStatus.FAILED, reason)

    # ---- HTTP ----------------------------------------------------------------------------------

    def _post(
        self, recipient_id: str, oid: str, part: TextPart
    ) -> tuple[_Outcome, str | int | None]:
        body = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_id,
            "type": "text",
            "text": {"preview_url": False, "body": part.wire_text()},
            "biz_opaque_callback_data": f"{oid}:{part.index}",
        }
        req = HttpRequest(
            "POST",
            self._url,
            {
                "Authorization": "Bearer " + self._cfg.access_token.get_secret_value(),
                "Content-Type": "application/json",
            },
            json.dumps(body, ensure_ascii=False).encode("utf-8"),
            self._cfg.request_timeout_s,
        )
        try:
            resp = self._http.request(req)
        except HttpClientNotConfiguredError:
            return _Outcome.PERMANENT, None  # nothing left this process: definitely not sent
        except (HttpTimeoutError, HttpTransportError):
            return _Outcome.AMBIGUOUS, None
        except Exception:  # unknown client failure: outcome unknown, fail closed (no resend)
            return _Outcome.AMBIGUOUS, None
        return self._classify(resp)

    def _classify(self, resp: HttpResponse) -> tuple[_Outcome, str | int | None]:
        payload = _loads(resp.body)
        if 200 <= resp.status < 300:
            msgs = payload.get("messages") if isinstance(payload, dict) else None
            first = msgs[0] if isinstance(msgs, list) and msgs else None
            wamid = first.get("id") if isinstance(first, dict) else None
            if isinstance(wamid, str) and 1 <= len(wamid) <= 256:
                return _Outcome.ACCEPTED, wamid
            return _Outcome.AMBIGUOUS, None  # 2xx without an id: may have been accepted
        err = payload.get("error") if isinstance(payload, dict) else None
        code = err.get("code") if isinstance(err, dict) else None
        code = code if isinstance(code, int) and not isinstance(code, bool) else None
        if resp.status in _AMBIGUOUS_HTTP:
            return _Outcome.AMBIGUOUS, code
        if resp.status in _RETRY_HTTP or (code is not None and code in self._retry_codes):
            return _Outcome.RETRYABLE, code if code is not None else resp.status
        if resp.status >= 500:
            return _Outcome.AMBIGUOUS, code
        return _Outcome.PERMANENT, code if code is not None else resp.status

    # ---- bookkeeping -----------------------------------------------------------------------------

    def _hold(
        self, oid: str, recipient_id: str, user: str, message: OutboundMessage, intent: SendIntent
    ) -> None:
        self._expire_inflight()
        if len(self._inflight) >= self._inflight_max and oid not in self._inflight:
            self._inflight.pop(next(iter(self._inflight)))
        self._inflight[oid] = _Inflight(
            recipient_id, user, message, intent, self._clock() + self._ttl
        )

    def _expire_inflight(self) -> None:
        now = self._clock()
        for o in [o for o, i in self._inflight.items() if i.expires <= now]:
            del self._inflight[o]

    def _done(
        self,
        oid: str,
        user: str,
        status: SendStatus,
        reason: str,
    ) -> SendReport:
        out = self._state.outbound(oid)
        total = out.parts_total if out else 0
        accepted = sum(1 for p in out.parts if p.state is PartState.ACCEPTED) if out else 0
        # NEVER log recipient numbers or text: hashed-id prefix and fixed codes only.
        log.info(
            "send status=%s reason=%s user=%s parts=%d/%d",
            status.value,
            reason,
            user[:12],
            accepted,
            total,
        )
        return SendReport(oid, status, reason, total, accepted)


def _loads(body: bytes) -> object:
    try:
        return json.loads(body.decode("utf-8")) if body else None
    except (ValueError, RecursionError):
        return None
