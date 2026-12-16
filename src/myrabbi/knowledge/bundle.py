"""JSON import/export of reviewed knowledge (``myrabbi-knowledge-bundle-v1``).

A bundle is data signed elsewhere (the reviewer's tool): records already carrying their approvals,
plus revocations. Import adds NOTHING a store would not accept on its own: every signature, hash
binding and production rule is re-verified by ``KnowledgeStore``. Import is ATOMIC: the whole
bundle is first tried against a scratch copy of the store; if any record fails, nothing is added.
No real approved records ship with this repository.

Shape::

    {"format": "myrabbi-knowledge-bundle-v1",
     "records": [ {"rtype": "claim"|"term"|"relationship"|"module", ...}, ... ],
     "revocations": [ {"record_id": ..., "reviewer_id": ..., "signature": ..., ...}, ... ]}
"""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from myrabbi.knowledge.models import KnowledgeRecord, KnowledgeRevocation
from myrabbi.knowledge.store import KnowledgeStore, KnowledgeStoreError

BUNDLE_FORMAT = "myrabbi-knowledge-bundle-v1"
MAX_BUNDLE_BYTES = 2_000_000
MAX_BUNDLE_RECORDS = 5000


class Bundle(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    format: Literal["myrabbi-knowledge-bundle-v1"]
    records: tuple[KnowledgeRecord, ...] = ()
    revocations: tuple[KnowledgeRevocation, ...] = ()


class ImportReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    records_added: int
    revocations_added: int


def parse_bundle(text: str) -> Bundle:
    if len(text.encode("utf-8", errors="replace")) > MAX_BUNDLE_BYTES:
        raise KnowledgeStoreError("bundle too large")
    try:
        bundle = Bundle.model_validate_json(text)
    except ValidationError as exc:
        raise KnowledgeStoreError("bundle is not a valid knowledge bundle") from exc
    if len(bundle.records) + len(bundle.revocations) > MAX_BUNDLE_RECORDS:
        raise KnowledgeStoreError("bundle has too many entries")
    return bundle


def export_bundle(store: KnowledgeStore) -> str:
    """Deterministic JSON of everything in the store (any status)."""
    bundle = Bundle(format=BUNDLE_FORMAT, records=store.records(), revocations=store.revocations())
    return json.dumps(
        json.loads(bundle.model_dump_json()), sort_keys=True, ensure_ascii=False, indent=1
    )


def import_bundle(store: KnowledgeStore, text: str) -> ImportReport:
    """Add a bundle to ``store`` all-or-nothing. Raises ``KnowledgeStoreError`` on any problem."""
    bundle = parse_bundle(text)
    scratch = KnowledgeStore(store.directory, production=store.production)
    try:
        for rec in store.records():
            scratch.add(rec)
        for old in store.revocations():
            scratch.revoke(old)
        for rec in bundle.records:
            scratch.add(rec)
        for rev in bundle.revocations:
            scratch.revoke(rev)
    finally:
        scratch.close()
    before_r, before_v = len(store), len(store.revocations())
    for rec in bundle.records:
        store.add(rec)
    for rev in bundle.revocations:
        store.revoke(rev)
    return ImportReport(
        records_added=len(store) - before_r,
        revocations_added=len(store.revocations()) - before_v,
    )
