"""Build a standalone FTS5 (BM25) index over the benchmark subset, using the SAME normalisation as
the production index (myrabbi.hebrew.normalize.search_form). Never touches the library DB."""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

from common import WORK_DIR, norm_for_fts, read_jsonl
from lexical_utils import expand_plus


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="F")
    ap.add_argument("--sids", default=None, help="json list of sids (mini subset)")
    a = ap.parse_args()
    rows = read_jsonl(WORK_DIR / "subset.jsonl")
    if a.sids:
        keep = set(json.loads(Path(a.sids).read_text(encoding="utf-8")))
        rows = [r for r in rows if r["sid"] in keep]
    suffix = "" if a.tag == "F" else f"_{a.tag}"
    path = WORK_DIR / f"subset_fts{suffix}.db"
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.execute(
        "CREATE VIRTUAL TABLE fts USING fts5(norm, tokenize='unicode61 remove_diacritics 0')"
    )
    t0 = time.time()
    db.execute("BEGIN")
    db.executemany(
        "INSERT INTO fts(rowid, norm) VALUES (?,?)",
        ((r["sid"], norm_for_fts(r["text"])) for r in rows),
    )
    db.execute("COMMIT")
    print(
        f"indexed {len(rows)} segments in {time.time() - t0:.1f}s -> {path} ({path.stat().st_size} bytes)"
    )
    db.close()
    # variant 2: porter stemming for English + crude Hebrew clitic stripping (bench-only heuristic)
    path2 = WORK_DIR / f"subset_fts_plus{suffix}.db"
    path2.unlink(missing_ok=True)
    db2 = sqlite3.connect(path2)
    db2.execute(
        "CREATE VIRTUAL TABLE fts USING fts5(norm, tokenize='porter unicode61 remove_diacritics 0')"
    )
    t0 = time.time()
    db2.execute("BEGIN")
    db2.executemany(
        "INSERT INTO fts(rowid, norm) VALUES (?,?)",
        ((r["sid"], " ".join(expand_plus(norm_for_fts(r["text"]).split()))) for r in rows),
    )
    db2.execute("COMMIT")
    print(f"indexed (plus) in {time.time() - t0:.1f}s -> {path2} ({path2.stat().st_size} bytes)")
    db2.close()


if __name__ == "__main__":
    main()
