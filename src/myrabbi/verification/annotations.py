"""Reviewed annotations that layers 7-11 consult.

An annotation says *how a stored segment functions* (is this the accepted ruling, a
rejected opinion, a minhag of one community, ...), which exceptions must accompany it,
and which segments dispute it. They are DATA with a review state; the system never
generates them with a model. Without an annotation the relevant layers are UNKNOWN.
The Phase 1 production corpus ships with NO halachic annotations; tests use synthetic ones.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.authority.states import ReviewState


class EvidenceRole(StrEnum):
    ACCEPTED_RULING = "accepted-ruling"
    MAJORITY_OPINION = "majority-opinion"
    MINORITY_OPINION = "minority-opinion"
    REJECTED_OPINION = "rejected-opinion"  # e.g. an opinion the Gemara rejects
    QUESTION_OR_CHALLENGE = "question-or-challenge"
    NARRATIVE = "narrative"


class SegmentAnnotation(BaseModel):
    model_config = ConfigDict(frozen=True)

    annotation_id: str = Field(min_length=1)
    ref: str = Field(min_length=1)
    version_title: str = Field(min_length=1)
    role: EvidenceRole
    review_state: ReviewState
    traditions: frozenset[str] = frozenset()  # empty = no tradition scope was established
    minhag: bool = False
    applies_to: frozenset[str] = frozenset()  # circumstance tags the ruling covers
    exceptions: tuple[str, ...] = ()  # refs that must be co-presented
    disputed_by: tuple[str, ...] = ()  # refs recording a disagreement
    reviewer: str | None = None


class AnnotationProvider(Protocol):
    def annotation_for(self, ref: str, version_title: str) -> SegmentAnnotation | None: ...


class InMemoryAnnotations:
    def __init__(self, annotations: tuple[SegmentAnnotation, ...] = ()) -> None:
        self._by_key = {(a.ref, a.version_title): a for a in annotations}

    def add(self, annotation: SegmentAnnotation) -> None:
        self._by_key[(annotation.ref, annotation.version_title)] = annotation

    def annotation_for(self, ref: str, version_title: str) -> SegmentAnnotation | None:
        return self._by_key.get((ref, version_title))
