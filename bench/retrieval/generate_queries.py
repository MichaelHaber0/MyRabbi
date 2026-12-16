"""Deterministic generator for the retrieval benchmark query set (bench/retrieval/queries.jsonl).

Inputs: hand-authored specs (specs_a.py, specs_b.py) + corpus-structure-derived commentary queries
(seeded). Every gold label is validated mechanically against the benchmark corpus subset (ref
exists, anchor words occur in the stored text). Nothing here is rabbinically reviewed.

    uv run python bench/retrieval/generate_queries.py
"""

from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from dataclasses import replace
from typing import Any

from common import OUT_DIR, WORK_DIR, read_jsonl, write_jsonl
from specs_a import PART_A
from specs_b import PART_B
from specs_base import G, Gold, P, Q, Spec
from validate_specs import validate

SEED = 20261213
LABEL = "engineering-authored, NOT rabbinically reviewed"
TORAH = ("Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy")


def derived_commentary(rows: list[dict[str, Any]], n_en: int, n_he: int) -> list[Spec]:
    """Queries derived from corpus STRUCTURE: Torah verse -> Rashi comment group on that verse.

    The verse is quoted (first words) in the query; gold = the Rashi segments attached to that
    verse (grade 2, by ref prefix) and the verse itself (grade 1). Relevance is structural
    attachment only; the content of Rashi's comment was not read or judged.
    """
    rashi_prefixes: set[str] = set()
    for r in rows:
        m = re.fullmatch(rf"(Rashi on (?:{'|'.join(TORAH)}) \d+:\d+):\d+", r["ref"])
        if m:
            rashi_prefixes.add(m.group(1))
    en_verse: dict[str, str] = {}
    he_verse: dict[str, str] = {}
    for r in rows:
        if r["group"] == "tanakh_en" and r["ref"].split(" ")[0] in TORAH:
            en_verse[r["ref"]] = r["embed_text"]
        elif r["group"] == "tanakh_he" and r["ref"].split(" ")[0] in TORAH:
            he_verse[r["ref"]] = r["embed_text"]
    cands = sorted(
        ref
        for ref in en_verse
        if "Rashi on " + ref in rashi_prefixes and len(en_verse[ref].split()) >= 12
    )
    rng = random.Random(SEED)
    pick = rng.sample(cands, n_en + n_he)
    out: list[Spec] = []
    for i, ref in enumerate(pick):
        prefix = f"Rashi on {ref}:"
        if i < n_en:
            words = en_verse[ref].split()[:12]
            q = f"What does Rashi say about the verse: {' '.join(words)}?"
            out.append(
                Q(
                    "derived_commentary",
                    "en",
                    q,
                    [P(prefix, 2), G(ref, (), 1)],
                    note=f"seed-derived from {ref}",
                )
            )
        else:
            words = he_verse[ref].split()[:7]
            q = f"מה אומר רש״י על הפסוק: {' '.join(words)}"
            out.append(
                Q(
                    "derived_commentary",
                    "he",
                    q,
                    [P(prefix, 2), G(ref, (), 1)],
                    note=f"seed-derived from {ref}",
                )
            )
    return out


def attach_commentary(specs: list[Spec], refs: set[str]) -> list[Spec]:
    """Structure-derived grade-1 groups: Rashi/Ramban segments attached to a gold TORAH verse.

    (Commentary-on links are not stored in the library DB (relationships table is empty), but the
    commentary refs encode the verse they comment on: 'Rashi on Exodus 3:2:1' comments on Exodus 3:2.)
    """
    pat = re.compile(rf"^(?:{'|'.join(TORAH)}) \d+:\d+$")
    out: list[Spec] = []
    for sp in specs:
        have = {g.prefix for g in sp.gold if g.prefix}
        extra: list[Gold] = []
        for g in sp.gold:
            if g.ref and pat.match(g.ref):
                for who in ("Rashi", "Ramban"):
                    pre = f"{who} on {g.ref}:"
                    if pre not in have and any(r.startswith(pre) for r in refs):
                        extra.append(P(pre, 1))
                        have.add(pre)
        out.append(replace(sp, gold=(*sp.gold, *extra)) if extra else sp)
    return out


def main() -> None:
    rows = read_jsonl(WORK_DIR / "subset.jsonl")
    specs: list[Spec] = [*PART_A, *PART_B, *derived_commentary(rows, 24, 16)]
    specs = attach_commentary(specs, {r["ref"] for r in rows})
    problems = validate(specs)
    if problems:
        for p in problems:
            print(json.dumps(p, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(f"{len(problems)} gold validation problems; not writing queries")
    per_cat: Counter[str] = Counter()
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    for sp in specs:
        key = (sp.query, sp.context)
        if key in seen:
            raise SystemExit(f"duplicate query: {sp.query!r}")
        seen.add(key)
        per_cat[sp.category] += 1
        out.append(
            {
                "id": f"{sp.category}-{per_cat[sp.category]:03d}",
                "category": sp.category,
                "lang": sp.lang,
                "query": sp.query,
                "context": list(sp.context),
                "expect": sp.expect,
                "gold": [
                    {
                        k: v
                        for k, v in ({"ref": g.ref, "prefix": g.prefix, "grade": g.grade}).items()
                        if v is not None
                    }
                    for g in sp.gold
                ],
                "note": sp.note,
                "gold_provenance": LABEL,
            }
        )
    write_jsonl(OUT_DIR / "queries.jsonl", out)
    summary = {
        "n_queries": len(out),
        "per_category": dict(sorted(per_cat.items())),
        "n_answerable": sum(1 for q in out if q["expect"] == "answer"),
        "n_abstain": sum(1 for q in out if q["expect"] == "abstain"),
        "gold_groups": sum(len(q["gold"]) for q in out),
        "seed": SEED,
        "gold_validation_problems": 0,
        "gold_provenance": LABEL,
    }
    (OUT_DIR / "queries_summary.json").write_text(
        json.dumps(summary, indent=1) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
