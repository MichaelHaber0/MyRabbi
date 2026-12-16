"""Shared helpers for the retrieval benchmark (read-only access to the local library DB).

SAFETY: the library DB is opened with ``mode=ro&immutable=1``; nothing here can write to it.
Corpus text is never sent to any external service; it is only read locally.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from myrabbi.hebrew.normalize import search_form, strip_marks
from myrabbi.retrieval.engine import Retriever

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "var" / "corpus" / "library.db"
WORK_DIR = ROOT / "var" / "bench_retrieval"  # git-ignored: holds corpus text + embeddings
OUT_DIR = ROOT / "bench" / "retrieval"

# Same visibility rule as myrabbi.retrieval.engine.Retriever: newest edition record, not RIGHTS_HOLD.
LATEST_VISIBLE = (
    "e.record_version=(SELECT MAX(record_version) FROM editions WHERE edition_id=e.edition_id) "
    "AND json_extract(e.body,'$.verification_status')<>'RIGHTS_HOLD'"
)
JOIN_CURRENT = (
    "segments s JOIN editions e ON e.edition_id=s.edition_id AND "
    "json_extract(e.body,'$.content_version')=s.edition_version"
)

_HTML = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def open_ro(path: Path = DB_PATH) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)


def make_retriever(conn: sqlite3.Connection) -> Retriever:
    """The production ``Retriever`` (its real ``search`` method) bound to a read-only connection.

    ``Retriever.__init__`` would call ``ensure_schema`` (DDL on the library DB); we deliberately
    skip it so that the benchmark cannot touch the database file.
    """
    r = Retriever.__new__(Retriever)
    r._store = None  # type: ignore[assignment]
    r._db = conn
    r._work_ids = None
    return r


def embed_text(text: str) -> str:
    """Text actually fed to embedding models: HTML removed, niqqud/cantillation stripped."""
    return _WS.sub(" ", strip_marks(_HTML.sub(" ", text))).strip()


def norm_for_fts(text: str) -> str:
    return search_form(text)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
