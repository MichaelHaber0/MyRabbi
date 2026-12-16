"""Ingest every CORE-licensable Sefaria-Export edition listed in the license inventory.

  uv run python scripts/inventory_sefaria_export.py          # 1. inventory (metadata only)
  uv run python scripts/ingest_library.py                    # 2. ingest PD/CC0/CC-BY editions

Outputs (db is git-ignored; the lock file is the committed, reproducible pin):
  var/corpus/library.db                 the CORE library
  data/library/corpus.lock.jsonl        one line per attempted object with generation/md5/outcome

Nothing here sends text anywhere. Network access is read-only GETs from the public bucket.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from myrabbi.errors import FailClosedError
from myrabbi.library.collections import CORE_POLICY
from myrabbi.library.ingest import IngestReport, fetch_json, ingest_object
from myrabbi.library.store import LibraryStore
from myrabbi.sources.license import classify_license

ROOT = Path(__file__).resolve().parent.parent
INV = ROOT / "var" / "corpus" / "inventory.db"
LIB = ROOT / "var" / "corpus" / "library.db"
LOCK = ROOT / "data" / "library" / "corpus.lock.jsonl"

_schema_cache: dict[str, Any] = {}


def get_schema(title: str) -> Any:
    if title not in _schema_cache:
        _schema_cache[title] = fetch_json(f"schemas/{title.replace(' ', '_')}.json")[0]
    return _schema_cache[title]


def fetch(row: sqlite3.Row) -> tuple[sqlite3.Row, Any, Any, str | None]:
    try:
        version, raw = fetch_json(row["name"])
        md5 = base64.b64encode(hashlib.md5(raw, usedforsecurity=False).digest()).decode()
        if row["md5"] and md5 != row["md5"]:
            return row, None, None, "md5-changed-since-inventory"
        return row, version, get_schema(str(version["title"])), None
    except Exception as exc:
        return row, None, None, f"fetch:{type(exc).__name__}"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(LIB))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--prefix", default="")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args(argv)

    inv = sqlite3.connect(str(INV))
    inv.row_factory = sqlite3.Row
    where = "license_class IN ('public-domain','cc0','cc-by')"
    if args.prefix:
        where += f" AND name LIKE '{args.prefix.replace(chr(39), '')}%'"
    rows = inv.execute(
        f"SELECT * FROM editions WHERE {where} ORDER BY size ASC"  # noqa: S608 - trusted local db
    ).fetchall()
    if args.limit:
        rows = rows[: args.limit]
    print(f"{len(rows)} candidate editions", flush=True)

    store = LibraryStore(args.db, policy=CORE_POLICY)
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    report = IngestReport()
    t0 = time.time()
    with LOCK.open("w", encoding="utf-8") as lock, ThreadPoolExecutor(args.workers) as pool:
        for i, (row, version, schema, err) in enumerate(pool.map(fetch, rows), 1):
            rec: dict[str, Any] = {
                "object": row["name"],
                "generation": row["generation"],
                "md5": row["md5"],
                "license": row["license_raw"],
                "size": row["size"],
            }
            try:
                if err:
                    raise FailClosedError(err)
                if classify_license(str(version.get("license", ""))).value != row["license_class"]:
                    raise FailClosedError("license-changed-since-inventory")
                cats = tuple(c for c in row["categories"].split("/") if c)
                ed, created = ingest_object(
                    store,
                    object_name=row["name"],
                    generation=row["generation"],
                    md5=row["md5"],
                    version=version,
                    schema=schema,
                    categories=cats,
                )
                rec.update(
                    outcome="ingested" if created else "unchanged",
                    edition_id=ed.edition_id,
                    segments=ed.segment_count,
                    content_sha256=ed.content_sha256,
                )
                report.ingested += created
                report.unchanged += not created
                report.segments += ed.segment_count if created else 0
            except Exception as exc:
                kind = type(exc).__name__
                rec.update(
                    outcome="skipped" if kind in {"UnsupportedShape"} else "failed",
                    reason=f"{kind}: {str(exc)[:160]}",
                )
                if kind == "UnsupportedShape":
                    report.skipped_shape += 1
                else:
                    report.failed += 1
            lock.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
            if i % 250 == 0:
                print(
                    f"  {i}/{len(rows)} ingested={report.ingested} "
                    f"shape-skips={report.skipped_shape} failed={report.failed} "
                    f"segments={report.segments} "
                    f"({time.time() - t0:.0f}s)",
                    flush=True,
                )
    store.close()
    print(report, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
