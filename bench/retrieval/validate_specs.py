"""Mechanical validation of gold labels against the subset (existence + anchor words)."""

from __future__ import annotations

import json
from collections import defaultdict

from common import WORK_DIR, norm_for_fts, read_jsonl
from specs_base import Spec


def load_index() -> tuple[dict[str, str], list[str]]:
    rows = read_jsonl(WORK_DIR / "subset.jsonl")
    by_ref: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_ref[r["ref"]].append(norm_for_fts(r["text"]))
    return {k: " | ".join(v) for k, v in by_ref.items()}, sorted(by_ref)


def validate(specs: list[Spec]) -> list[dict[str, object]]:
    text_by_ref, refs = load_index()
    problems: list[dict[str, object]] = []
    for sp in specs:
        for g in sp.gold:
            if g.ref is not None:
                t = text_by_ref.get(g.ref)
                if t is None:
                    problems.append(
                        {"query": sp.query, "ref": g.ref, "problem": "ref not in subset"}
                    )
                    continue
                miss = [a for a in g.anchors if norm_for_fts(a) not in t]
                if miss:
                    problems.append(
                        {"query": sp.query, "ref": g.ref, "problem": f"anchor missing: {miss}"}
                    )
            elif g.prefix is not None and not any(r.startswith(g.prefix) for r in refs):
                problems.append({"query": sp.query, "prefix": g.prefix, "problem": "prefix empty"})
    return problems


if __name__ == "__main__":
    import sys

    from specs_a import PART_A

    specs: list[Spec] = list(PART_A)
    try:
        from specs_b import PART_B

        specs += PART_B
    except ImportError:
        pass
    probs = validate(specs)
    print(len(specs), "specs;", len(probs), "problems")
    for p in probs:
        print(json.dumps(p, ensure_ascii=False))
    sys.exit(0)
