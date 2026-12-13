"""Draft models, fixed notices and sealing primitives.

Approval of outbound content lives in ``myrabbi.verification`` (layered verification and
the ``OutboundAuthorizer``); this package only defines what may be proposed and how a
sealed message is represented.
"""

from myrabbi.validation.answer import Claim, ClaimKind, DraftAnswer, has_authority_claim
from myrabbi.validation.outbound import NoticeKind, OutboundMessage, Sealer, SealVerifier

__all__ = [
    "Claim",
    "ClaimKind",
    "DraftAnswer",
    "NoticeKind",
    "OutboundMessage",
    "SealVerifier",
    "Sealer",
    "has_authority_claim",
]
