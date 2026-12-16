"""Reviewer-side helpers: sign an approval or a revocation with an existing ``ReviewerKey``.

These run in the reviewer's tool, not in the message pipeline. The server only ever verifies, via
``ReviewerDirectory.verify`` (public keys only). No cryptography is implemented here.
"""

from __future__ import annotations

from myrabbi.knowledge.models import (
    Approval,
    KnowledgeRevocation,
    KnowledgeStatus,
    RecordBase,
)
from myrabbi.reviewed.signing import ReviewerKey


def approve[R: RecordBase](record: R, *, key: ReviewerKey, reviewer_id: str, reviewed_at: str) -> R:
    """Return ``record`` as APPROVED, signed over its CURRENT content hash. Any later edit changes
    the hash and makes this approval void."""
    unsigned = Approval(
        reviewer_id=reviewer_id,
        reviewed_at=reviewed_at,
        content_hash=record.content_hash(),
        synthetic=record.synthetic,
    )
    sig = key.sign(record.approval_payload(unsigned))
    return record.model_copy(
        update={
            "status": KnowledgeStatus.APPROVED,
            "approval": unsigned.model_copy(update={"signature": sig}),
        }
    )


def sign_revocation(rev: KnowledgeRevocation, *, key: ReviewerKey) -> KnowledgeRevocation:
    return rev.model_copy(update={"signature": key.sign(rev.signing_payload())})
