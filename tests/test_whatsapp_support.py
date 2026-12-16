"""Shared helpers for the WhatsApp adapter tests (no tests in this module).

Everything here is SYNTHETIC: fake numbers, fake secrets, and an in-process ``FakeCloudApi``.
Nothing opens a socket. Payload shapes follow Meta's public webhook reference pages
(UNVERIFIED against live traffic; see docs/WHATSAPP_ADAPTER.md).
"""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from myrabbi.audit import AuditLog
from myrabbi.privacy import UserIdHasher
from myrabbi.transport.base import InboundMessage
from myrabbi.transport.whatsapp import (
    ErasableDeduper,
    ErasableRateLimiter,
    HttpRequest,
    HttpResponse,
    HttpTimeoutError,
    HttpTransportError,
    OperatingMode,
    SafeReplies,
    WhatsAppCloudTransport,
    WhatsAppConfig,
    WhatsAppCostGuard,
    WhatsAppGateway,
    WhatsAppStateStore,
    compute_signature,
)
from myrabbi.validation import Sealer

FIXTURES = Path(__file__).parent / "fixtures" / "whatsapp"

APP_SECRET_VALUE = "a" * 32
VERIFY_TOKEN_VALUE = "v" * 16
ACCESS_TOKEN_VALUE = "t" * 40
PEPPER = SecretStr("p" * 40)
PHONE_NUMBER_ID = "106540352242922"
USER_A = "16505551234"  # the number used in Meta's public example payloads
USER_B = "16505559999"
T0 = 1749416383.0  # timestamp of Meta's public example text message
NOW = T0 + 10.0


class Clock:
    def __init__(self, t: float = NOW) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


def load_fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def signed_headers(body: bytes, secret: str = APP_SECRET_VALUE) -> dict[str, str]:
    return {"X-Hub-Signature-256": compute_signature(SecretStr(secret), body)}


def make_config(
    mode: OperatingMode = OperatingMode.FREE_TIER_PRODUCTION,
    *,
    allowlist: frozenset[str] = frozenset(),
    **overrides: Any,
) -> WhatsAppConfig:
    kw: dict[str, Any] = {
        "mode": mode,
        "app_secret": SecretStr(APP_SECRET_VALUE),
        "verify_token": SecretStr(VERIFY_TOKEN_VALUE),
        "access_token": SecretStr(ACCESS_TOKEN_VALUE),
        "phone_number_id": PHONE_NUMBER_ID,
        "test_allowlist": allowlist,
        "founder_approval_ref": "SYNTHETIC-TEST-APPROVAL"
        if mode is OperatingMode.FREE_TIER_PRODUCTION
        else None,
    }
    kw.update(overrides)
    return WhatsAppConfig(**kw)


@dataclass
class Behavior:
    kind: str  # ok | http | timeout | transport | ok_no_id
    status: int = 200
    error_code: int | None = None


OK = Behavior("ok")


def http_error(status: int, code: int | None = None) -> Behavior:
    return Behavior("http", status, code)


@dataclass
class Recorded:
    url: str
    headers: dict[str, str]
    body: dict[str, Any]

    @property
    def text(self) -> str:
        return str(self.body["text"]["body"])

    @property
    def callback(self) -> str:
        return str(self.body["biz_opaque_callback_data"])


class FakeCloudApi:
    """In-process stand-in for the Cloud API ``/messages`` endpoint. Records every request and
    can be scripted to return 429 / 5xx / error codes / timeouts."""

    def __init__(self) -> None:
        self.requests: list[Recorded] = []
        self.script: deque[Behavior] = deque()
        self._n = 0

    def queue(self, *behaviors: Behavior) -> None:
        self.script.extend(behaviors)

    def request(self, req: HttpRequest) -> HttpResponse:
        self.requests.append(
            Recorded(req.url, dict(req.headers), json.loads(req.body.decode("utf-8")))
        )
        beh = self.script.popleft() if self.script else OK
        if beh.kind == "timeout":
            raise HttpTimeoutError
        if beh.kind == "transport":
            raise HttpTransportError
        if beh.kind == "ok_no_id":
            return HttpResponse(200, b"{}")
        if beh.kind == "http":
            err = {"error": {"code": beh.error_code}} if beh.error_code is not None else {}
            return HttpResponse(beh.status, json.dumps(err).encode())
        self._n += 1
        return HttpResponse(
            200, json.dumps({"messages": [{"id": f"wamid.FAKE{self._n}"}]}).encode()
        )

    @property
    def texts(self) -> list[str]:
        return [r.text for r in self.requests]


def text_payload(
    mid: str = "wamid.IN1",
    body: str = "hello",
    sender: str = USER_A,
    ts: float = T0,
    phone_number_id: str = PHONE_NUMBER_ID,
    extra_messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    msgs: list[dict[str, Any]] = [
        {
            "from": sender,
            "id": mid,
            "timestamp": str(int(ts)),
            "type": "text",
            "text": {"body": body},
        }
    ]
    msgs.extend(extra_messages or [])
    return wrap_value(
        {
            "messaging_product": "whatsapp",
            "metadata": {"display_phone_number": "15550783881", "phone_number_id": phone_number_id},
            "contacts": [{"profile": {"name": "Synthetic User"}, "wa_id": sender}],
            "messages": msgs,
        }
    )


def status_payload(
    mid: str,
    status: str,
    ts: float = T0,
    recipient: str | None = USER_A,
    callback: str | None = None,
    error_code: int | None = None,
    pricing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    st: dict[str, Any] = {"id": mid, "status": status, "timestamp": str(int(ts))}
    if recipient is not None:
        st["recipient_id"] = recipient
    if callback is not None:
        st["biz_opaque_callback_data"] = callback
    if error_code is not None:
        st["errors"] = [{"code": error_code, "title": "synthetic"}]
    if pricing is not None:
        st["pricing"] = pricing
    return wrap_value(
        {
            "messaging_product": "whatsapp",
            "metadata": {
                "display_phone_number": "15550783881",
                "phone_number_id": PHONE_NUMBER_ID,
            },
            "statuses": [st],
        }
    )


def wrap_value(value: dict[str, Any]) -> dict[str, Any]:
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "102290129340398", "changes": [{"value": value, "field": "messages"}]}],
    }


def to_body(doc: object) -> bytes:
    return json.dumps(doc, ensure_ascii=False).encode("utf-8")


@dataclass
class Env:
    cfg: WhatsAppConfig
    clock: Clock
    hasher: UserIdHasher
    sealer: Sealer
    state: WhatsAppStateStore
    guard: WhatsAppCostGuard
    replies: SafeReplies
    api: FakeCloudApi
    transport: WhatsAppCloudTransport
    deduper: ErasableDeduper
    limiter: ErasableRateLimiter
    gateway: WhatsAppGateway
    audit: AuditLog
    handled: list[InboundMessage] = field(default_factory=list)
    answer: str = "SYNTHETIC ANSWER"

    def uid(self, number: str = USER_A) -> str:
        return self.hasher.context_for(number).user_id

    def post(self, doc: object | bytes) -> Any:
        body = doc if isinstance(doc, bytes) else to_body(doc)
        return self.gateway.handle_post(signed_headers(body), body)

    def open_window(self, number: str = USER_A) -> None:
        self.state.touch_inbound(self.uid(number), self.clock())

    def seal(self, text: str, number: str = USER_A) -> Any:
        """Answers are sealed FOR their recipient (B-028 item 1), as the authorizer does."""
        return self.sealer.seal_answer(text, recipient=self.uid(number))

    def use_cost_guard(self, **kw: Any) -> WhatsAppCostGuard:
        """Swap in a WhatsAppCostGuard with different limits (closing the previous one)."""
        self.guard.close()
        self.guard = WhatsAppCostGuard(mode=self.cfg.mode, clock=self.clock, **kw)
        self.transport._guard = self.guard
        return self.guard

    def close(self) -> None:
        self.state.close()
        self.guard.close()
        self.deduper.close()
        self.limiter.close()


def make_env(
    tmp_path: Path,
    mode: OperatingMode = OperatingMode.FREE_TIER_PRODUCTION,
    *,
    handler: Callable[[Env, InboundMessage], None] | None = None,
    cfg_overrides: dict[str, Any] | None = None,
    allow_numbers: tuple[str, ...] = (USER_A,),
    sealer: Sealer | None = None,
    **transport_kw: Any,
) -> Env:
    tmp_path.mkdir(parents=True, exist_ok=True)
    clock = Clock()
    hasher = UserIdHasher(PEPPER)
    sealer = sealer or Sealer(b"k" * 32)
    allow = frozenset(hasher.context_for(n).user_id for n in allow_numbers)
    cfg = make_config(
        mode,
        allowlist=allow if mode is OperatingMode.TEST_SANDBOX else frozenset(),
        **(cfg_overrides or {}),
    )
    replies = SafeReplies.build(sealer.dialog, sealer.emergency_notice)
    state = WhatsAppStateStore(
        tmp_path / "wa.db",
        clock=clock,
        max_attempts=transport_kw.pop("max_attempts", 4),
        retry_codes=transport_kw.pop("retry_codes", frozenset({130429, 131056, 131016})),
        backoff=lambda a: min(60.0, 2.0 * (2 ** max(0, a - 1))),
    )
    guard = WhatsAppCostGuard(tmp_path / "cost.db", mode=mode, clock=clock)
    api = FakeCloudApi()
    limiter = ErasableRateLimiter(
        tmp_path / "rl.db", per_user_burst=50, per_user_per_minute=600.0, clock=clock
    )
    transport = WhatsAppCloudTransport(
        config=cfg,
        verifier=sealer.verifier(),
        hasher=hasher,
        state=state,
        guard=guard,
        replies=replies,
        http=api,
        limiter=limiter,
        clock=clock,
        **transport_kw,
    )
    deduper = ErasableDeduper(tmp_path / "dedupe.db", clock=clock)
    audit = AuditLog(tmp_path / "audit.jsonl")
    holder: dict[str, Env] = {}

    def _handler(msg: InboundMessage) -> None:
        env = holder["env"]
        if handler is not None:
            handler(env, msg)
            return
        env.handled.append(msg)
        env.transport.send(msg.sender_id, env.seal(env.answer, msg.sender_id))

    gateway = WhatsAppGateway(
        config=cfg,
        hasher=hasher,
        state=state,
        deduper=deduper,
        transport=transport,
        guard=guard,
        replies=replies,
        handler=_handler,
        audit=audit,
        erasable_limiters=[limiter],
        clock=clock,
    )
    env = Env(
        cfg,
        clock,
        hasher,
        sealer,
        state,
        guard,
        replies,
        api,
        transport,
        deduper,
        limiter,
        gateway,
        audit,
    )
    holder["env"] = env
    return env
