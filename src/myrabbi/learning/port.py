"""The narrow port through which learning reads sources (read-only).

Tests satisfy ``SourcePort`` with an in-memory fake; ``LibrarySourcePort`` (``library_port.py``)
wraps the real retriever and library. The port never sees user text: only references and edition
titles cross it.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.sources.license import LicensePolicy
from myrabbi.sources.models import Language, SourceSegment


class EditionInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    version_title: str = Field(min_length=1)
    language: Language
    license: str  # raw provider label


class Neighbours(BaseModel):
    """Adjacent segment references WITHIN one edition (previous/next in stored order)."""

    model_config = ConfigDict(frozen=True)

    previous: str | None = None
    next: str | None = None


class CommentaryRef(BaseModel):
    model_config = ConfigDict(frozen=True)

    ref: str = Field(min_length=1, max_length=300)
    work_id: str = Field(min_length=1, max_length=300)
    version_title: str = Field(min_length=1, max_length=300)
    license: str


class SourcePort(Protocol):
    @property
    def policy(self) -> LicensePolicy: ...

    def editions(self, ref: str) -> tuple[EditionInfo, ...]:
        """Editions that hold text at exactly ``ref`` (RIGHTS_HOLD editions must be excluded)."""
        ...

    def fetch(self, ref: str, version_title: str) -> SourceSegment | None:
        """The segment at ``ref`` in that edition, or None. Must not guess between editions."""
        ...

    def neighbours(self, ref: str, version_title: str) -> Neighbours: ...

    def commentary_refs(self, ref: str) -> tuple[CommentaryRef, ...]:
        """Commentary segments recorded AS commenting on ``ref`` (not the reverse direction)."""
        ...
