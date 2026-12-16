"""Stage 3 (stdlib only): RRF fusion, rerank-candidate export, metrics, failure analysis.

    python bench/retrieval/fuse_eval.py candidates --system <name> --depth 30
    python bench/retrieval/fuse_eval.py report

RELEVANCE is not AUTHORITY. All numbers are against an ENGINEERING-AUTHORED, NOT rabbinically
reviewed gold set over a corpus SUBSET (see docs/research/RETRIEVAL_BENCH_V1.md).
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from retrieval_lib import RANK_DEPTH, auroc, load_queries, mean_metrics, pctl, query_metrics, rrf

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
RESULTS = HERE / "results"
RRF_K = 60

SystemRuns = dict[str, dict[str, dict[str, Any]]]  # qid -> mode -> record


def load_systems(tag: str) -> tuple[dict[str, SystemRuns], dict[str, Any]]:
    systems: dict[str, SystemRuns] = {}
    meta: dict[str, Any] = {}
    for f in sorted((RUNS / tag).glob("*.json")):
        if f.name.startswith("candidates"):
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if f.name == "lexical.json":
            meta["lexical"] = d["meta"]
            for name in [n for n in next(iter(next(iter(d["runs"].values())).values())) if n]:
                systems[name] = {
                    qid: {m: rec[name] for m, rec in modes.items()}
                    for qid, modes in d["runs"].items()
                }
        elif f.name.startswith("dense__"):
            name = "dense:" + f.stem.removeprefix("dense__").replace("intfloat__", "").replace(
                "BAAI__", ""
            ).replace("sentence-transformers__", "")
            meta[name] = d["meta"]
            systems[name] = d["runs"]
        elif f.name.startswith("rerank__"):
            name = "rerank:" + f.stem.removeprefix("rerank__")
            meta[name] = d["meta"]
            systems[name] = d["runs"]
    return systems, meta


def add_hybrids(systems: dict[str, SystemRuns]) -> None:
    dense = [n for n in systems if n.startswith("dense:")]
    for d in dense:
        for lex in ("bm25_or", "bm25_or_plus"):
            name = f"hybrid_rrf:{lex}+{d.removeprefix('dense:')}"
            runs: SystemRuns = {}
            for qid, modes in systems[d].items():
                runs[qid] = {}
                for mode, rec in modes.items():
                    lrec = systems[lex][qid][mode]
                    refs, scores = rrf([lrec["refs"], rec["refs"]], k=RRF_K)
                    sid_of: dict[str, int] = {}
                    for src in (rec, lrec):
                        for r, s in zip(src["refs"], src.get("sids", []), strict=False):
                            sid_of.setdefault(r, s)
                    runs[qid][mode] = {
                        "refs": refs,
                        "scores": scores,
                        "sids": [sid_of.get(r, -1) for r in refs],
                        "latency_ms": lrec["latency_ms"] + rec["latency_ms"],
                    }
            systems[name] = runs


def conf_score(system: str, rec: dict[str, Any]) -> float:
    if system.startswith("lex_prod"):
        return 1.0 if rec["refs"] else 0.0
    sc = rec.get("scores") or []
    return float(sc[0]) if sc else -1e9


def evaluate(
    system: str,
    runs: SystemRuns,
    queries: list[dict[str, Any]],
    mode_for: dict[str, str],
    extra_latency: float = 0.0,
) -> dict[str, Any]:
    per_q: dict[str, dict[str, float]] = {}
    lat: list[float] = []
    for q in queries:
        if q["expect"] != "answer":
            continue
        rec = runs[q["id"]][mode_for[q["id"]]]
        per_q[q["id"]] = query_metrics(rec["refs"], q["gold"])
    ci: dict[str, list[float]] = {}
    qlist = list(per_q.values())
    rng = random.Random(7)
    for metric in ("success_primary@10", "ndcg@10", "mrr_primary"):
        boots = sorted(
            sum(m[metric] for m in rng.choices(qlist, k=len(qlist))) / len(qlist)
            for _ in range(1000)
        )
        ci[metric] = [round(boots[25], 4), round(boots[974], 4)]
    by_cat: dict[str, list[dict[str, float]]] = defaultdict(list)
    by_lang: dict[str, list[dict[str, float]]] = defaultdict(list)
    for q in queries:
        if q["id"] in per_q:
            by_cat[q["category"]].append(per_q[q["id"]])
            by_lang[q["lang"]].append(per_q[q["id"]])
    for q in queries:
        lat.append(runs[q["id"]][mode_for[q["id"]]]["latency_ms"] + extra_latency)
    ans = [
        conf_score(system, runs[q["id"]][mode_for[q["id"]]])
        for q in queries
        if q["expect"] == "answer"
    ]
    neg = [
        conf_score(system, runs[q["id"]][mode_for[q["id"]]])
        for q in queries
        if q["expect"] == "abstain"
    ]
    # operating point: accept top-1 when confidence >= thr; thr = 5th percentile of answerable (95% accepted)
    thr = sorted(ans)[int(0.05 * len(ans))] if ans else 0.0
    abst = {
        "n_answerable": len(ans),
        "n_insufficient": len(neg),
        "auroc_answerable_vs_insufficient": round(auroc(ans, neg), 4),
        "thr_accept95_answerable": thr,
        "false_confident_rate_at_accept95": round(sum(1 for s in neg if s >= thr) / len(neg), 4)
        if neg
        else None,
        "answerable_accepted_at_thr": round(sum(1 for s in ans if s >= thr) / len(ans), 4),
        "note": "threshold chosen IN-SAMPLE on the same queries; indicative only",
    }
    return {
        "overall": mean_metrics(list(per_q.values())),
        "bootstrap95_ci": ci,
        "n_answerable_queries": len(per_q),
        "by_category": {k: {"n": len(v), **mean_metrics(v)} for k, v in sorted(by_cat.items())},
        "by_query_language": {
            k: {"n": len(v), **mean_metrics(v)} for k, v in sorted(by_lang.items())
        },
        "latency_ms": {
            "mean": round(sum(lat) / len(lat), 2),
            "p50": round(pctl(lat, 0.5), 2),
            "p95": round(pctl(lat, 0.95), 2),
        },
        "abstention": abst,
    }


def failures(
    system: str, runs: SystemRuns, queries: list[dict[str, Any]], mode_for: dict[str, str]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for q in queries:
        if q["expect"] != "answer":
            continue
        rec = runs[q["id"]][mode_for[q["id"]]]
        m = query_metrics(rec["refs"], q["gold"])
        if m["success_primary@10"] == 0.0:
            out.append(
                {
                    "id": q["id"],
                    "category": q["category"],
                    "query": q["query"]
                    if not q["context"]
                    else " || ".join([*q["context"], q["query"]]),
                    "gold": [
                        g.get("ref") or g["prefix"] + "*" for g in q["gold"] if g["grade"] == 2
                    ],
                    "top3_returned": rec["refs"][:3],
                    "n_returned": len(rec["refs"]),
                    "first_primary_rank": next(
                        (i + 1 for i, r in enumerate(rec["refs"]) if _is_primary(r, q["gold"])),
                        None,
                    ),
                }
            )
    return out


def _is_primary(ref: str, gold: list[dict[str, Any]]) -> bool:
    for g in gold:
        if g["grade"] == 2 and (
            g.get("ref") == ref or (g.get("prefix") and ref.startswith(g["prefix"]))
        ):
            return True
    return False


def cmd_candidates(tag: str, system: str, depth: int) -> None:
    systems, _ = load_systems(tag)
    add_hybrids(systems)
    runs = systems[system]
    cands: dict[str, dict[str, Any]] = {}
    for qid, modes in runs.items():
        cands[qid] = {}
        for mode, rec in modes.items():
            cands[qid][mode] = {
                "refs": rec["refs"][:RANK_DEPTH],
                "sids": rec["sids"][:RANK_DEPTH],
                "depth": depth,
            }
    (RUNS / tag / "candidates.json").write_text(
        json.dumps({"base_system": system, "depth": depth, "cands": cands}) + "\n"
    )
    print(f"wrote candidates for {system} depth {depth} ({tag})")


def report_tag(tag: str, queries: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    systems, meta = load_systems(tag)
    add_hybrids(systems)
    for name, m in meta.items():  # rerank latency = rerank time + base-system latency (end-to-end)
        if name.startswith("rerank:"):
            base = systems[m["base_system"]]
            for qid, modes in systems[name].items():
                for mode, rec in modes.items():
                    rec["latency_ms"] = rec["latency_ms"] + base[qid][mode]["latency_ms"]
    results: dict[str, Any] = {"systems": {}, "ablation_context_standalone": {}, "meta": meta}
    ctx_mode = {q["id"]: "ctx" for q in queries}
    solo_mode = {q["id"]: ("solo" if q["context"] else "ctx") for q in queries}
    all_failures: dict[str, Any] = {}
    for name, runs in systems.items():
        results["systems"][name] = evaluate(name, runs, queries, ctx_mode)
        all_failures[name] = failures(name, runs, queries, ctx_mode)
        ctx_q = [q for q in queries if q["context"]]
        sub = evaluate(name, runs, ctx_q, solo_mode)
        sub_ctx = evaluate(name, runs, ctx_q, ctx_mode)
        results["ablation_context_standalone"][name] = {
            "followup_alone_success_primary@10": sub["overall"].get("success_primary@10"),
            "with_context_success_primary@10": sub_ctx["overall"].get("success_primary@10"),
        }
    print(f"=== corpus tag {tag}")
    print(
        "system | S@1 | S@5 | S@10 | S@20 | R@10(prim) | R@20(prim) | MRR | nDCG@10 | p50ms | p95ms | AUROC(abst)"
    )
    for name, r in results["systems"].items():
        o = r["overall"]
        print(
            f"{name} | {o['success_primary@1']} | {o['success_primary@5']} | {o['success_primary@10']} | "
            f"{o['success_primary@20']} | {o['recall_primary@10']} | {o['recall_primary@20']} | {o['mrr_primary']} | "
            f"{o['ndcg@10']} | {r['latency_ms']['p50']} | {r['latency_ms']['p95']} | "
            f"{r['abstention']['auroc_answerable_vs_insufficient']}"
        )
    return results, all_failures


def cmd_report() -> None:
    queries = load_queries(HERE / "queries.jsonl")
    res: dict[str, Any] = {}
    fails: dict[str, Any] = {}
    for tagdir in sorted(p for p in RUNS.iterdir() if p.is_dir()):
        res[tagdir.name], fails[tagdir.name] = report_tag(tagdir.name, queries)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "retrieval_bench_v1.json").write_text(
        json.dumps(res, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    (RESULTS / "failures_v1.json").write_text(
        json.dumps(fails, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("candidates")
    c.add_argument("--tag", default="F")
    c.add_argument("--system", required=True)
    c.add_argument("--depth", type=int, default=30)
    sub.add_parser("report")
    a = ap.parse_args()
    if a.cmd == "candidates":
        cmd_candidates(a.tag, a.system, a.depth)
    else:
        cmd_report()


if __name__ == "__main__":
    main()
