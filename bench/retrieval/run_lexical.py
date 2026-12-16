"""Stage 1 (project env): lexical runs.

Systems:
  lex_prod         - the production ``Retriever.search`` (FTS5, implicit AND of all tokens) over the
                     FULL 3.0M-segment library index, exactly as shipped (limit 300, no tuning).
  lex_prod_subset  - same call, hits restricted post-hoc to the benchmark-subset editions.
  bm25_or          - bench-only: BM25 over a standalone FTS5 index of the subset (same normalisation
                     as production), content words OR-ed (stop-words dropped).
  bm25_or_plus     - bench-only: as bm25_or plus Porter stemming (English) and crude Hebrew clitic
                     stripping (UNVERIFIED heuristic).
The library DB is opened read-only/immutable. Output: bench/retrieval/runs/lexical.json
"""

from __future__ import annotations

import argparse
import inspect
import json
import resource
import sqlite3
import time
from pathlib import Path

from common import OUT_DIR, WORK_DIR, make_retriever, open_ro, read_jsonl
from lexical_utils import content_tokens, expand_plus
from retrieval_lib import RANK_DEPTH, dedupe_refs, dedupe_with_sids, load_queries, query_text

from myrabbi.retrieval.engine import Retriever


def fts_query(toks: list[str]) -> str:
    return " OR ".join('"' + t.replace('"', "") + '"' for t in dict.fromkeys(toks))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="F")
    a = ap.parse_args()
    suffix = "" if a.tag == "F" else f"_{a.tag}"
    queries = load_queries(OUT_DIR / "queries.jsonl")
    has_any_term = "any_term" in inspect.signature(Retriever.search).parameters
    rows = read_jsonl(WORK_DIR / "subset.jsonl")
    sid_ref = [r["ref"] for r in rows]
    manifest = json.loads((OUT_DIR / "subset_manifest.json").read_text(encoding="utf-8"))
    subset_editions = {e["edition_id"] for e in manifest["editions"]}
    conn = open_ro()
    ret = make_retriever(conn)
    fts = sqlite3.connect(f"file:{WORK_DIR / f'subset_fts{suffix}.db'}?mode=ro", uri=True)
    fts_plus = sqlite3.connect(f"file:{WORK_DIR / f'subset_fts_plus{suffix}.db'}?mode=ro", uri=True)
    sql = "SELECT rowid, bm25(fts) FROM fts WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT 300"

    # warm-up (not recorded): page in the FTS structures so latency is steady-state
    if a.tag == "F":
        ret.search("warm up query", limit=5)
    runs: dict[str, dict[str, dict[str, object]]] = {}
    for q in queries:
        qid = q["id"]
        runs[qid] = {}
        for mode in ("ctx", "solo"):
            if mode == "solo" and not q["context"]:
                continue
            text = query_text(q, mode)
            rec: dict[str, object] = {}
            t0 = time.perf_counter()
            toks = content_tokens(text)
            if a.tag == "F":
                variants: list[tuple[str, str, dict[str, bool]]] = [
                    ("lex_prod", text, {}),
                    ("lex_prod_content", " ".join(toks), {}),
                ]
                if (
                    has_any_term
                ):  # OR-mode option present in the working tree (not part of the audited commit)
                    variants.append(("lex_prod_any", " ".join(toks), {"any_term": True}))
                for prefix, qtxt, kw in variants:
                    t0 = time.perf_counter()
                    hits = ret.search(qtxt, limit=300, **kw)
                    lat = (time.perf_counter() - t0) * 1000
                    refs, _ = dedupe_refs([h.ref for h in hits])
                    rec[prefix] = {
                        "refs": refs[:RANK_DEPTH],
                        "scores": [],
                        "n_raw_hits": len(hits),
                        "latency_ms": lat,
                    }
                    sub = [h.ref for h in hits if h.edition_id in subset_editions]
                    srefs, _ = dedupe_refs(sub)
                    rec[prefix + "_subset"] = {
                        "refs": srefs[:RANK_DEPTH],
                        "scores": [],
                        "n_raw_hits": len(sub),
                        "latency_ms": lat,
                    }
            for name, db, tk in (
                ("bm25_or", fts, toks),
                ("bm25_or_plus", fts_plus, expand_plus(toks)),
            ):
                t0 = time.perf_counter()
                res = db.execute(sql, (fts_query(tk),)).fetchall() if tk else []
                lat2 = (time.perf_counter() - t0) * 1000
                refs2, sc2, sd2 = dedupe_with_sids(
                    [sid_ref[r[0]] for r in res], [-float(r[1]) for r in res], [r[0] for r in res]
                )
                rec[name] = {
                    "refs": refs2[:RANK_DEPTH],
                    "scores": sc2[:RANK_DEPTH],
                    "sids": sd2[:RANK_DEPTH],
                    "n_raw_hits": len(res),
                    "latency_ms": lat2,
                }
            runs[qid][mode] = rec  # type: ignore[assignment]
    out = Path(OUT_DIR / "runs" / a.tag)
    out.mkdir(parents=True, exist_ok=True)
    meta = {
        "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
        "fts_subset_bytes": (WORK_DIR / f"subset_fts{suffix}.db").stat().st_size,
        "fts_plus_bytes": (WORK_DIR / f"subset_fts_plus{suffix}.db").stat().st_size,
        "library_db_bytes": Path(conn.execute("PRAGMA database_list").fetchone()[2]).stat().st_size,
        "tag": a.tag,
    }
    (out / "lexical.json").write_text(
        json.dumps({"meta": meta, "runs": runs}, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
