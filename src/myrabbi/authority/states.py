"""Review states shared by every relationship/annotation that could influence a ruling.

Only ``RABBINIC_APPROVED`` may ever support a definitive practical statement. Nothing in
this code base assigns that state automatically: it must come from a recorded human
review (see AUTHORITY_POLICY.md).
"""

from __future__ import annotations

from enum import StrEnum


class ReviewState(StrEnum):
    UNVERIFIED = "UNVERIFIED"
    SOURCE_VERIFIED = "SOURCE_VERIFIED"  # structure confirmed against a text; no halachic review
    RABBINIC_REVIEW_REQUIRED = "RABBINIC_REVIEW_REQUIRED"
    RABBINIC_APPROVED = "RABBINIC_APPROVED"
    DISPUTED = "DISPUTED"
    SUPERSEDED = "SUPERSEDED"


def may_authorize_practical_ruling(state: ReviewState) -> bool:
    return state is ReviewState.RABBINIC_APPROVED
