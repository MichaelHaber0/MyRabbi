"""``KnowledgeStore``: versioned, append-only store of reviewed knowledge records.

Mirrors ``ReviewedAnswerLibrary``:

* Records are immutable; a changed record is a new consecutive version declaring ``supersedes``.
* **Eligibility is recomputed on every read, never cached**: latest version, not revoked, status
  APPROVED, approval present, content hash bound, Ed25519 signature valid with the reviewer's key
  not revoked, reviewer authorised for the topic, and no synthetic record/reviewer in production.
* ``production=True`` makes the store STRICT: ``add`` accepts only fully valid APPROVED records,
  refuses synthetic ones, and requires a production ``ReviewerDirectory`` (which itself refuses
  synthetic reviewers). Loading a persisted log aborts on the first bad record.
* ``production=False`` is a workspace: any structurally valid record may be held (drafts, edited
  records), but an ineligible record is never returned by ``eligible``/``check`` to the composer.
* Storage is an append-only log: in memory (default) or SQLite (immutable rows). The SQLite
  connection is closed by ``close()`` / the context manager.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from types import TracebackType
from typing import Protocol

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from myrabbi.knowledge.models import (
    KnowledgeError,
    KnowledgeRecord,
    KnowledgeRevocation,
    KnowledgeStatus,
    Relationship,
    RelationshipKind,
)
from myrabbi.reviewed.directory import ReviewerDirectory

_RECORD = TypeAdapter(KnowledgeRecord)

SUPERSEDED = "SUPERSEDED"
REVOKED = "REVOKED"
NOT_APPROVED = "NOT_APPROVED"
APPROVAL_MISSING = "APPROVAL_MISSING"
HASH_MISMATCH = "CONTENT_HASH_MISMATCH"
SIGNATURE_INVALID = "SIGNATURE_OR_KEY_INVALID"
NOT_AUTHORISED = "REVIEWER_NOT_AUTHORISED_FOR_TOPIC"
SYNTHETIC_IN_PRODUCTION = "SYNTHETIC_IN_PRODUCTION"
SYNTHETIC_MISMATCH = "SYNTHETIC_FLAG_MISMATCH"


class KnowledgeStoreError(KnowledgeError):
    """A write or load was refused (bad signature, production rule, immutability, ...)."""


class Backend(Protocol):
    def append(self, kind: str, body: str) -> None: ...
    def load(self) -> list[tuple[str, str]]: ...
    def close(self) -> None: ...


class MemoryBackend:
    def __init__(self) -> None:
        self._rows: list[tuple[str, str]] = []

    def append(self, kind: str, body: str) -> None:
        self._rows.append((kind, body))

    def load(self) -> list[tuple[str, str]]:
        return list(self._rows)

    def close(self) -> None:
        return None


class SqliteBackend:
    """Append-only SQLite log. UPDATE and DELETE abort (defence against accidental overwrite; a
    hostile process with file access can still replace the file)."""

    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(str(path), isolation_level=None)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS log (seq INTEGER PRIMARY KEY AUTOINCREMENT, "
            "kind TEXT NOT NULL, body TEXT NOT NULL)"
        )
        for op in ("UPDATE", "DELETE"):
            self._db.execute(
                f"CREATE TRIGGER IF NOT EXISTS immutable_log_{op.lower()} BEFORE {op} ON log "
                "BEGIN SELECT RAISE(ABORT, 'immutable record'); END"
            )

    def append(self, kind: str, body: str) -> None:
        self._db.execute("INSERT INTO log(kind, body) VALUES (?, ?)", (kind, body))

    def load(self) -> list[tuple[str, str]]:
        rows = self._db.execute("SELECT kind, body FROM log ORDER BY seq").fetchall()
        return [(str(k), str(b)) for k, b in rows]

    def close(self) -> None:
        self._db.close()


class Eligibility(BaseModel):
    """Why a record can or cannot be used right now. ``record`` is set only if ``reasons`` is
    empty."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    record: KnowledgeRecord | None = None
    reasons: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return self.record is not None and not self.reasons


class KnowledgeStore:
    def __init__(
        self,
        directory: ReviewerDirectory,
        *,
        production: bool,
        backend: Backend | None = None,
    ) -> None:
        if production and not directory.production:
            raise KnowledgeStoreError("a production store needs a production reviewer directory")
        self._dir = directory
        self._production = production
        self._backend: Backend = backend if backend is not None else MemoryBackend()
        self._records: dict[tuple[str, int], KnowledgeRecord] = {}
        self._revocations: list[KnowledgeRevocation] = []
        self._closed = False
        try:
            self._replay(self._backend.load())
        except BaseException:
            self._backend.close()
            raise

    @classmethod
    def open_sqlite(
        cls, path: Path | str, directory: ReviewerDirectory, *, production: bool
    ) -> KnowledgeStore:
        return cls(directory, production=production, backend=SqliteBackend(path))

    # ---- lifecycle ----------------------------------------------------------------------------

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._backend.close()

    def __enter__(self) -> KnowledgeStore:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    @property
    def production(self) -> bool:
        return self._production

    @property
    def directory(self) -> ReviewerDirectory:
        return self._dir

    # ---- writes -------------------------------------------------------------------------------

    def add(self, record: KnowledgeRecord, *, _persist: bool = True) -> None:
        if self._production:
            if record.status is not KnowledgeStatus.APPROVED:
                raise KnowledgeStoreError("a production store holds only APPROVED records")
            bad = self._approval_problems(record)
            if bad:
                raise KnowledgeStoreError(f"record not eligible for production: {','.join(bad)}")
        key = (record.record_id, record.version)
        existing = self._records.get(key)
        if existing is not None:
            if existing == record:
                return  # idempotent re-add
            raise KnowledgeStoreError(
                f"{record.record_id} v{record.version} already exists; changes need a new version"
            )
        kinds = {r.rtype for (rid, _v), r in self._records.items() if rid == record.record_id}
        if kinds and kinds != {record.rtype}:
            raise KnowledgeStoreError("a record id cannot change its record type")
        latest = self._latest_version(record.record_id)
        if record.version != (latest + 1 if latest else 1):
            raise KnowledgeStoreError("versions must be consecutive starting at 1")
        if latest and record.supersedes != latest:
            raise KnowledgeStoreError("a new version must declare supersedes = current latest")
        if not latest and record.supersedes is not None:
            raise KnowledgeStoreError("a first version cannot supersede anything")
        self._records[key] = record
        if _persist:
            self._backend.append("record", record.model_dump_json())

    def revoke(self, rev: KnowledgeRevocation, *, _persist: bool = True) -> None:
        versions = [v for (rid, v) in self._records if rid == rev.record_id]
        if not versions:
            raise KnowledgeStoreError("cannot revoke an unknown record")
        if rev.version is not None and rev.version not in versions:
            raise KnowledgeStoreError("cannot revoke an unknown version")
        topic = self._records[(rev.record_id, max(versions))].topic
        if not self._dir.can_revoke(rev.reviewer_id):
            raise KnowledgeStoreError("reviewer may not revoke")
        if not self._dir.verify(rev.reviewer_id, rev.signing_payload(), rev.signature):
            raise KnowledgeStoreError("revocation signature invalid, key revoked or not enrolled")
        if not self._dir.authorized_for(rev.reviewer_id, topic):
            raise KnowledgeStoreError("reviewer is not authorised for this topic")
        self._revocations.append(rev)
        if _persist:
            self._backend.append("revocation", rev.model_dump_json())

    # ---- reads --------------------------------------------------------------------------------

    def _latest_version(self, record_id: str) -> int:
        return max((v for (rid, v) in self._records if rid == record_id), default=0)

    def get(self, record_id: str, version: int | None = None) -> KnowledgeRecord | None:
        """The stored record in ANY state (for tools). Use ``check`` to know if it is usable."""
        v = version or self._latest_version(record_id)
        return self._records.get((record_id, v))

    def records(self) -> tuple[KnowledgeRecord, ...]:
        return tuple(self._records[k] for k in sorted(self._records))

    def revocations(self) -> tuple[KnowledgeRevocation, ...]:
        return tuple(self._revocations)

    def __len__(self) -> int:
        return len(self._records)

    def is_revoked(self, record_id: str, version: int) -> bool:
        stored = self._records.get((record_id, version))
        if stored is not None and stored.status is KnowledgeStatus.REVOKED:
            return True
        return any(
            r.record_id == record_id and (r.version is None or r.version == version)
            for r in self._revocations
        )

    def _approval_problems(self, record: KnowledgeRecord) -> list[str]:
        out: list[str] = []
        ap = record.approval
        if ap is None:
            return [APPROVAL_MISSING]
        if record.synthetic and self._production:
            out.append(SYNTHETIC_IN_PRODUCTION)
        if ap.synthetic != record.synthetic:
            out.append(SYNTHETIC_MISMATCH)
        if ap.content_hash != record.content_hash():
            out.append(HASH_MISMATCH)
        if not self._dir.verify(ap.reviewer_id, record.approval_payload(ap), ap.signature):
            out.append(SIGNATURE_INVALID)
            if self._production and self._dir.is_synthetic(ap.reviewer_id):
                out.append(SYNTHETIC_IN_PRODUCTION)
        elif not self._dir.authorized_for(ap.reviewer_id, record.topic):
            out.append(NOT_AUTHORISED)
        return list(dict.fromkeys(out))

    def ineligibility(self, record: KnowledgeRecord) -> tuple[str, ...]:
        """Every reason ``record`` cannot be used for anyone right now (empty = usable)."""
        out: list[str] = []
        if record.version != self._latest_version(record.record_id):
            out.append(SUPERSEDED)
        if self.is_revoked(record.record_id, record.version):
            out.append(REVOKED)
        if record.status is not KnowledgeStatus.APPROVED:
            if record.status is not KnowledgeStatus.REVOKED:
                out.append(NOT_APPROVED)
        else:
            out.extend(self._approval_problems(record))
        return tuple(dict.fromkeys(out))

    def check(self, record_id: str, version: int | None = None) -> Eligibility:
        rec = self.get(record_id, version)
        if rec is None:
            return Eligibility(reasons=("MISSING",))
        reasons = self.ineligibility(rec)
        return Eligibility(record=None if reasons else rec, reasons=reasons)

    def eligible(self, record_id: str, version: int | None = None) -> KnowledgeRecord | None:
        return self.check(record_id, version).record

    def eligible_relationships(
        self, kind: RelationshipKind | None = None
    ) -> Iterator[Relationship]:
        """Currently usable relationships (latest version, approved, signed, not revoked)."""
        for rid in sorted({rid for (rid, _v) in self._records}):
            rec = self.eligible(rid)
            if isinstance(rec, Relationship) and (kind is None or rec.kind is kind):
                yield rec

    # ---- persistence --------------------------------------------------------------------------

    def _replay(self, rows: list[tuple[str, str]]) -> None:
        """Re-verify every logged record and revocation. A bad row aborts the load."""
        for kind, body in rows:
            try:
                if kind == "record":
                    self.add(_RECORD.validate_json(body), _persist=False)
                elif kind == "revocation":
                    self.revoke(KnowledgeRevocation.model_validate_json(body), _persist=False)
                else:
                    raise KnowledgeStoreError(f"unknown log row kind {kind!r}")
            except ValidationError as exc:
                raise KnowledgeStoreError("a stored record failed validation") from exc
