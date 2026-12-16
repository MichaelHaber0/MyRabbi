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
    other_traditions: tuple[
        Declared, ...
    ] = ()  # further traditions the user declared (mixed homes)
    community: Declared | None = None
    primary_authorities: tuple[Declared, ...] = ()
    topic_authorities: dict[str, Declared] = Field(default_factory=dict)
    minhagim: tuple[Declared, ...] = ()
    denied_minhagim: tuple[Declared, ...] = ()  # customs the user said they do NOT follow
    nusach: Declared | None = None
    preferred_language: Declared | None = None
    # The user's OWN rabbi. Sensitive, never sent to any model, and deliberately NOT a general
    # authority: it is never part of ``primary_authorities`` and never reaches the snapshot, so it
    # cannot authorise a reviewed answer (Phase 3).
    personal_rabbi: Declared | None = None
    relevant_location: Declared | None = None  # only if the user volunteers it
    learning_preferences: tuple[Declared, ...] = ()
    answer_style: Declared | None = None  # "concise" | "detailed" (presentation only)

    def digest(self) -> str:
        body = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(body.encode()).hexdigest()

    def declared_tradition(self) -> str | None:
        """The tradition only if clearly declared; UNSURE/CONFLICTING/absent -> None."""
        if self.tradition and self.tradition.status is DeclStatus.DECLARED:
            return self.tradition.value
        return None

    def snapshot(self) -> ProfileSnapshot:
        """Privacy-minimised verification view: declared ids only. UNSURE/CONFLICTING
        declarations are omitted (unknown is never treated as a value)."""

        def ids(items: tuple[Declared | None, ...]) -> frozenset[str]:
            return frozenset(slug(d.value) for d in items if d and d.status is DeclStatus.DECLARED)

        trad = self.declared_tradition()
        trads = ids((self.tradition, *self.other_traditions))
        return ProfileSnapshot.build(
            version=str(self.version),
            traditions=trads | ({slug(trad)} if trad else set()),
            communities=ids((self.community,)),
            authorities=ids(self.primary_authorities),
            topic_authorities={
                topic: ids((d,)) for topic, d in self.topic_authorities.items() if ids((d,))
            },
            customs=ids(self.minhagim),
            denied_customs=ids(self.denied_minhagim),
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
        return ProfileSnapshot.build(
            version=f"overlay-of-{self.version}", traditions=frozenset({slug(tradition)})
        )


def slug(value: str) -> str:
    """Stable opaque id for a declared value (casefold, hyphenated, no free text kept)."""
    return "-".join(value.casefold().split())[:80]


def _status(d: Declared | None) -> DeclStatus | None:
    return d.status if d else None
