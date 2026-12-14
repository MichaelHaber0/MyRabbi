"""Stage 2b (isolated venv): cross-encoder re-ranking of the top-N candidates of a base system.

    <venv>/bin/python bench/retrieval/run_rerank.py --model cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 --tag F

Reads runs/<tag>/candidates.json (written by fuse_eval.py candidates). Local CPU, <=2 threads.
A reranker score is a relevance score only; it is not authority and is not calibrated.
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import torch
from retrieval_lib import RANK_DEPTH, load_queries, query_text
from sentence_transformers import CrossEncoder

torch.set_num_threads(2)
ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--tag", default="F")
    ap.add_argument("--max-len", type=int, default=256)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--limit-queries", type=int, default=0)
    a = ap.parse_args()
    runs_dir = ROOT / "bench" / "retrieval" / "runs" / a.tag
    cand = json.loads((runs_dir / "candidates.json").read_text())
    depth = int(cand["depth"])
    need: set[int] = set()
    for modes in cand["cands"].values():
        for rec in modes.values():
            need.update(s for s in rec["sids"][:depth] if s >= 0)
    texts: dict[int, str] = {}
    with (ROOT / "var" / "bench_retrieval" / "subset.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r["sid"] in need:
                texts[r["sid"]] = r["embed_text"]
    queries = load_queries(ROOT / "bench" / "retrieval" / "queries.jsonl")
    if a.limit_queries:
        queries = queries[: a.limit_queries]
    model = CrossEncoder(a.model, device="cpu", max_length=a.max_len)
    model.predict([("warm up", "warm up passage")], show_progress_bar=False)
    out: dict[str, dict[str, dict[str, object]]] = {}
    t_all = time.time()
    n_pairs = 0
    for qi, q in enumerate(queries):
        out[q["id"]] = {}
        for mode, rec in cand["cands"][q["id"]].items():
            qt = query_text(q, mode)
            refs, sids = rec["refs"], rec["sids"]
            idx = [i for i in range(min(depth, len(refs))) if sids[i] >= 0 and sids[i] in texts]
            t0 = time.perf_counter()
            scores = (
                model.predict(
                    [(qt, texts[sids[i]]) for i in idx], batch_size=a.batch, show_progress_bar=False
                )
                if idx
                else []
            )
            lat = (time.perf_counter() - t0) * 1000
            n_pairs += len(idx)
            order = sorted(range(len(idx)), key=lambda j: -float(scores[j]))
            new_refs = [refs[idx[j]] for j in order]
            new_sc = [float(scores[j]) for j in order]
            new_sids = [sids[idx[j]] for j in order]
            rest = [(refs[i], sids[i]) for i in range(len(refs)) if i not in set(idx)]
            out[q["id"]][mode] = {
                "refs": (new_refs + [r for r, _ in rest])[:RANK_DEPTH],
                "scores": new_sc,
                "sids": (new_sids + [s for _, s in rest])[:RANK_DEPTH],
                "latency_ms": lat + 0.0,
                "rerank_pairs": len(idx),
            }
        if qi % 25 == 0:
            print(f"{qi}/{len(queries)} {time.time() - t_all:.0f}s pairs={n_pairs}", flush=True)
    wall = time.time() - t_all
    slug = (
        f"{a.model.replace('/', '__')}__{cand['base_system'].replace(':', '-').replace('+', '_')}"
    )
    meta = {
        "model": a.model,
        "base_system": cand["base_system"],
        "depth": depth,
        "max_len": a.max_len,
        "pairs_scored": n_pairs,
        "wall_s": round(wall, 1),
        "pairs_per_s": round(n_pairs / wall, 2),
        "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
        "note": "latency_ms = rerank time only; add base-system latency for end-to-end",
    }
    (runs_dir / f"rerank__{slug}.json").write_text(
        json.dumps({"meta": meta, "runs": out}, ensure_ascii=False) + "\n"
    )
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
