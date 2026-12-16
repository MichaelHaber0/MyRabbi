"""Sealed outbound messages.

Only a :class:`Sealer` can mint a valid :class:`OutboundMessage`, and every transport
re-checks the seal before delivery (see ``transport.base``). A message built by hand,
altered after sealing, or produced by a model directly therefore fails closed.

Python cannot make construction truly private, so the seal (HMAC over kind+text with a
per-process random key that never leaves this object) is the actual enforcement.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

DISCLAIMER = (
    "MyRabbi is a source-research tool, not a rabbi, and this is not a halachic ruling. "
    "For practical halachic decisions, please consult your own rabbi."
)


class NoticeKind(StrEnum):
    ABSTAIN = "abstain"
    ESCALATE = "escalate"
    REFUSED = "refused"
    ERROR = "error"
    EMERGENCY = "emergency"
    RATE_LIMITED = "rate-limited"


_NOTICE_TEXT: dict[NoticeKind, str] = {
    NoticeKind.ABSTAIN: (
        "I can't substantiate an answer to that from sources I can verify, so I won't guess. "
        + DISCLAIMER
    ),
    NoticeKind.ESCALATE: (
        "This question is best answered by a qualified human rabbi. " + DISCLAIMER
    ),
    NoticeKind.EMERGENCY: (
        "If this is an emergency or someone's life or health may be at risk, please contact "
        "your local emergency services or a medical professional immediately. MyRabbi cannot "
        "help in an emergency and is not a substitute for medical care. "
        "A rabbi can be consulted afterwards."
    ),
    NoticeKind.REFUSED: (
        "I can't change how I work or bypass my safeguards. "
        "Feel free to ask a question about Torah sources instead."
    ),
    NoticeKind.RATE_LIMITED: (
        "You're sending messages faster than I can safely handle. "
        "Please wait a minute and try again."
    ),
    NoticeKind.ERROR: (
        "Something went wrong on my side, so I'm not answering. Please try again later. "
        "If this is an emergency or someone's life or health may be at risk, do not wait for "
        "me: contact your local emergency services (US/Canada 911, EU 112, UK 999, Israel 101) "
        "or a medical professional now."
    ),
}


@dataclass(frozen=True, slots=True)
class OutboundMessage:
    kind: Literal["answer", "notice"]
    text: str
    seal: str


class SealVerifier:
    """Can check seals but cannot mint them. Transports hold only this."""

    def __init__(self, key: bytes) -> None:
        self._key = key

    def _mac(self, kind: str, text: str) -> str:
        msg = f"{kind}\n{text}".encode()
        return hmac.new(self._key, msg, hashlib.sha256).hexdigest()

    def is_valid(self, message: object) -> bool:
        if not isinstance(message, OutboundMessage):
            return False
        return hmac.compare_digest(message.seal, self._mac(message.kind, message.text))


class Sealer(SealVerifier):
    """Mints seals. Only the ``OutboundAuthorizer`` (layer 12) should ever hold one."""

    def __init__(self, key: bytes | None = None) -> None:
        super().__init__(key or secrets.token_bytes(32))

    def verifier(self) -> SealVerifier:
        return SealVerifier(self._key)

    def seal_answer(self, text: str) -> OutboundMessage:
        return OutboundMessage("answer", text, self._mac("answer", text))

    def notice(self, kind: NoticeKind) -> OutboundMessage:
        text = _NOTICE_TEXT[kind]
        return OutboundMessage("notice", text, self._mac("notice", text))

    def dialog(self, text: str) -> OutboundMessage:
        """Seal SYSTEM-RENDERED conversation text (menus, questions, confirmations). The caller
        (``OutboundAuthorizer.dialog``) is responsible for screening it; models never reach here."""
        return OutboundMessage("notice", text, self._mac("notice", text))

    def emergency_notice(self, lang: str) -> OutboundMessage:
        """Fixed, localized emergency notice (English always included). No model involved."""
        from myrabbi.emergency.notices import render_emergency

        text = render_emergency(lang)
        return OutboundMessage("notice", text, self._mac("notice", text))
