from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from myrabbi.reviewed.models import payload_bytes

TOPICS = ("prayer", "blessings", "shabbat", "holidays", "kashrut", "everyday-practice")


class CandidateEvidence(BaseModel):
    """A source the RETRIEVAL tool surfaced. Relevance is UNVERIFIED: the reviewer chooses, or
    replaces, the evidence. Only identifiers and hashes are stored (no source text is
    republished in the repository)."""

    model_config = ConfigDict(frozen=True)

    ref: str
    version_title: str
    language: str
    license_label: str  # provider-asserted, UNVERIFIED
    text_sha256: str
    retrieval_query: str


class CandidatePackage(BaseModel):
    """A QUESTION awaiting rabbinic review. It never contains a proposed answer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str = Field(min_length=1)
    topic: str
    canonical_question: str = Field(min_length=5, max_length=300)
    question_variants: tuple[str, ...] = ()
    retrieved_evidence: tuple[CandidateEvidence, ...] = ()
    reviewer_must_define: tuple[str, ...] = (
        "wording of the answer (written by the reviewer)",
        "which communities / traditions / authorities it applies to",
        "required and excluded circumstances, and exceptions",
        "which sources support it (select or replace the retrieved evidence)",
        "whether the matter is disputed (then it must not be a single definitive answer)",
    )
    proposed_answer: None = None  # always null: wording is the reviewer's
    status: Literal["UNAPPROVED-CANDIDATE"] = "UNAPPROVED-CANDIDATE"
    notes: str = "Generated question and evidence suggestions only. NOT reviewed. NOT an answer."

    @field_validator("topic")
    @classmethod
    def _known_topic(cls, v: str) -> str:
        if v not in TOPICS:
            raise ValueError(f"topic must be one of {TOPICS}")
        return v


class DecisionKind(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_RESEARCH = "request-research"
    NOTE = "note"


class ReviewDecision(BaseModel):
    model_config = ConfigDict(frozen=True)

    decision_id: str = Field(min_length=1)
    candidate_id: str
    kind: DecisionKind
    reviewer_id: str
    at: str = Field(min_length=10)
    reason: str = Field(default="", max_length=800)
    answer_id: str | None = None
    answer_version: int | None = None
    signature: str = ""

    def signing_payload(self) -> bytes:
        return payload_bytes("myrabbi-review-decision-v1", self, exclude={"signature"})
