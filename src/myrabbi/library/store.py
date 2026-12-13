"""Append-only SQLite library store.

* Records are inserted, never updated or deleted: SQLite triggers abort UPDATE/DELETE on
  works/editions/segments (defence against accidental overwrite; a hostile process with
  file access can still replace the file - see SECURITY.md).
* Re-importing identical content is a no-op; changed content becomes ``record_version+1``
  and the old version stays readable.
* ``LibraryStore`` implements the ``SegmentSource`` protocol used by verification, so the
  same quotation checks run against the full library.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path

from myrabbi.errors import FailClosedError, SourceRejectedError
from myrabbi.library.models import (
    Collection,
    EditionRecord,
    SegmentRecord,
    VerificationStatus,
    WorkRecord,
    content_hash,
)
from myrabbi.sources.license import LicensePolicy, classify_license
from myrabbi.sources.models import Edition, Provenance, SourceSegment, sha256_text

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS works (
  work_id TEXT NOT NULL, record_version INTEGER NOT NULL, body TEXT NOT NULL,
  PRIMARY KEY (work_id, record_version));
CREATE TABLE IF NOT EXISTS editions (
  edition_id TEXT NOT NULL, record_version INTEGER NOT NULL, work_id TEXT NOT NULL,
  version_title TEXT NOT NULL, language TEXT NOT NULL, license_class TEXT NOT NULL,
  content_sha256 TEXT NOT NULL, verification_status TEXT NOT NULL, body TEXT NOT NULL,
  PRIMARY KEY (edition_id, record_version));
CREATE INDEX IF NOT EXISTS ix_ed_work ON editions(work_id, version_title);
CREATE TABLE IF NOT EXISTS segments (
  edition_id TEXT NOT NULL, edition_version INTEGER NOT NULL, ref TEXT NOT NULL,
  ordinal INTEGER NOT NULL, section_ref TEXT NOT NULL, text TEXT NOT NULL,
  text_sha256 TEXT NOT NULL,
  PRIMARY KEY (edition_id, edition_version, ref));
CREATE INDEX IF NOT EXISTS ix_seg_order ON segments(edition_id, edition_version, ordinal);
CREATE INDEX IF NOT EXISTS ix_seg_section ON segments(edition_id, edition_version, section_ref);
CREATE INDEX IF NOT EXISTS ix_seg_ref ON segments(ref);
"""

_IMMUTABLE = ("works", "editions", "segments")


class LibraryError(FailClosedError):
    """Library invariant violated."""


class LibraryStore:
    def __init__(
        self,
        path: Path | str = ":memory:",
        *,
        collection: Collection = Collection.CORE,
        policy: LicensePolicy | None = None,
    ) -> None:
        self.collection = collection
        self._policy = policy or LicensePolicy()
        self._db = sqlite3.connect(str(path), isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.executescript(_SCHEMA)
        for t in _IMMUTABLE:
            for op in ("UPDATE", "DELETE"):
                self._db.execute(
                    f"CREATE TRIGGER IF NOT EXISTS immutable_{t}_{op.lower()} "
                    f"BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT, 'immutable record'); END"
                )
        existing = self._db.execute("SELECT v FROM meta WHERE k='collection'").fetchone()
        if existing is None:
            self._db.execute("INSERT INTO meta VALUES ('collection', ?)", (collection.value,))
        elif existing[0] != collection.value:
            self._db.close()
            raise LibraryError(f"database belongs to collection {existing[0]!r}, not {collection}")

    # ---- SegmentSource protocol ---------------------------------------------------------

    @property
    def policy(self) -> LicensePolicy:
        return self._policy

    def get(self, ref: str, version_title: str) -> SourceSegment | None:
        row = self._db.execute(
            "SELECT s.text, e.body, s.edition_id FROM segments s JOIN editions e "
            "ON e.edition_id=s.edition_id "
            "AND json_extract(e.body,'$.content_version')=s.edition_version "
            "WHERE s.ref=? AND e.version_title=? AND e.record_version=("
            " SELECT MAX(record_version) FROM editions WHERE edition_id=e.edition_id) "
            "ORDER BY e.edition_id LIMIT 2",
            (ref, version_title),
        ).fetchall()
        if len(row) != 1:  # none, or ambiguous between same-titled editions of different works
            return None
        text, body, _ = row[0]
        ed = EditionRecord.model_validate_json(body)
        held = ed.verification_status is VerificationStatus.RIGHTS_HOLD
        return SourceSegment(
            ref=ref,
            work=ed.work_id,
            text=text,
            edition=Edition(
                provider=ed.provider,
                version_title=ed.version_title,
                version_source=ed.publisher_or_source or ed.source_url,
                # a held edition presents an unrecognised licence => layer 2 refuses to quote it
                license="RIGHTS-HOLD: conflicting rights evidence" if held else ed.license_raw,
                language=ed.language,
            ),
            provenance=Provenance(
                fetched_at=ed.imported_at,
                url=ed.source_url,
                snapshot=f"{ed.upstream_object}@{ed.upstream_generation}",
                content_sha256=sha256_text(text),
            ),
        )

    # ---- writes --------------------------------------------------------------------------

    def add_work(self, work: WorkRecord) -> WorkRecord:
        cur = self._db.execute(
            "SELECT body FROM works WHERE work_id=? ORDER BY record_version DESC LIMIT 1",
            (work.work_id,),
        ).fetchone()
        if cur is not None:
            prev = WorkRecord.model_validate_json(cur[0])
            if prev.model_copy(update={"record_version": 1}) == work.model_copy(
                update={"record_version": 1}
            ):
                return prev
            work = work.model_copy(update={"record_version": prev.record_version + 1})
        self._db.execute(
            "INSERT INTO works VALUES (?,?,?)",
            (work.work_id, work.record_version, work.model_dump_json()),
        )
        return work

    def latest_edition(self, edition_id: str) -> EditionRecord | None:
        row = self._db.execute(
            "SELECT body FROM editions WHERE edition_id=? ORDER BY record_version DESC LIMIT 1",
            (edition_id,),
        ).fetchone()
        return EditionRecord.model_validate_json(row[0]) if row else None

    def add_edition(
        self, edition: EditionRecord, segments: Iterable[tuple[str, str, str]]
    ) -> tuple[EditionRecord, bool]:
        """Insert an edition with its ``(ref, section_ref, text)`` segments.

        Returns ``(record, created)``. Identical content -> existing record, ``created`` False.
        """
        license_class = classify_license(edition.license_raw)
        if license_class.value != edition.license_class:
            raise SourceRejectedError("license_class does not match license_raw")
        if not self._policy.may_store(license_class):
            raise SourceRejectedError(
                f"license {edition.license_raw!r} not storable in the {self.collection} collection"
            )
        rows = list(segments)
        if not rows:
            raise SourceRejectedError("edition has no segments")
        refs = [r[0] for r in rows]
        if len(set(refs)) != len(refs):
            raise SourceRejectedError("duplicate refs inside an edition")
        digest = content_hash([(r[0], r[2]) for r in rows])

        prev = self.latest_edition(edition.edition_id)
        if prev is not None and prev.content_sha256 == digest:
            return prev, False
        version = 1 if prev is None else prev.record_version + 1
        cversion = 1 if prev is None else prev.content_version + 1
        rec = edition.model_copy(
            update={
                "record_version": version,
                "content_version": cversion,
                "content_sha256": digest,
                "segment_count": len(rows),
                "supersedes_version": None if prev is None else prev.record_version,
                # a changed edition never inherits an earlier verification
                "verification_status": VerificationStatus.UNVERIFIED,
            }
        )
        self._db.execute("BEGIN")
        try:
            self._db.execute(
                "INSERT INTO editions VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    rec.edition_id,
                    rec.record_version,
                    rec.work_id,
                    rec.version_title,
                    rec.language,
                    rec.license_class,
                    rec.content_sha256,
                    rec.verification_status.value,
                    rec.model_dump_json(),
                ),
            )
            self._db.executemany(
                "INSERT INTO segments VALUES (?,?,?,?,?,?,?)",
                [
                    (rec.edition_id, cversion, ref, i, sec, text, sha256_text(text))
                    for i, (ref, sec, text) in enumerate(rows)
                ],
            )
            self._db.execute("COMMIT")
        except Exception:
            self._db.execute("ROLLBACK")
            raise
        return rec, True

    # ---- reads -----------------------------------------------------------------------------

    def works(self) -> list[WorkRecord]:
        rows = self._db.execute(
            "SELECT body FROM works w WHERE record_version=("
            "SELECT MAX(record_version) FROM works WHERE work_id=w.work_id)"
        ).fetchall()
        return [WorkRecord.model_validate_json(r[0]) for r in rows]

    def editions(self, *, latest_only: bool = True) -> Iterator[EditionRecord]:
        sql = "SELECT body FROM editions e"
        if latest_only:
            sql += (
                " WHERE record_version=(SELECT MAX(record_version) FROM editions "
                "WHERE edition_id=e.edition_id)"
            )
        for (body,) in self._db.execute(sql):
            yield EditionRecord.model_validate_json(body)

    def segments_of(self, edition_id: str, version: int | None = None) -> Iterator[SegmentRecord]:
        ed = self.latest_edition(edition_id)
        if ed is None:
            return
        v = ed.content_version if version is None else version
        for row in self._db.execute(
            "SELECT ref, ordinal, section_ref, text, text_sha256 FROM segments "
            "WHERE edition_id=? AND edition_version=? ORDER BY ordinal",
            (edition_id, v),
        ):
            yield SegmentRecord(
                edition_id=edition_id,
                edition_version=v,
                ref=row[0],
                ordinal=row[1],
                section_ref=row[2],
                text=row[3],
                text_sha256=row[4],
            )

    def segment_count(self) -> int:
        return int(self._db.execute("SELECT COUNT(*) FROM segments").fetchone()[0])

    def mark_status(self, edition_id: str, status: VerificationStatus) -> EditionRecord:
        """Verification status changes append a new record version (history retained)."""
        cur = self.latest_edition(edition_id)
        if cur is None:
            raise LibraryError("unknown edition")
        new = cur.model_copy(
            update={"record_version": cur.record_version + 1, "verification_status": status}
        )
        self._db.execute(
            "INSERT INTO editions VALUES (?,?,?,?,?,?,?,?,?)",
            (
                new.edition_id,
                new.record_version,
                new.work_id,
                new.version_title,
                new.language,
                new.license_class,
                new.content_sha256,
                status.value,
                new.model_dump_json(),
            ),
        )
        return new

    def raw(self) -> sqlite3.Connection:
        """For the retrieval index (same file, separate tables). Not for record writes."""
        return self._db

    def close(self) -> None:
        self._db.close()


def now_utc() -> datetime:
    return datetime.now(UTC)
