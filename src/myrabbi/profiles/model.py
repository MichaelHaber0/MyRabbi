"""User profile schema and privacy boundaries (Phase 1, section 9).

* Every value is **voluntarily declared by the user**; there is no API that accepts a name,
  phone number, location or message text and derives a tradition/practice from it.
* Declarations may be UNSURE or CONFLICTING; those never count as a declared tradition.
* No default tradition exists (not Ashkenazi, not Sephardi, not anything).
* Comparative learning ("how would Sephardim hold?") uses a transient overlay and never
  modifies or persists the stored profile.
* Profiles are versioned and hashed; verification records bind to ``(version, digest)``.
"""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.verification.context import ProfileSnapshot


class DeclStatus(StrEnum):
    DECLARED = "declared"
    UNSURE = "unsure"  # "I'm not sure / mixed" - recorded as such
    CONFLICTING = "conflicting"  # user gave incompatible answers; needs clarification


class Declared(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    value: str = Field(min_length=1, max_length=120)
    status: DeclStatus = DeclStatus.DECLARED
    source: Literal["user-declared"] = "user-declared"  # the only representable provenance


class Profile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = Field(ge=1, default=1)
    tradition: Declared | None = None
    community: Declared | None = None
    primary_authorities: tuple[Declared, ...] = ()
    topic_authorities: dict[str, Declared] = Field(default_factory=dict)
    minhagim: tuple[Declared, ...] = ()
    nusach: Declared | None = None
    preferred_language: Declared | None = None
    personal_rabbi: Declared | None = None  # sensitive; never sent to any model
    relevant_location: Declared | None = None  # only if the user volunteers it
    learning_preferences: tuple[Declared, ...] = ()

    def digest(self) -> str:
        body = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(body.encode()).hexdigest()

    def declared_tradition(self) -> str | None:
        """The tradition only if clearly declared; UNSURE/CONFLICTING/absent -> None."""
        if self.tradition and self.tradition.status is DeclStatus.DECLARED:
            return self.tradition.value
        return None

    def snapshot(self) -> ProfileSnapshot:
        return ProfileSnapshot(
            version=str(self.version), digest=self.digest(), tradition=self.declared_tradition()
        )

    def with_update(self, **fields: Declared | tuple[Declared, ...] | None) -> Profile:
        """A new version with explicitly supplied declarations (never inferred)."""
        return self.model_copy(update={**fields, "version": self.version + 1})

    def conflicts(self) -> list[str]:
        out = [
            n
            for n in ("tradition", "community", "nusach")
            if _status(getattr(self, n)) is DeclStatus.CONFLICTING
        ]
        return out

    def comparative_overlay(self, tradition: str) -> ProfileSnapshot:
        """Transient snapshot for learning what another tradition holds. NOT persisted and
        marked in its version so records made under it can never be mistaken for the user's."""
        snap = ProfileSnapshot(
            version=f"overlay-of-{self.version}",
            digest=hashlib.sha256(f"{self.digest()}|{tradition}".encode()).hexdigest(),
            tradition=tradition,
        )
        return snap


def _status(d: Declared | None) -> DeclStatus | None:
    return d.status if d else None
