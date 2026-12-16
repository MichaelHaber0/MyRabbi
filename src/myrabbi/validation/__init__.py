"""Draft models, fixed notices and sealing primitives.

Approval of outbound content lives in ``myrabbi.verification`` (layered verification and
the ``OutboundAuthorizer``); this package only defines what may be proposed and how a
sealed message is represented.
"""

from myrabbi.validation.answer import Claim, ClaimKind, DraftAnswer, has_authority_claim
from myrabbi.validation.outbound import (
    EMERGENCY_PURPOSE,
    MAX_DIALOG_CHARS,
    NoticeKind,
    OutboundMessage,
    Sealer,
    SealRefusedError,
    SealVerifier,
)

__all__ = [
    "EMERGENCY_PURPOSE",
    "MAX_DIALOG_CHARS",
    "Claim",
    "ClaimKind",
    "DraftAnswer",
    "NoticeKind",
    "OutboundMessage",
    "SealRefusedError",
    "SealVerifier",
    "Sealer",
    "has_authority_claim",
]
