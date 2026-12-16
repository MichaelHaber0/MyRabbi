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

from myrabbi.errors import FailClosedError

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


EMERGENCY_PURPOSE = "emergency"
"""Seal purpose of the FIXED emergency notices. Because the purpose is inside the MAC, only the
sealer's emergency path can mint a message that carries it (the WhatsApp transport uses this to
decide that an emergency referral may still reach a user who sent STOP; see
docs/WHATSAPP_ADAPTER.md section 6.1)."""

MAX_DIALOG_CHARS = 3500
"""Hard cap on system-rendered dialog text (B-028 item 9). The authorizer already enforces the
same number; the sealer enforces it too so no other caller can seal an unbounded dialog."""

_KINDS = frozenset({"answer", "notice"})


class SealRefusedError(FailClosedError):
    """The sealer refused to mint a message (empty or over-long dialog, reserved purpose)."""


@dataclass(frozen=True, slots=True)
class OutboundMessage:
    """A sealed message. ``recipient`` (a 64-hex pseudonymous user id) and ``purpose`` are covered
    by the seal when set. An unbound message (``recipient == ""``) is a FIXED, user-independent
    text (an abstain/escalate/emergency notice, a safe reply) that is valid for any recipient;
    anything that is specific to one user is minted bound to that user and refused for others."""

    kind: Literal["answer", "notice"]
    text: str
    seal: str
    recipient: str = ""
    purpose: str = ""


class SealVerifier:
    """Can check seals but cannot mint them. Transports hold only this."""

    def __init__(self, key: bytes) -> None:
        self._key = key

    def _mac(self, kind: str, text: str, recipient: str = "", purpose: str = "") -> str:
        if not recipient and not purpose:
            msg = f"{kind}\n{text}".encode()  # legacy layout: unbound messages are unchanged
        else:
            # Length-prefixed fields and a version tag: no field can bleed into another and a
            # bound MAC input can never equal an unbound one (is_valid also pins ``kind``).
            msg = (
                f"v2\n{kind}\n{len(recipient)}:{recipient}\n{len(purpose)}:{purpose}\n{text}"
            ).encode()
        return hmac.new(self._key, msg, hashlib.sha256).hexdigest()

    def is_valid(self, message: object) -> bool:
        """The seal matches the message (kind, text, recipient, purpose)."""
        if not isinstance(message, OutboundMessage):
            return False
        if message.kind not in _KINDS:
            return False
        return hmac.compare_digest(
            message.seal, self._mac(message.kind, message.text, message.recipient, message.purpose)
        )

    def is_valid_for(
        self,
        message: object,
        *,
        recipient: str,
        purpose: str | None = None,
        require_bound_answer: bool = True,
    ) -> bool:
        """Valid AND deliverable to ``recipient`` (a pseudonymous user id).

        * a message bound to another user is refused (B-028 item 1);
        * an unbound ``answer`` is refused unless ``require_bound_answer=False`` (answers always
          depend on a user's question, so only the authorizer's bound answers are deliverable);
        * an unbound ``notice`` (fixed text) is deliverable to anyone;
        * ``purpose``, when given, must equal the sealed purpose.
        """
        if not isinstance(message, OutboundMessage) or not self.is_valid(message):
            return False
        if message.recipient:
            if not hmac.compare_digest(message.recipient, recipient):
                return False
        elif message.kind == "answer" and require_bound_answer:
            return False
        return purpose is None or message.purpose == purpose


class Sealer(SealVerifier):
    """Mints seals. Only the ``OutboundAuthorizer`` (layer 12) should ever hold one."""

    def __init__(self, key: bytes | None = None) -> None:
        super().__init__(key or secrets.token_bytes(32))

    def verifier(self) -> SealVerifier:
        return SealVerifier(self._key)

    def seal_answer(self, text: str, *, recipient: str = "", purpose: str = "") -> OutboundMessage:
        return OutboundMessage(
            "answer", text, self._mac("answer", text, recipient, purpose), recipient, purpose
        )

    def notice(self, kind: NoticeKind) -> OutboundMessage:
        text = _NOTICE_TEXT[kind]
        purpose = EMERGENCY_PURPOSE if kind is NoticeKind.EMERGENCY else ""
        return OutboundMessage("notice", text, self._mac("notice", text, "", purpose), "", purpose)

    def dialog(self, text: str, *, recipient: str = "", purpose: str = "") -> OutboundMessage:
        """Seal SYSTEM-RENDERED conversation text (menus, questions, confirmations). The caller
        (``OutboundAuthorizer.dialog``) is responsible for screening it; models never reach here.
        Text that is empty or longer than :data:`MAX_DIALOG_CHARS` is refused."""
        if not text.strip() or len(text) > MAX_DIALOG_CHARS:
            raise SealRefusedError("dialog text is empty or too long")
        if purpose == EMERGENCY_PURPOSE:
            raise SealRefusedError("the emergency purpose is reserved for fixed notices")
        return OutboundMessage(
            "notice", text, self._mac("notice", text, recipient, purpose), recipient, purpose
        )

    def emergency_notice(self, lang: str) -> OutboundMessage:
        """Fixed, localized emergency notice (English always included). No model involved."""
        from myrabbi.emergency.notices import render_emergency

        text = render_emergency(lang)
        return OutboundMessage(
            "notice",
            text,
            self._mac("notice", text, "", EMERGENCY_PURPOSE),
            "",
            EMERGENCY_PURPOSE,
        )
