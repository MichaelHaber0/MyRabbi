"""Inputs to verification, assembled by trusted code (never by a model)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.classification.classes import QuestionClass
from myrabbi.validation.answer import DraftAnswer


class ProfileSnapshot(BaseModel):
    """What verification may know about the asker: only what they voluntarily declared."""

    model_config = ConfigDict(frozen=True)

    version: str = Field(min_length=1)
    digest: str = Field(min_length=1)
    tradition: str | None = None  # None = not declared. Never inferred.


NO_PROFILE = ProfileSnapshot(version="none", digest="none", tradition=None)


class VersionPins(BaseModel):
    model_config = ConfigDict(frozen=True)

    corpus_version: str = Field(min_length=1)
    constitution_version: str = Field(min_length=1)
    authority_policy_version: str = Field(min_length=1)


class VerificationRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    user_hash: str = Field(min_length=1)
    question_hash: str = Field(min_length=1)
    question_class: QuestionClass
    requested_refs: tuple[str, ...] = ()  # parsed from the question by trusted code
    profile: ProfileSnapshot = NO_PROFILE
    pins: VersionPins
    draft: DraftAnswer
    approved_answer_id: str | None = None  # set only by the trusted approved-library lookup
