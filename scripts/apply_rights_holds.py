"""Put editions matching ``data/library/rights_holds.json`` on RIGHTS_HOLD (append-only).

Writes the audit list to ``data/library/rights_holds.lock.jsonl``. Holds are precautionary: they
remove an edition from quoting and retrieval until a lawyer records LICENSE_REVIEWED.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from myrabbi.library.models import Collection, VerificationStatus
from myrabbi.library.store import LibraryStore


def load_rules(path: Path) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))["rules"]
    return rules


def compile_rules(rules: list[dict[str, Any]]) -> list[tuple[str, re.Pattern[str], list[str]]]:
    return [(r["id"], re.compile(r["match"], re.I), r["fields"]) for r in rules]


def first_match(ed: Any, compiled: list[tuple[str, re.Pattern[str], list[str]]]) -> str | None:
    """Id of the first rule whose pattern matches one of its fields on this edition."""
    for rid, rx, fields in compiled:
        if any(rx.search(str(getattr(ed, f, "") or "")) for f in fields):
            return rid
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="var/corpus/library.db")
    ap.add_argument("--rules", default="data/library/rights_holds.json")
    ap.add_argument("--lock", default="data/library/rights_holds.lock.jsonl")
    a = ap.parse_args()
    compiled = compile_rules(load_rules(Path(a.rules)))
    store = LibraryStore(Path(a.db), collection=Collection.CORE)
    held: list[dict[str, str]] = []
    try:
        for ed in list(store.editions()):
            rid = first_match(ed, compiled)
            if rid is None:
                continue
            if ed.verification_status is VerificationStatus.UNVERIFIED:
                store.mark_status(ed.edition_id, VerificationStatus.RIGHTS_HOLD)
            if ed.verification_status in (
                VerificationStatus.UNVERIFIED,
                VerificationStatus.RIGHTS_HOLD,
            ):
                held.append(
                    {
                        "edition_id": ed.edition_id,
                        "work": ed.work_id,
                        "version_title": ed.version_title,
                        "language": ed.language,
                        "rule": rid,
                        "segments": str(ed.segment_count),
                    }
                )
        store.raw().commit()
    finally:
        store.close()
    held.sort(key=lambda r: (r["work"], r["language"], r["version_title"]))
    Path(a.lock).write_text(
        "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in held),
        encoding="utf-8",
    )
    print(f"rights holds: {len(held)} editions")


if __name__ == "__main__":
    main()
