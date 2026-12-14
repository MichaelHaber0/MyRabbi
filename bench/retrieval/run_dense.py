"""Stage 2 (isolated venv): dense retrieval runs from precomputed local embeddings.

    <venv>/bin/python bench/retrieval/run_dense.py --model intfloat/multilingual-e5-small --tag F

Queries are embedded locally (one at a time, so latency = query encode + 114k-way dot product).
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

import numpy as np
import torch
from retrieval_lib import RANK_DEPTH, dedupe_with_sids, load_queries, query_text
from sentence_transformers import SentenceTransformer

torch.set_num_threads(2)
ROOT = Path(__file__).resolve().parents[2]
QUERY_PREFIX = {
    "intfloat/multilingual-e5-small": "query: ",
    "intfloat/multilingual-e5-base": "query: ",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--max-len", type=int, default=128)
    a = ap.parse_args()
    slug = f"{a.model.replace('/', '__')}__{a.tag}"
    emb_dir = ROOT / "var" / "bench_retrieval" / "emb" / slug
    emb = np.load(emb_dir / "emb.npy")
    sids = np.load(emb_dir / "sids.npy")
    meta_emb = json.loads((emb_dir / "meta.json").read_text())
    ref_by_sid: dict[int, str] = {}
    with (ROOT / "var" / "bench_retrieval" / "subset.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            ref_by_sid[r["sid"]] = r["ref"]
    queries = load_queries(ROOT / "bench" / "retrieval" / "queries.jsonl")
    model = SentenceTransformer(a.model, device="cpu")
    model.max_seq_length = a.max_len
    pre = QUERY_PREFIX.get(a.model, "")
    model.encode([pre + "warm up"], normalize_embeddings=True)
    runs: dict[str, dict[str, dict[str, object]]] = {}
    for q in queries:
        runs[q["id"]] = {}
        for mode in ("ctx", "solo"):
            if mode == "solo" and not q["context"]:
                continue
            text = pre + query_text(q, mode)
            t0 = time.perf_counter()
            qv = model.encode([text], normalize_embeddings=True, show_progress_bar=False)[0]
            sims = emb @ qv
            top = np.argpartition(-sims, RANK_DEPTH * 3)[: RANK_DEPTH * 3]
            top = top[np.argsort(-sims[top])]
            lat = (time.perf_counter() - t0) * 1000
            top_sids = [int(sids[i]) for i in top]
            refs, sc, sd = dedupe_with_sids(
                [ref_by_sid[s] for s in top_sids], [float(sims[i]) for i in top], top_sids
            )
            runs[q["id"]][mode] = {
                "refs": refs[:RANK_DEPTH],
                "scores": sc[:RANK_DEPTH],
                "sids": sd[:RANK_DEPTH],
                "latency_ms": lat,
            }
    meta = {
        "model": a.model,
        "tag": a.tag,
        "query_prefix": pre,
        "emb_meta": meta_emb,
        "peak_rss_mb_query_stage": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
        "index_bytes": int(emb.nbytes),
    }
    out = ROOT / "bench" / "retrieval" / "runs" / a.tag
    out.mkdir(parents=True, exist_ok=True)
    (out / f"dense__{slug}.json").write_text(
        json.dumps({"meta": meta, "runs": runs}, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
