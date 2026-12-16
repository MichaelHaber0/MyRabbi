"""Embed a corpus subset LOCALLY with an open-weight model (CPU, <=2 threads). Run in the isolated venv.

    HF_HOME=... <venv>/bin/python bench/retrieval/embed_subset.py --model intfloat/multilingual-e5-small \
        --subset var/bench_retrieval/subset.jsonl --tag F

No corpus text leaves the machine: the only network traffic is the (one-off) model download.
Chunked + resumable. Writes <out>/emb.npy (float32, L2-normalised), <out>/sids.npy, <out>/meta.json.
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

torch.set_num_threads(2)

PASSAGE_PREFIX = {
    "intfloat/multilingual-e5-small": "passage: ",
    "intfloat/multilingual-e5-base": "passage: ",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--subset", required=True)
    ap.add_argument("--sids", default=None, help="optional json list of sids to embed")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--max-len", type=int, default=128)
    ap.add_argument("--chunk", type=int, default=2048)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--out-root", default="var/bench_retrieval/emb")
    a = ap.parse_args()

    rows = [
        json.loads(line)
        for line in Path(a.subset).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if a.sids:
        keep = set(json.loads(Path(a.sids).read_text()))
        rows = [r for r in rows if r["sid"] in keep]
    out = Path(a.out_root) / f"{a.model.replace('/', '__')}__{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    pre = PASSAGE_PREFIX.get(a.model, "")
    texts = [pre + r["embed_text"] for r in rows]
    sids = np.array([r["sid"] for r in rows], dtype=np.int64)

    model = SentenceTransformer(a.model, device="cpu")
    model.max_seq_length = a.max_len
    tok = model.tokenizer(texts[:: max(1, len(texts) // 2000)], truncation=False)["input_ids"]
    lens = np.array([len(t) for t in tok])
    trunc_frac = float((lens > a.max_len).mean())

    t_start = time.time()
    done_chunks = 0
    parts: list[np.ndarray] = []
    n_chunks = (len(texts) + a.chunk - 1) // a.chunk
    for ci in range(n_chunks):
        cf = out / f"chunk_{ci:05d}.npy"
        if cf.exists():
            parts.append(np.load(cf))
            continue
        sl = texts[ci * a.chunk : (ci + 1) * a.chunk]
        e = model.encode(
            sl, batch_size=a.batch, normalize_embeddings=True, show_progress_bar=False
        ).astype(np.float32)
        np.save(cf, e)
        parts.append(e)
        done_chunks += 1
        el = time.time() - t_start
        print(
            f"chunk {ci + 1}/{n_chunks} {el:.0f}s elapsed, "
            f"rss_max={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f}MB",
            flush=True,
        )
    emb = np.concatenate(parts)
    wall = time.time() - t_start
    np.save(out / "emb.npy", emb)
    np.save(out / "sids.npy", sids)
    new_segs = min(len(texts), done_chunks * a.chunk)
    meta = {
        "model": a.model,
        "tag": a.tag,
        "n_segments": len(texts),
        "dim": int(emb.shape[1]),
        "max_len_tokens": a.max_len,
        "truncated_fraction_sampled": round(trunc_frac, 4),
        "threads": 2,
        "wall_s_this_run": round(wall, 1),
        "segments_embedded_this_run_upper_bound": new_segs,
        "segs_per_s_this_run": round(new_segs / wall, 2) if done_chunks and wall > 0 else None,
        "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
        "index_bytes_fp32": int(emb.nbytes),
        "prefix_passage": pre,
        "torch": torch.__version__,
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
