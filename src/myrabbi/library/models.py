"""Knowledge-library records (Phase 1, section 5).

All records are immutable and versioned. A change of content never overwrites: it
creates ``record_version + 1`` (with the previous version retained). Two different
editions of "the same" text are two ``edition_id``s, never merged.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.sources.models import Language


class Collection(StrEnum):
    """Licence-separated collections. They live in separate database files."""

    CORE = "core"  # PD, CC0, verified CC-BY
    CC_BY_SA = "cc-by-sa"  # quarantined: never production-active without authorization


class WorkClass(StrEnum):
    WRITTEN_TORAH = "written-torah"
    PROPHETS_WRITINGS = "nevi'im-ketuvim"
    MISHNAH_TOSEFTA = "mishnah-tosefta"
    TALMUD = "talmud"
    MIDRASH = "midrash"
    COMMENTARY = "commentary"
    HALACHIC_CODE = "halachic-code"
    RESPONSA = "responsa"
    LITURGY = "liturgy"
    MUSSAR_PHILOSOPHY = "mussar-philosophy"
    KABBALAH_CHASIDUT = "kabbalah-chasidut"
    OTHER = "other"


class VerificationStatus(StrEnum):
    """Of the *edition record*, not of any halachic content."""

    UNVERIFIED = "UNVERIFIED"  # imported; provider-asserted license, nothing independent
    HASH_VERIFIED = "HASH_VERIFIED"  # bytes re-fetched and matched the pinned hash
    LICENSE_REVIEWED = "LICENSE_REVIEWED"  # a human reviewed the edition-level rights
    # Evidence of conflicting edition-level rights (e.g. the upstream source's own terms are
    # NC/SA while the aggregator labels the text public domain). Held editions are never
    # quotable and never returned by retrieval until a lawyer records LICENSE_REVIEWED.
    RIGHTS_HOLD = "RIGHTS_HOLD"
    SUPERSEDED = "SUPERSEDED"


class ProvenanceStep(BaseModel):
    model_config = ConfigDict(frozen=True)

    step: str
    detail: dict[str, str]


class WorkRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    work_id: str = Field(min_length=1)  # canonical title (Sefaria index title)
    record_version: int = Field(ge=1, default=1)
    he_title: str = ""
    en_title: str
    alt_names: tuple[str, ...] = ()
    author: str = ""
    classification: WorkClass = WorkClass.OTHER
    categories: tuple[str, ...] = ()
    composition_period: str = ""
    parent_work_id: str | None = None  # commentary -> base text
    related_work_ids: tuple[str, ...] = ()


class EditionRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    edition_id: str  # sha256(provider|work|version_title|language)
    record_version: int = Field(ge=1, default=1)
    work_id: str
    collection: Collection
    provider: str
    version_title: str
    language: Language
    original_language: str = ""  # e.g. "he", "arc"; "" if not stated
    publisher_or_source: str = ""
    translator: str = ""
    publication_info: str = ""
    source_url: str
    license_raw: str
    license_class: str
    upstream_object: str  # bucket object name
    upstream_generation: str
    upstream_md5: str
    content_sha256: str  # over canonical (ref, text) pairs
    segment_count: int
    imported_at: datetime
    provenance: tuple[ProvenanceStep, ...]
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    content_version: int = Field(ge=1, default=1)  # version under which segments are stored
    supersedes_version: int | None = None


class SegmentRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    edition_id: str
    edition_version: int
    ref: str = Field(min_length=1, max_length=400)
    ordinal: int = Field(ge=0)  # position within the edition, for context windows
    section_ref: str  # parent chapter/section
    text: str = Field(min_length=1)  # ORIGINAL, exactly as imported
    text_sha256: str


def edition_id_for(provider: str, work_id: str, version_title: str, language: str) -> str:
    return hashlib.sha256(
        "\x1f".join((provider, work_id, version_title, language)).encode()
    ).hexdigest()


def content_hash(pairs: list[tuple[str, str]]) -> str:
    h = hashlib.sha256()
    for ref, text in pairs:
        h.update(ref.encode())
        h.update(b"\x1e")
        h.update(text.encode())
        h.update(b"\x1d")
    return h.hexdigest()
