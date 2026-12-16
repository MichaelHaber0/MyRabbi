"""Evaluate retrieval configurations on a query set (full 3.0M-segment index, read-only).

Usage: uv run python bench/retrieval_v2/run_eval.py --queries FILE [FILE...] --configs NAME[,NAME] \
         [--split dev|heldout|all] [--out results.json]
Gold labels are engineering-authored (NOT rabbinically reviewed). Relevance is not authority.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import resource
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench" / "retrieval"))

from retrieval_lib import auroc, mean_metrics, pctl, query_metrics  # noqa: E402

from myrabbi.retrieval.nl import NLConfig, NLRetriever, open_nl_retriever  # noqa: E402

DB = ROOT / "var" / "corpus" / "library.db"
LEX = ROOT / "var" / "lex" / "lex.db"

OFF = dict(
    stopwords=False,
    lexicon=False,
    morphology=False,
    translit=False,
    routing=False,
    coverage=False,
    phrase_bonus=False,
    commentary_base=False,
    followup=False,
    authority=False,
    quote_pin=False,
)
CONFIGS: dict[str, NLConfig] = {
    "or_raw": NLConfig(**OFF),  # plain OR of all tokens, bm25 order (the V1 'any_term' baseline)
    "or_stop": NLConfig(**{**OFF, "stopwords": True}),
    "+lexicon": NLConfig(**{**OFF, "stopwords": True, "lexicon": True}),
    "+morph": NLConfig(**{**OFF, "stopwords": True, "lexicon": True, "morphology": True}),
    "+translit": NLConfig(
        **{**OFF, "stopwords": True, "lexicon": True, "morphology": True, "translit": True}
    ),
    "+routing": NLConfig(
        **{
            **OFF,
            "stopwords": True,
            "lexicon": True,
            "morphology": True,
            "translit": True,
            "routing": True,
        }
    ),
    "+coverage": NLConfig(
        **{
            **OFF,
            "stopwords": True,
            "lexicon": True,
            "morphology": True,
            "translit": True,
            "routing": True,
            "coverage": True,
            "phrase_bonus": True,
        }
    ),
    "+comm_base": NLConfig(
        **{
            **OFF,
            "stopwords": True,
            "lexicon": True,
            "morphology": True,
            "translit": True,
            "routing": True,
            "coverage": True,
            "phrase_bonus": True,
            "commentary_base": True,
        }
    ),
    "full": NLConfig(),
}


def split_of(qid: str) -> str:
    return "heldout" if int(hashlib.sha256(qid.encode()).hexdigest(), 16) % 5 == 0 else "dev"


def load(paths: list[Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in paths:
        rows += [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    return rows


def run(r: NLRetriever, queries: list[dict[str, Any]]) -> dict[str, Any]:
    per: list[dict[str, float]] = []
    lat: list[float] = []
    by_cat: dict[str, list[dict[str, float]]] = {}
    fails: list[dict[str, Any]] = []
    pos: list[float] = []
    neg: list[float] = []
    for q in queries:
        t = time.perf_counter()
        res = r.search(q["query"], tuple(q.get("context") or ()))
        lat.append((time.perf_counter() - t) * 1e3)
        if q["expect"] == "abstain":
            neg.append(res.evidence.top_coverage)
            continue
        m = query_metrics(res.refs(), q["gold"])
        per.append(m)
        by_cat.setdefault(q["category"], []).append(m)
        pos.append(res.evidence.top_coverage)
        if m["success_any@10"] == 0 and len(fails) < 400:
            fails.append(
                {
                    "id": q["id"],
                    "category": q["category"],
                    "query": q["query"],
                    "top5": res.refs()[:5],
                    "gold": q["gold"][:3],
                }
            )
    return {
        "n_answerable": len(per),
        "n_abstain": len(neg),
        "overall": mean_metrics(per),
        "by_category": {c: {"n": len(v), **mean_metrics(v)} for c, v in sorted(by_cat.items())},
        "latency_ms": {
            "p50": round(pctl(lat, 0.5), 1),
            "p95": round(pctl(lat, 0.95), 1),
            "mean": round(sum(lat) / max(1, len(lat)), 1),
        },
        "abstention_auroc_top_coverage": round(auroc(pos, neg), 3) if neg else None,
        "rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
        "failures": fails,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", nargs="+", type=Path, required=True)
    ap.add_argument("--configs", default="full")
    ap.add_argument("--split", default="all", choices=["dev", "heldout", "all"])
    ap.add_argument("--category", default=None)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    qs = load(a.queries)
    if a.split != "all":
        qs = [q for q in qs if split_of(q["id"]) == a.split]
    if a.category:
        qs = [q for q in qs if q["category"] == a.category]
    results: dict[str, Any] = {"n_queries": len(qs), "split": a.split, "configs": {}}
    base = open_nl_retriever(DB, LEX)
    for name in a.configs.split(","):
        r = replace(base) if False else base
        r.config = CONFIGS[name]
        out = run(r, qs)
        results["configs"][name] = out
        o = out["overall"]
        print(
            f"{name:12s} n={out['n_answerable']:4d} S@1={o['success_primary@1']:.3f} S@5={o['success_primary@5']:.3f} S@10={o['success_primary@10']:.3f} "
            f"anyS@10={o['success_any@10']:.3f} MRR={o['mrr_primary']:.3f} nDCG={o['ndcg@10']:.3f} p50={out['latency_ms']['p50']}ms p95={out['latency_ms']['p95']}ms auroc={out['abstention_auroc_top_coverage']}"
        )
    if a.out:
        a.out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
