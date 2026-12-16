"""Build ``var/lex/lex.db`` (vocabulary, transliteration keys, edition scopes) from the library DB.

Read-only on the library DB; regenerable; about a minute. Usage:
    uv run python scripts/build_retrieval_lexicon.py [--library var/corpus/library.db]
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from myrabbi.retrieval.lexdb import build_lexdb

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--library", type=Path, default=ROOT / "var" / "corpus" / "library.db")
    ap.add_argument("--out", type=Path, default=ROOT / "var" / "lex" / "lex.db")
    args = ap.parse_args()
    t = time.time()
    stats = build_lexdb(args.library, args.out)
    print(f"built {args.out} in {time.time() - t:.0f}s: {stats}")


if __name__ == "__main__":
    main()
