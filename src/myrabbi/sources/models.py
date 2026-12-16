"""Source segment model: original language text + exact reference + edition + provenance.

Every field is mandatory; there is no "unknown edition". A segment missing any of
them cannot be constructed (pydantic ValidationError), so downstream code can rely on it.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

Language = Literal["he", "arc", "en"]
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Edition(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider: str = Field(min_length=1)  # e.g. "sefaria"
    version_title: str = Field(min_length=1)
    version_source: str = Field(min_length=1)  # upstream edition origin as reported
    license: str = Field(min_length=1)  # raw license string as reported by the provider
    language: Language


class Provenance(BaseModel):
    model_config = ConfigDict(frozen=True)

    fetched_at: datetime
    url: HttpUrl
    # Pin of the upstream data snapshot: API version string or git commit of an export.
    snapshot: str = Field(min_length=1)
    content_sha256: str

    @field_validator("content_sha256")
    @classmethod
    def _check_hash(cls, v: str) -> str:
        if not _SHA256.fullmatch(v):
            raise ValueError("content_sha256 must be 64 lowercase hex chars")
        return v


class SourceSegment(BaseModel):
    model_config = ConfigDict(frozen=True)

    ref: str = Field(min_length=1, max_length=300)  # exact canonical reference
    work: str = Field(min_length=1)
    text: str = Field(min_length=1)
    edition: Edition
    provenance: Provenance

    @field_validator("ref")
    @classmethod
    def _ref_clean(cls, v: str) -> str:
        if v != v.strip() or any(ord(c) < 32 for c in v):
            raise ValueError("ref must not contain control chars or surrounding whitespace")
        return v

    @model_validator(mode="after")
    def _hash_matches_text(self) -> SourceSegment:
        if sha256_text(self.text) != self.provenance.content_sha256:
            raise ValueError("provenance.content_sha256 does not match text")
        return self
