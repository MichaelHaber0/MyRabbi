"""Local source store (SQLite). Enforces the license policy at write time.

``add`` refuses anything the :class:`LicensePolicy` does not allow, so a disallowed
text can never be indexed or later quoted by accident. Reads return validated models.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from pydantic import ValidationError

from myrabbi.errors import SourceRejectedError
from myrabbi.sources.license import LicenseClass, LicensePolicy, classify_license
from myrabbi.sources.models import SourceSegment


class SourceStore:
    def __init__(self, db_path: Path | str = ":memory:", policy: LicensePolicy | None = None):
        self._policy = policy or LicensePolicy()
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS segments ("
            " ref TEXT NOT NULL, version_title TEXT NOT NULL, license_class TEXT NOT NULL,"
            " payload TEXT NOT NULL, PRIMARY KEY (ref, version_title))"
        )
        self._conn.commit()

    @property
    def policy(self) -> LicensePolicy:
        return self._policy

    def add(self, segment: SourceSegment) -> None:
        license_class = classify_license(segment.edition.license)
        if not self._policy.may_store(license_class):
            raise SourceRejectedError(
                f"license {segment.edition.license!r} ({license_class.value}) "
                f"is not storable for {segment.ref!r}"
            )
        self._conn.execute(
            "INSERT OR REPLACE INTO segments(ref, version_title, license_class, payload)"
            " VALUES (?, ?, ?, ?)",
            (
                segment.ref,
                segment.edition.version_title,
                license_class.value,
                segment.model_dump_json(),
            ),
        )
        self._conn.commit()

    def add_raw(self, payload: dict[str, object]) -> SourceSegment:
        """Validate untrusted dict data (e.g. from a JSONL file) then store it."""
        try:
            segment = SourceSegment.model_validate(payload)
        except ValidationError as exc:
            raise SourceRejectedError(
                f"source record invalid: {exc.error_count()} error(s)"
            ) from exc
        self.add(segment)
        return segment

    def get(self, ref: str, version_title: str) -> SourceSegment | None:
        row = self._conn.execute(
            "SELECT payload FROM segments WHERE ref = ? AND version_title = ?",
            (ref, version_title),
        ).fetchone()
        if row is None:
            return None
        return SourceSegment.model_validate(json.loads(row[0]))

    def versions_of(self, ref: str) -> list[SourceSegment]:
        rows = self._conn.execute(
            "SELECT payload FROM segments WHERE ref = ? ORDER BY version_title", (ref,)
        ).fetchall()
        return [SourceSegment.model_validate(json.loads(r[0])) for r in rows]

    def license_class_of(self, segment: SourceSegment) -> LicenseClass:
        return classify_license(segment.edition.license)

    def count(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM segments").fetchone()[0])

    def load_jsonl(self, path: Path) -> int:
        n = 0
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    self.add_raw(json.loads(line))
                    n += 1
        return n

    def close(self) -> None:
        self._conn.close()
