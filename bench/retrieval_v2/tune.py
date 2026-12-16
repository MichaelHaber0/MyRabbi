"""Tune RankParams on the DEV split only (held-out is never read here).

Gathers pooled candidates once per dev query (slow, cached to a pickle), then grid-searches the
scoring weights offline. Objective: mean of primary Success@10 and MRR over answerable dev queries,
reported per category so that gains are not bought by sacrificing a category.
"""

from __future__ import annotations

import itertools
import pickle
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench" / "retrieval"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from retrieval_lib import mean_metrics, query_metrics  # noqa: E402
from run_eval import DB, LEX, load, open_nl_retriever, split_of  # noqa: E402

from myrabbi.retrieval.nl import NLConfig, RankParams  # noqa: E402

CACHE = Path(sys.argv[1])
qs = [
    q
    for q in load([ROOT / "bench/retrieval_v2/queries_v2.jsonl"])
    if split_of(q["id"]) == "dev" and q["expect"] == "answer"
]
r = open_nl_retriever(DB, LEX, NLConfig())
if CACHE.exists():
    gathered = pickle.loads(CACHE.read_bytes())  # noqa: S301 - own cache file
else:
    gathered = [r.gather(q["query"], tuple(q.get("context") or ())) for q in qs]
    CACHE.write_bytes(pickle.dumps(gathered))


def score(p: RankParams) -> tuple[float, float, dict[str, float]]:
    per: list[dict[str, float]] = []
    cats: dict[str, list[float]] = {}
    for q, g in zip(qs, gathered, strict=True):
        m = query_metrics(r.rank(g, p).refs(), q["gold"])
        per.append(m)
        cats.setdefault(q["category"], []).append(m["success_primary@10"])
    mm = mean_metrics(per)
    return (
        mm["success_primary@10"],
        mm["mrr_primary"],
        {k: sum(v) / len(v) for k, v in cats.items()},
    )


base = RankParams()
b10, bmrr, bcat = score(base)
print(f"base S@10={b10:.4f} MRR={bmrr:.4f}")
grid = itertools.product(
    (0.5, 0.75, 1.0),
    (0.1, 0.25, 0.5),
    (0.0, 0.1, 0.3),
    (15.0, 30.0, 60.0),
    (0.5, 0.7, 0.85, 1.0),
    (0.8, 0.9, 1.0),
    (0.0, 0.08, 0.15),
)
best = (b10 + bmrr, base)
n = 0
for wc, wp, wb, ps, rf, bf, bs in grid:
    p = replace(
        base,
        w_cov=wc,
        w_prior=wp,
        w_bonus=wb,
        prior_scale=ps,
        route_floor=rf,
        base_factor=bf,
        base_support=bs,
    )
    s10, mrr, _ = score(p)
    n += 1  # noqa: SIM113
    if s10 + mrr > best[0]:
        best = (s10 + mrr, p)
        print(f"{n}: S@10={s10:.4f} MRR={mrr:.4f} {p}", flush=True)
print("BEST", best[1])
s10, mrr, cats = score(best[1])
print(f"final dev S@10={s10:.4f} MRR={mrr:.4f}")
for k in sorted(cats):
    print(f"  {k:22s} base={bcat[k]:.2f} tuned={cats[k]:.2f}")
