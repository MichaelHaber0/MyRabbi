"""Assemble Retrieval Bench V2 from its parts and write the manifest.

Parts: Phase 2 queries (V1, reused unchanged), hand-authored sets A/B (verified against the
corpus), structure-derived set. ALL gold labels are engineering-authored, none rabbinically reviewed.
Split: dev / heldout by hash of the query id (20 percent held out); tune on dev only.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARTS = {
    "v1_phase2": HERE.parents[0] / "retrieval" / "queries.jsonl",
    "authored_a": HERE / "authored_a.jsonl",
    "authored_b": HERE / "authored_b.jsonl",
    "structured": HERE / "structured.jsonl",
}


def split_of(qid: str) -> str:
    return "heldout" if int(hashlib.sha256(qid.encode()).hexdigest(), 16) % 5 == 0 else "dev"


def main() -> None:
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for src, path in PARTS.items():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            qid = r["id"]
            if qid in seen:
                raise SystemExit(f"duplicate id {qid}")
            seen.add(qid)
            r["source"] = src
            r["split"] = split_of(qid)
            r["gold_provenance"] = "engineering-authored, NOT rabbinically reviewed"
            rows.append(r)
    (HERE / "queries_v2.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows) + "\n",
        encoding="utf-8",
    )
    man = {
        "n_queries": len(rows),
        "by_source": Counter(r["source"] for r in rows),
        "by_category": Counter(r["category"] for r in rows),
        "by_split": Counter(r["split"] for r in rows),
        "by_lang": Counter(r["lang"] for r in rows),
        "n_abstain": sum(1 for r in rows if r["expect"] == "abstain"),
        "gold_provenance": "engineering-authored, NOT rabbinically reviewed",
    }
    (HERE / "manifest.json").write_text(
        json.dumps(man, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(man, ensure_ascii=False))


if __name__ == "__main__":
    main()
