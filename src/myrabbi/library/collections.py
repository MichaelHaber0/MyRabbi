"""Licence-separated collections and the CC-BY-SA quarantine (Phase 1, section 4).

CORE  = Public Domain, CC0, CC-BY (edition-level, provider-asserted until reviewed).
CC-BY-SA = a SEPARATE database file with its own manifest. It is built so that the share-
alike obligations are *separable* from proprietary application code, but it is **not
activatable**: ``open_cc_by_sa_collection`` refuses unless a founder/legal authorization
record with ``status == "authorized"`` exists AND matches the manifest hash. The shipped
authorization record says ``not-authorized``.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.errors import FailClosedError
from myrabbi.library.models import Collection, EditionRecord
from myrabbi.library.store import LibraryStore
from myrabbi.sources.license import LicenseClass, LicensePolicy

CORE_POLICY = LicensePolicy.from_classes(
    {LicenseClass.PUBLIC_DOMAIN, LicenseClass.CC0, LicenseClass.CC_BY}
)
CC_BY_SA_POLICY = LicensePolicy.from_classes({LicenseClass.CC_BY_SA})


class CollectionNotAuthorizedError(FailClosedError):
    """CC-BY-SA collection use attempted without a valid authorization record."""


class ManifestEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    edition_id: str
    work_id: str
    version_title: str
    original_license: str  # as reported upstream
    attribution: str  # required credit line
    upstream_url: str
    modifications: str  # what MyRabbi changed (normalisation, segmentation)
    modification_record_sha256: str  # content hash after import


class SaManifest(BaseModel):
    model_config = ConfigDict(frozen=True)

    collection: str = Collection.CC_BY_SA.value
    distribution_restrictions: str = Field(
        default=(
            "Share-alike: adaptations of these texts, including this database and any derived "
            "index, must be offered under the same or a compatible licence. Do not combine with "
            "proprietary application code in one distributed artifact. Reviewed by: NOBODY YET."
        )
    )
    entries: tuple[ManifestEntry, ...] = ()

    def digest(self) -> str:
        return hashlib.sha256(
            json.dumps(self.model_dump(mode="json"), sort_keys=True).encode()
        ).hexdigest()


def manifest_for(store: LibraryStore) -> SaManifest:
    entries = []
    for e in store.editions():
        entries.append(_entry(e))
    return SaManifest(entries=tuple(sorted(entries, key=lambda x: x.edition_id)))


def _entry(e: EditionRecord) -> ManifestEntry:
    return ManifestEntry(
        edition_id=e.edition_id,
        work_id=e.work_id,
        version_title=e.version_title,
        original_license=e.license_raw,
        attribution=f"{e.work_id} - {e.version_title} ({e.publisher_or_source or e.provider}), "
        f"{e.license_raw}, via {e.source_url}",
        upstream_url=e.source_url,
        modifications="Segmented into addressable units; text content unchanged except as "
        "recorded by the pinned content hash.",
        modification_record_sha256=e.content_sha256,
    )


def open_cc_by_sa_collection(db_path: Path, authorization_path: Path) -> LibraryStore:
    """Open the quarantined collection - only with a matching, explicit authorization."""
    try:
        auth = json.loads(authorization_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CollectionNotAuthorizedError("authorization record unreadable") from exc
    if auth.get("status") != "authorized":
        raise CollectionNotAuthorizedError(
            f"CC-BY-SA collection is {auth.get('status')!r}; explicit authorization required"
        )
    store = LibraryStore(db_path, collection=Collection.CC_BY_SA, policy=CC_BY_SA_POLICY)
    if auth.get("manifest_sha256") != manifest_for(store).digest():
        store.close()
        raise CollectionNotAuthorizedError("authorization does not match the current manifest")
    return store
