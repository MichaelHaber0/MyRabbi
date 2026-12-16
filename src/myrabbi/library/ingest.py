"""Ingestion of Sefaria-Export editions into the library, licence-gated and pinned.

Flow per candidate object (from the license inventory or a lock file):
  licence (as reported in the file) -> LicensePolicy for the target collection ->
  schema -> deterministic refs -> immutable insert with provenance chain.
Anything not clearly storable is *skipped and counted*, never loaded "for later".
Fetching is read-only against the public bucket; no text is sent to any external service.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from myrabbi.errors import FailClosedError
from myrabbi.library.collections import CC_BY_SA_POLICY, CORE_POLICY
from myrabbi.library.models import (
    Collection,
    EditionRecord,
    ProvenanceStep,
    WorkClass,
    WorkRecord,
    edition_id_for,
)
from myrabbi.library.refs import UnsupportedShape, rows_from_version
from myrabbi.library.store import LibraryStore
from myrabbi.sources.license import classify_license

BUCKET_URL = "https://storage.googleapis.com/sefaria-export/"
TOOL = "myrabbi-ingest@1"
_LANG = {"he": "he", "en": "en", "arc": "arc"}


class IngestError(FailClosedError):
    """An object could not be ingested (reported, never silently dropped)."""


@dataclass
class IngestReport:
    ingested: int = 0
    unchanged: int = 0
    skipped_license: int = 0
    skipped_shape: int = 0
    failed: int = 0
    segments: int = 0
    notes: list[str] = field(default_factory=list)


def classify_work(categories: tuple[str, ...]) -> WorkClass:
    top = categories[0] if categories else ""
    if top == "Tanakh":
        return WorkClass.WRITTEN_TORAH if "Torah" in categories else WorkClass.PROPHETS_WRITINGS
    if top in {"Mishnah", "Tosefta"}:
        return WorkClass.MISHNAH_TOSEFTA
    if top == "Talmud":
        return WorkClass.COMMENTARY if "Commentary" in categories else WorkClass.TALMUD
    if top == "Midrash":
        return WorkClass.MIDRASH
    if top == "Halakhah":
        return WorkClass.COMMENTARY if "Commentary" in categories else WorkClass.HALACHIC_CODE
    if top == "Responsa":
        return WorkClass.RESPONSA
    if top == "Liturgy":
        return WorkClass.LITURGY
    if top in {"Musar", "Jewish Thought"}:
        return WorkClass.MUSSAR_PHILOSOPHY
    if top in {"Kabbalah", "Chasidut"}:
        return WorkClass.KABBALAH_CHASIDUT
    return WorkClass.COMMENTARY if "Commentary" in categories else WorkClass.OTHER


def fetch_json(name: str, retries: int = 4) -> tuple[Any, bytes]:
    url = BUCKET_URL + urllib.parse.quote(name)
    delay = 1.0
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MyRabbi-Ingest/0.1"})  # noqa: S310
            with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310
                raw = bytes(resp.read())
            return json.loads(raw), raw
        except (urllib.error.URLError, TimeoutError):
            if attempt == retries - 1:
                raise
            time.sleep(delay)
            delay *= 2
    raise IngestError("unreachable")


def ingest_object(
    store: LibraryStore,
    *,
    object_name: str,
    generation: str,
    md5: str,
    version: dict[str, Any],
    schema: dict[str, Any],
    categories: tuple[str, ...],
) -> tuple[EditionRecord, bool]:
    """Ingest one already-fetched version file. Raises SourceRejectedError/UnsupportedShape."""
    license_raw = str(version.get("license", ""))
    policy = CORE_POLICY if store.collection is Collection.CORE else CC_BY_SA_POLICY
    lclass = classify_license(license_raw)
    if not policy.may_store(lclass):
        from myrabbi.errors import SourceRejectedError

        raise SourceRejectedError(f"licence {license_raw!r} not storable in {store.collection}")
    lang = _LANG.get(str(version.get("actualLanguage") or version.get("language")))
    if lang is None:
        lang = _LANG.get(str(version.get("language")), "en")
    rows = rows_from_version(version, schema)

    title = str(version["title"])
    work = store.add_work(
        WorkRecord(
            work_id=title,
            he_title=str(version.get("heTitle", "")),
            en_title=title,
            categories=categories,
            classification=classify_work(categories),
        )
    )
    version_title = str(version["versionTitle"])
    ed = EditionRecord(
        edition_id=edition_id_for("sefaria", work.work_id, version_title, lang),
        work_id=work.work_id,
        collection=store.collection,
        provider="sefaria",
        version_title=version_title,
        language=lang,
        original_language=str(version.get("language", "")),
        publisher_or_source=str(version.get("versionSource", "")),
        source_url=BUCKET_URL + urllib.parse.quote(object_name),
        license_raw=license_raw,
        license_class=lclass.value,
        upstream_object=object_name,
        upstream_generation=generation,
        upstream_md5=md5,
        content_sha256="0" * 64,  # recomputed by the store
        segment_count=len(rows),
        imported_at=datetime.now(UTC),
        provenance=(
            ProvenanceStep(
                step="upstream",
                detail={
                    "provider": "Sefaria-Export",
                    "object": object_name,
                    "generation": generation,
                    "md5": md5,
                    "license_as_reported": license_raw,
                    "license_assertion": "provider-asserted; not independently verified",
                },
            ),
            ProvenanceStep(
                step="import", detail={"tool": TOOL, "ref_scheme": "myrabbi-canonical-v1"}
            ),
        ),
    )
    return store.add_edition(ed, rows)


_ = UnsupportedShape
