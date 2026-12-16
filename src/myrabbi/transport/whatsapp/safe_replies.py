"""Fixed, pre-sealed replies the adapter may send on its own (unsupported type, opt-out
confirmation, ...). The adapter holds only a ``SealVerifier`` and cannot mint seals, so these
are minted by the composition root (via ``OutboundAuthorizer.dialog`` or, in tests, a
``Sealer``) and handed in. Every one is re-verified at construction AND again at send time.
Wording is DRAFT (BLOCKERS B-022: legal/privacy review of user-facing text).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from myrabbi.errors import UnverifiedOutboundError
from myrabbi.validation.outbound import OutboundMessage, SealVerifier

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

    @classmethod
    def build(cls, seal_dialog: Callable[[str], OutboundMessage]) -> SafeReplies:
        """``seal_dialog`` is e.g. ``authorizer.dialog`` or ``Sealer().dialog``."""
        return cls(
            unsupported_type=seal_dialog(UNSUPPORTED_TEXT),
            oversized=seal_dialog(OVERSIZED_TEXT),
            opt_out_confirmation=seal_dialog(OPT_OUT_CONFIRMATION_TEXT),
            resume_confirmation=seal_dialog(RESUME_CONFIRMATION_TEXT),
            error=seal_dialog(ERROR_TEXT),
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
