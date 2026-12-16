"""Independent evaluation of reciprocal-rank fusion (RRF) of the plain OR baseline and the full ranker.

Usage: uv run python bench/retrieval_v2/fusion.py --split dev|heldout --out results/fusion_<split>.json
Both inputs are lexical over the same index; this tests whether fusion recovers the verbatim-quote
queries that the full ranker loses, without hurting natural-language categories.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_eval import CONFIGS, DB, LEX, load, run, split_of

from myrabbi.retrieval.nl import open_nl_retriever

ROOT = Path(__file__).resolve().parents[2]


class _Ev:
    def __init__(self, top_coverage: float) -> None:
        self.top_coverage = top_coverage


class _Fused:
    def __init__(self, refs: list[str], top_coverage: float) -> None:
        self._refs = refs
        self.evidence = _Ev(top_coverage)

    def refs(self) -> list[str]:
        return self._refs


class Fusion:
    def __init__(self, k: int, w_raw: float) -> None:
        self.base = open_nl_retriever(DB, LEX)
        self.k = k
        self.w_raw = w_raw

    def search(self, query: str, context: tuple[str, ...]) -> _Fused:
        self.base.config = CONFIGS["or_raw"]
        raw = self.base.search(query, context).refs()
        self.base.config = CONFIGS["full"]
        full = self.base.search(query, context)
        score: dict[str, float] = {}
        for w, lst in ((self.w_raw, raw), (1.0, full.refs())):
            for i, ref in enumerate(lst[:100]):
                score[ref] = score.get(ref, 0.0) + w / (self.k + i + 1)
        order = sorted(score, key=lambda r: -score[r])
        return _Fused(order, full.evidence.top_coverage)

    def close(self) -> None:
        self.base.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "heldout"])
    ap.add_argument("--k", type=int, default=60)
    ap.add_argument("--w-raw", type=float, default=1.0)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    qs = [
        q
        for q in load([ROOT / "bench/retrieval_v2/queries_v2.jsonl"])
        if split_of(q["id"]) == a.split
    ]
    f = Fusion(a.k, a.w_raw)
    out: dict[str, Any] = run(f, qs)  # type: ignore[arg-type]
    f.close()
    o = out["overall"]
    print(
        f"rrf k={a.k} w_raw={a.w_raw} n={out['n_answerable']} S@1={o['success_primary@1']:.3f} "
        f"S@5={o['success_primary@5']:.3f} S@10={o['success_primary@10']:.3f} anyS@10={o['success_any@10']:.3f} "
        f"MRR={o['mrr_primary']:.3f} p50={out['latency_ms']['p50']}ms p95={out['latency_ms']['p95']}ms"
    )
    if a.out:
        a.out.write_text(
            json.dumps(
                {"split": a.split, "k": a.k, "w_raw": a.w_raw, "rrf": out},
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
