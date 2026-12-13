"""Records of the reviewed-answer library (Phase 2, sections 3A, 14).

Everything is DATA signed by an enrolled HUMAN reviewer (Ed25519). Wording is written by the
reviewer, never by a model. Records are immutable and append-only: a changed answer is a new
*version*; an answer is withdrawn by a signed ``Revocation``; a disagreement between
reviewers is a signed ``ReviewerDissent`` that suspends the entry until resolved.
"""

from __future__ import annotations

import json
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.authority.scope import ScopeSpec
from myrabbi.authority.states import ReviewState
from myrabbi.citations import Citation


def canon(obj: Any) -> Any:
    """Deterministic JSON-able form: sets sorted, tuples/lists kept, enums by value."""
    if isinstance(obj, BaseModel):
        return canon(obj.model_dump(mode="python"))
    if isinstance(obj, dict):
        return {str(k): canon(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))}
    if isinstance(obj, (set, frozenset)):
        return sorted((canon(x) for x in obj), key=lambda x: json.dumps(x, sort_keys=True))
    if isinstance(obj, (list, tuple)):
        return [canon(x) for x in obj]
    if isinstance(obj, Enum):
        return obj.value
    return obj


def payload_bytes(domain: str, model: BaseModel, *, exclude: set[str]) -> bytes:
    data = {k: v for k, v in model.model_dump(mode="python").items() if k not in exclude}
    body = json.dumps(canon(data), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return f"{domain}\n{body}".encode()


class PinnedEvidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    citation: Citation
    slice_sha256: str


class StructuredVariant(BaseModel):
    """A structured question form (topic/intent/params). Used only when the library's matcher
    has been explicitly validated; otherwise exact fingerprints are the only match."""

    model_config = ConfigDict(frozen=True)

    topic: str
    intent: str
    params: tuple[tuple[str, str], ...] = ()


class ReviewedAnswer(BaseModel):
    model_config = ConfigDict(frozen=True)

    answer_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    supersedes: int | None = None  # the previous version this one replaces
    canonical_question: str = Field(min_length=1, max_length=500)
    variants: frozenset[str] = Field(min_length=1)  # sha256 fingerprints of reviewed phrasings
    structured_variants: tuple[StructuredVariant, ...] = ()
    text: str = Field(min_length=1, max_length=3000)  # reviewer-written wording, sent verbatim
    evidence: tuple[PinnedEvidence, ...] = Field(min_length=1)
    scope: ScopeSpec
    conflicts_with: frozenset[str] = frozenset()  # answer_ids a reviewer says may conflict
    corpus_version: str
    review_state: ReviewState
    review_date: str = Field(min_length=10)  # ISO date
    reviewer_id: str
    synthetic: bool = False
    signature: str = ""

    @property
    def evidence_hashes(self) -> tuple[str, ...]:
        return tuple(sorted(e.slice_sha256 for e in self.evidence))

    def signing_payload(self) -> bytes:
        return payload_bytes("myrabbi-reviewed-answer-v2", self, exclude={"signature"})


class Revocation(BaseModel):
    """Withdraws an answer (all versions when ``version`` is None)."""

    model_config = ConfigDict(frozen=True)

    answer_id: str
    version: int | None = None
    reason: str = Field(min_length=3, max_length=400)
    reviewer_id: str
    at: str = Field(min_length=10)
    signature: str = ""

    def signing_payload(self) -> bytes:
        return payload_bytes("myrabbi-revocation-v2", self, exclude={"signature"})


class ReviewerDissent(BaseModel):
    """A second authorised reviewer disagrees with an entry; it is suspended until a
    ``DissentResolution`` signed by an authorised reviewer closes it."""

    model_config = ConfigDict(frozen=True)

    dissent_id: str
    answer_id: str
    version: int
    reviewer_id: str
    note: str = Field(min_length=3, max_length=600)
    at: str = Field(min_length=10)
    signature: str = ""

    def signing_payload(self) -> bytes:
        return payload_bytes("myrabbi-dissent-v2", self, exclude={"signature"})


class DissentResolution(BaseModel):
    model_config = ConfigDict(frozen=True)

    dissent_id: str
    reviewer_id: str
    outcome: str = Field(min_length=3, max_length=400)
    at: str = Field(min_length=10)
    signature: str = ""

    def signing_payload(self) -> bytes:
        return payload_bytes("myrabbi-dissent-resolution-v2", self, exclude={"signature"})
