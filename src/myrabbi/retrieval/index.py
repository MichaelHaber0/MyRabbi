"""SQLite FTS5 lexical index over normalised search forms (lexical first, no embeddings).

The index stores only the *search representation* (see ``hebrew.normalize``) in a
contentless FTS5 table keyed by ``segments.rowid``; originals stay in ``segments`` and are
what gets returned. Scores (bm25) rank candidates for *recall*; they never imply
authority, correctness or applicability.
"""

from __future__ import annotations

import sqlite3

from myrabbi.hebrew.normalize import search_form
from myrabbi.library.store import LibraryStore

_DDL = """
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(norm, content='', contentless_delete=1,
  tokenize='unicode61 remove_diacritics 0');
CREATE TABLE IF NOT EXISTS indexed (edition_id TEXT NOT NULL, content_version INTEGER NOT NULL,
  PRIMARY KEY (edition_id, content_version));
CREATE TABLE IF NOT EXISTS relationships (
  ref_a TEXT NOT NULL, ref_b TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL,
  PRIMARY KEY (ref_a, ref_b, kind));
CREATE INDEX IF NOT EXISTS ix_rel_b ON relationships(ref_b);
"""


def ensure_schema(db: sqlite3.Connection) -> None:
    db.executescript(_DDL)


def build_index(store: LibraryStore, *, batch: int = 20000) -> int:
    """Index every edition/content version not yet indexed. Returns segments added."""
    db = store.raw()
    ensure_schema(db)
    added = 0
    for ed in store.editions():
        done = db.execute(
            "SELECT 1 FROM indexed WHERE edition_id=? AND content_version=?",
            (ed.edition_id, ed.content_version),
        ).fetchone()
        if done:
            continue
        rows = db.execute(
            "SELECT rowid, text FROM segments WHERE edition_id=? AND edition_version=?",
            (ed.edition_id, ed.content_version),
        ).fetchall()
        db.execute("BEGIN")
        try:
            for i in range(0, len(rows), batch):
                db.executemany(
                    "INSERT INTO fts(rowid, norm) VALUES (?, ?)",
                    [(rid, search_form(t)) for rid, t in rows[i : i + batch]],
                )
            db.execute("INSERT INTO indexed VALUES (?,?)", (ed.edition_id, ed.content_version))
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise
        added += len(rows)
    return added
