"""Render verbatim failure lists (success_primary@10 == 0) from results/failures_v1.json."""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> None:
    fails = json.loads((HERE / "results" / "failures_v1.json").read_text(encoding="utf-8"))
    out: list[str] = ["# Failure cases (generated; no primary gold ref in top 10)\n"]
    for tag, systems in sorted(fails.items()):
        ids_by_sys = {n: {f["id"] for f in fl} for n, fl in systems.items()}
        common = set.intersection(*ids_by_sys.values()) if ids_by_sys else set()
        first = next(iter(systems.values()))
        out.append(f"\n## Corpus {tag}: failed by EVERY system ({len(common)} queries)\n")
        out.append("| id | query | primary gold | \n|---|---|---|")
        for f in first:
            if f["id"] in common:
                out.append(f"| {f['id']} | {f['query']} | {'; '.join(f['gold'])} |")
        for name, fl in systems.items():
            if name.startswith(("lex_prod", "dense:", "hybrid_rrf:bm25_or_plus")):
                continue
            out.append(f"\n### {tag} / {name}: {len(fl)} failures\n")
            out.append(
                "| id | query | primary gold | top-3 returned | first primary rank |\n|---|---|---|---|---|"
            )
            for f in fl:
                out.append(
                    f"| {f['id']} | {f['query']} | {'; '.join(f['gold'])} | {'; '.join(f['top3_returned'])} | {f['first_primary_rank']} |"
                )
    (HERE / "results" / "failures_v1.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("wrote failures_v1.md")


if __name__ == "__main__":
    main()
