"""Build/refresh the FTS5 index for the local library DB (idempotent, resumable per edition)."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from myrabbi.library.models import Collection
from myrabbi.library.store import LibraryStore
from myrabbi.retrieval.index import build_index


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="var/corpus/library.db")
    a = ap.parse_args()
    t0 = time.monotonic()
    store = LibraryStore(Path(a.db), collection=Collection.CORE)
    try:
        n = build_index(store)
    finally:
        store.close()
    print(f"indexed {n} segments in {time.monotonic() - t0:.0f}s")


if __name__ == "__main__":
    main()
