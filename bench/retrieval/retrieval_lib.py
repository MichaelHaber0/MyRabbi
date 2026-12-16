"""Stdlib-only helpers: query text construction, RRF fusion, ranking metrics, abstention analysis.

RELEVANCE is not AUTHORITY: every metric here measures whether a stored text was judged (by the
engineering-authored gold set) topically relevant to a query. A retrieval score never says that a
text is correct, binding or authoritative.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

RANK_DEPTH = 100


def load_queries(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(x) for x in fh if x.strip()]


def query_text(q: dict[str, Any], mode: str) -> str:
    """mode 'ctx': previous turns are prepended (context-dependent queries); 'solo': query only."""
    if mode == "ctx" and q.get("context"):
        return " ".join([*q["context"], q["query"]])
    return str(q["query"])


def dedupe_refs(
    refs: list[str], scores: list[float] | None = None
) -> tuple[list[str], list[float]]:
    seen: set[str] = set()
    out_r: list[str] = []
    out_s: list[float] = []
    for i, r in enumerate(refs):
        if r in seen:
            continue
        seen.add(r)
        out_r.append(r)
        out_s.append(scores[i] if scores else float(-i))
    return out_r, out_s


def dedupe_with_sids(
    refs: list[str], scores: list[float], sids: list[int]
) -> tuple[list[str], list[float], list[int]]:
    """Collapse to unique refs (best-ranked occurrence kept) keeping the sid of that occurrence."""
    seen: set[str] = set()
    o_r: list[str] = []
    o_s: list[float] = []
    o_i: list[int] = []
    for r, sc, sid in zip(refs, scores, sids, strict=True):
        if r in seen:
            continue
        seen.add(r)
        o_r.append(r)
        o_s.append(sc)
        o_i.append(sid)
    return o_r, o_s, o_i


def rrf(
    rank_lists: list[list[str]], k: int = 60, depth: int = RANK_DEPTH
) -> tuple[list[str], list[float]]:
    """Reciprocal Rank Fusion over ref lists (1/(k+rank), rank from 1)."""
    score: dict[str, float] = defaultdict(float)
    for lst in rank_lists:
        for i, r in enumerate(lst):
            score[r] += 1.0 / (k + i + 1)
    ordered = sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))[:depth]
    return [r for r, _ in ordered], [s for _, s in ordered]


def _covers(g: dict[str, Any], ref: str) -> bool:
    if "ref" in g:
        return bool(g["ref"] == ref)
    return ref.startswith(g["prefix"])


def judge(refs: list[str], gold: list[dict[str, Any]]) -> list[int]:
    """Per-rank gain grade (0/1/2). A gold group counts once, at its first covering rank."""
    used: set[int] = set()
    grades: list[int] = []
    for ref in refs:
        gr = 0
        for gi, g in enumerate(gold):
            if gi not in used and _covers(g, ref):
                used.add(gi)
                gr = int(g["grade"])
                break
        grades.append(gr)
    return grades


def query_metrics(refs: list[str], gold: list[dict[str, Any]]) -> dict[str, float]:
    grades = judge(refs, gold)
    prim_total = sum(1 for g in gold if g["grade"] == 2)
    out: dict[str, float] = {}
    for k in (1, 3, 5, 10, 20):
        top = grades[:k]
        out[f"success_any@{k}"] = float(any(x >= 1 for x in top))
        out[f"success_primary@{k}"] = float(any(x == 2 for x in top))
    for k in (10, 20):
        out[f"recall_primary@{k}"] = (
            (sum(1 for x in grades[:k] if x == 2) / prim_total) if prim_total else 0.0
        )
        all_total = len(gold)
        out[f"recall_all@{k}"] = (
            (sum(1 for x in grades[:k] if x >= 1) / all_total) if all_total else 0.0
        )
    rr = 0.0
    for i, x in enumerate(grades):
        if x == 2:
            rr = 1.0 / (i + 1)
            break
    out["mrr_primary"] = rr
    dcg = sum((2**x - 1) / math.log2(i + 2) for i, x in enumerate(grades[:10]))
    ideal = sorted((int(g["grade"]) for g in gold), reverse=True)[:10]
    idcg = sum((2**x - 1) / math.log2(i + 2) for i, x in enumerate(ideal))
    out["ndcg@10"] = dcg / idcg if idcg else 0.0
    return out


def mean_metrics(per_query: list[dict[str, float]]) -> dict[str, float]:
    if not per_query:
        return {}
    keys = per_query[0].keys()
    return {k: round(sum(m[k] for m in per_query) / len(per_query), 4) for k in keys}


def pctl(xs: list[float], q: float) -> float:
    ys = sorted(xs)
    if not ys:
        return 0.0
    return ys[min(len(ys) - 1, int(q * len(ys)))]


def auroc(pos: list[float], neg: list[float]) -> float:
    """P(score_pos > score_neg) + 0.5 P(tie); pos = answerable, neg = insufficient."""
    if not pos or not neg:
        return float("nan")
    wins = 0.0
    for p in pos:
        for n in neg:
            wins += 1.0 if p > n else 0.5 if p == n else 0.0
    return wins / (len(pos) * len(neg))
