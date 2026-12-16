"""``InternalDraft``: educational/generated text that may reach reviewers but never users.

Any explanation, summary or paraphrase (model- or engineering-written) is an ``InternalDraft``.
It is deliberately NOT a member of ``LearningOutput``'s item union, its ``str``/``repr``
withhold the text, ``can_seal`` is always False, and the only way out of this package is a
``ReviewSink``.

Python cannot make this airtight (``model_dump`` still returns the text); it is a guard rail on top
of the real defences: the output union excludes it and ``render_plain`` refuses it.
"""

from __future__ import annotations

import hashlib
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from myrabbi.learning.models import LearningError


class InternalDraft(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["explanation", "summary", "other"] = "explanation"
    origin: Literal["model", "engineering"]
    generator: str = Field(default="", max_length=80)
    source_refs: tuple[str, ...] = Field(min_length=1)  # the passages the draft is about
    draft_text: str = Field(min_length=1, max_length=6000)
    status: Literal["INTERNAL-DRAFT-NOT-REVIEWED"] = "INTERNAL-DRAFT-NOT-REVIEWED"

    @model_validator(mode="after")
    def _refs_are_pointers(self) -> InternalDraft:
        if any(not r.strip() or len(r) > 300 for r in self.source_refs):
            raise ValueError("source refs must be non-empty reference strings")
        return self

    @property
    def draft_id(self) -> str:
        body = "\x1f".join((self.kind, self.origin, self.generator, self.draft_text))
        return hashlib.sha256(body.encode()).hexdigest()[:16]

    @property
    def can_seal(self) -> bool:
        """Always False: a draft is never sendable, whatever its content."""
        return False

    def __str__(self) -> str:
        return f"<InternalDraft {self.draft_id} withheld>"

    def __repr__(self) -> str:
        return self.__str__()

    def as_review_component(self) -> dict[str, str]:
        """Shape of one DRAFT component in a review package (kind, origin, generator, text).
        UNVERIFIED against the reviewer app's loader; the review pathway owns the final format."""
        return {
            "kind": self.kind,
            "origin": self.origin,
            "generator": self.generator,
            "text": self.draft_text,
        }


class DraftExplainer(Protocol):
    """Optional producer of drafts (e.g. a local model). Its output is untrusted by definition."""

    def draft(self, ref: str, text: str) -> InternalDraft | None: ...


class ReviewSink(Protocol):
    """The review pathway. Receives drafts; returns nothing a user could see."""

    def submit(self, draft: InternalDraft) -> None: ...


class InMemoryReviewQueue:
    def __init__(self) -> None:
        self._drafts: list[InternalDraft] = []

    def submit(self, draft: InternalDraft) -> None:
        if not isinstance(draft, InternalDraft):
            raise LearningError("only InternalDraft objects may enter the review queue")
        self._drafts.append(draft)

    def drafts(self) -> tuple[InternalDraft, ...]:
        return tuple(self._drafts)


def require_sendable(obj: Any) -> None:
    """Raise if ``obj`` is (or contains) a draft. Call before any text leaves the package."""
    if isinstance(obj, InternalDraft):
        raise LearningError("an InternalDraft can never be sent to a user")
    if isinstance(obj, (list, tuple, set, frozenset)):
        for x in obj:
            require_sendable(x)
