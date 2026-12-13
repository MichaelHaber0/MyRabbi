"""Put editions matching ``data/library/rights_holds.json`` on RIGHTS_HOLD (append-only).

Writes the audit list to ``data/library/rights_holds.lock.jsonl``. Holds are precautionary: they
remove an edition from quoting and retrieval until a lawyer records LICENSE_REVIEWED.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from myrabbi.library.models import Collection, VerificationStatus
from myrabbi.library.store import LibraryStore


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="var/corpus/library.db")
    ap.add_argument("--rules", default="data/library/rights_holds.json")
    ap.add_argument("--lock", default="data/library/rights_holds.lock.jsonl")
    a = ap.parse_args()
    rules = json.loads(Path(a.rules).read_text(encoding="utf-8"))["rules"]
    compiled = [(r["id"], re.compile(r["match"], re.I), r["fields"]) for r in rules]
    store = LibraryStore(Path(a.db), collection=Collection.CORE)
    held: list[dict[str, str]] = []
    try:
        for ed in list(store.editions()):
            for rid, rx, fields in compiled:
                if any(rx.search(str(getattr(ed, f, "") or "")) for f in fields):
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
                    break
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
