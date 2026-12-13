"""Inputs to verification, assembled by trusted code (never by a model)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.authority.scope import NO_PROFILE, ProfileSnapshot
from myrabbi.classification.classes import QuestionClass
from myrabbi.validation.answer import DraftAnswer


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


__all__ = ["NO_PROFILE", "ProfileSnapshot", "VerificationRequest", "VersionPins"]
