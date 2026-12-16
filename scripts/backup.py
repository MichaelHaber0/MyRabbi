"""Back up or restore the runtime data directory.

    uv run python scripts/backup.py create var/data backups/myrabbi-$(date +%F).tar.gz
    uv run python scripts/backup.py restore backups/myrabbi-2026-12-14.tar.gz var/restored

Secrets (keys, .env) are NOT included; see docs/SECURITY_OPERATIONS.md.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from myrabbi.errors import FailClosedError
from myrabbi.ops import create_backup, restore_backup


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("src", type=Path)
    c.add_argument("dest", type=Path)
    r = sub.add_parser("restore")
    r.add_argument("archive", type=Path)
    r.add_argument("target", type=Path)
    r.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "create":
            m = create_backup(a.src, a.dest)
            print(f"backed up {len(m['files'])} files -> {a.dest}")
            for s in m["skipped_secret_like_files"]:
                print(f"NOT included (looks like a secret): {s}")
        else:
            m = restore_backup(a.archive, a.target, force=a.force)
            print(f"restored {len(m['files'])} verified files -> {a.target}")
    except FailClosedError as exc:
        print(f"REFUSED: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
