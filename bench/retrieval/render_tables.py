"""Render markdown tables from results/retrieval_bench_v1.json (no numbers typed by hand)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def f(x: Any) -> str:
    return f"{x:.3f}" if isinstance(x, float) else str(x)


def overall_table(sysd: dict[str, Any]) -> str:
    cols = [
        ("success_primary@1", "S@1"),
        ("success_primary@5", "S@5"),
        ("success_primary@10", "S@10"),
        ("success_primary@20", "S@20"),
        ("recall_primary@10", "R@10"),
        ("recall_primary@20", "R@20"),
        ("mrr_primary", "MRR"),
        ("ndcg@10", "nDCG@10"),
    ]
    lines = [
        "| system | " + " | ".join(c[1] for c in cols) + " | lat p50 ms | lat p95 ms |",
        "|---|" + "---:|" * (len(cols) + 2),
    ]
    for name, r in sysd.items():
        o = r["overall"]
        lines.append(
            f"| {name} | "
            + " | ".join(f(o[c[0]]) for c in cols)
            + f" | {r['latency_ms']['p50']} | {r['latency_ms']['p95']} |"
        )
    return "\n".join(lines)


def category_table(sysd: dict[str, Any], names: list[str], metric: str) -> str:
    cats = sorted({c for n in names for c in sysd[n]["by_category"]})
    lines = ["| category (n) | " + " | ".join(names) + " |", "|---|" + "---:|" * len(names)]
    for c in cats:
        n = next(sysd[x]["by_category"][c]["n"] for x in names if c in sysd[x]["by_category"])
        lines.append(
            f"| {c} ({n}) | "
            + " | ".join(f(sysd[x]["by_category"][c][metric]) for x in names)
            + " |"
        )
    return "\n".join(lines)


def lang_table(sysd: dict[str, Any], names: list[str], metric: str) -> str:
    langs = sorted({c for n in names for c in sysd[n]["by_query_language"]})
    lines = ["| query language (n) | " + " | ".join(names) + " |", "|---|" + "---:|" * len(names)]
    for c in langs:
        n = sysd[names[0]]["by_query_language"][c]["n"]
        lines.append(
            f"| {c} ({n}) | "
            + " | ".join(f(sysd[x]["by_query_language"][c][metric]) for x in names)
            + " |"
        )
    return "\n".join(lines)


def abst_table(sysd: dict[str, Any], names: list[str]) -> str:
    lines = [
        "| system | AUROC (answerable vs insufficient, top-1 score) | false-confident rate @ 95% answerable accepted | answerable accepted |",
        "|---|---:|---:|---:|",
    ]
    for n in names:
        a = sysd[n]["abstention"]
        lines.append(
            f"| {n} | {f(a['auroc_answerable_vs_insufficient'])} | {a['false_confident_rate_at_accept95']} | {a['answerable_accepted_at_thr']} |"
        )
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--systems", nargs="*", default=None)
    ap.add_argument("--metric", default="success_primary@10")
    a = ap.parse_args()
    res = json.loads((HERE / "results" / "retrieval_bench_v1.json").read_text(encoding="utf-8"))[
        a.tag
    ]
    sysd = res["systems"]
    names = a.systems or list(sysd)
    print(f"### Overall (corpus {a.tag}; answerable queries only)\n")
    print(overall_table({n: sysd[n] for n in sysd}))
    print(f"\n### Per category: {a.metric}\n")
    print(category_table(sysd, names, a.metric))
    print("\n### Per category: ndcg@10\n")
    print(category_table(sysd, names, "ndcg@10"))
    print(f"\n### Per query language: {a.metric}\n")
    print(lang_table(sysd, names, a.metric))
    print("\n### Abstention signal\n")
    print(abst_table(sysd, names))
    print("\n### Context ablation: success_primary@10 on the 22 context-dependent queries\n")
    print("| system | follow-up alone | with prior turn prepended |\n|---|---:|---:|")
    for n in names:
        x = res["ablation_context_standalone"][n]
        print(
            f"| {n} | {f(x['followup_alone_success_primary@10'])} | {f(x['with_context_success_primary@10'])} |"
        )


if __name__ == "__main__":
    main()
