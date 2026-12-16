"""Fixed, pre-sealed replies the adapter may send on its own (unsupported type, opt-out
confirmation, ...). The adapter holds only a ``SealVerifier`` and cannot mint seals, so these
are minted by the composition root (via ``OutboundAuthorizer.dialog`` or, in tests, a
``Sealer``) and handed in. Every one is re-verified at construction AND again at send time.
Wording is DRAFT (BLOCKERS B-022: legal/privacy review of user-facing text).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from myrabbi.emergency.notices import EMERGENCY_TEXT
from myrabbi.errors import UnverifiedOutboundError
from myrabbi.validation.outbound import EMERGENCY_PURPOSE, OutboundMessage, SealVerifier

UNSUPPORTED_TEXT = (
    "I can only read text messages. Please type your question as text."
    "\n\n"
    "אני יכול לקרוא רק הודעות טקסט. אנא כתבו את השאלה בטקסט."
)
OVERSIZED_TEXT = (
    "That message is too long for me to handle safely. Please send a shorter question."
    "\n\n"
    "ההודעה ארוכה מדי. אנא שלחו שאלה קצרה יותר."
)
OPT_OUT_CONFIRMATION_TEXT = (
    "You will not receive any more messages from MyRabbi. To start again, send START."
    "\n\n"
    "לא תקבלו עוד הודעות מ-MyRabbi. כדי להתחיל מחדש, שלחו START."
)
RESUME_CONFIRMATION_TEXT = (
    "Welcome back. You can send me a question about Torah sources."
    "\n\n"
    "ברוכים השבים. אפשר לשלוח לי שאלה על מקורות תורניים."
)
ERROR_TEXT = "Something went wrong on my side, so I'm not sending a complete answer."


@dataclass(frozen=True, slots=True)
class SafeReplies:
    unsupported_type: OutboundMessage
    oversized: OutboundMessage
    opt_out_confirmation: OutboundMessage
    resume_confirmation: OutboundMessage
    error: OutboundMessage
    emergency: Mapping[str, OutboundMessage] = field(default_factory=dict)
    """Fixed emergency notices by language (minted by ``Sealer.emergency_notice``, so they carry
    the sealed ``emergency`` purpose). The gateway uses them to answer an emergency message from a
    user who sent STOP (docs/WHATSAPP_ADAPTER.md section 6.1)."""

    def emergency_for(self, lang: str) -> OutboundMessage | None:
        """The fixed notice for ``lang``, else English, else None (nothing is composed here)."""
        return self.emergency.get(lang) or self.emergency.get("en")

    @classmethod
    def build(
        cls,
        seal_dialog: Callable[[str], OutboundMessage],
        seal_emergency: Callable[[str], OutboundMessage] | None = None,
    ) -> SafeReplies:
        """``seal_dialog`` is e.g. ``Sealer().dialog``; ``seal_emergency`` is
        ``Sealer().emergency_notice`` (or ``authorizer.emergency_notice``)."""
        return cls(
            unsupported_type=seal_dialog(UNSUPPORTED_TEXT),
            oversized=seal_dialog(OVERSIZED_TEXT),
            opt_out_confirmation=seal_dialog(OPT_OUT_CONFIRMATION_TEXT),
            resume_confirmation=seal_dialog(RESUME_CONFIRMATION_TEXT),
            error=seal_dialog(ERROR_TEXT),
            emergency={lang: seal_emergency(lang) for lang in EMERGENCY_TEXT}
            if seal_emergency is not None
            else {},
        )

    def verify_all(self, verifier: SealVerifier) -> None:
        for msg in (
            self.unsupported_type,
            self.oversized,
            self.opt_out_confirmation,
            self.resume_confirmation,
            self.error,
        ):
            if not verifier.is_valid(msg):
                raise UnverifiedOutboundError("safe reply is not validator-sealed")
        for msg in self.emergency.values():
            if not verifier.is_valid(msg) or msg.purpose != EMERGENCY_PURPOSE or msg.recipient:
                raise UnverifiedOutboundError("emergency reply is not a sealed fixed notice")
