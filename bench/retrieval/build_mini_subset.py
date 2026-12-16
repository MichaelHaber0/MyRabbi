"""Mini subset M (~15k segments) so that several heavier embedding models can be compared on this CPU.

M = every segment whose ref is a gold ref / gold prefix (both languages)
  + 'hard' neighbours: +-2 verses/mishnayot around every gold Tanakh/Mishnah/halakhic ref
  + seeded uniform random filler from the rest of the subset F up to the target size.
M is EASIER than F (fewer distractors); numbers on M must not be compared to numbers on F.
"""

from __future__ import annotations

import json
import random
import re
from collections import Counter

from common import OUT_DIR, WORK_DIR, read_jsonl
from retrieval_lib import load_queries

TARGET = 15000
SEED = 20261213


def main() -> None:
    rows = read_jsonl(WORK_DIR / "subset.jsonl")
    queries = load_queries(OUT_DIR / "queries.jsonl")
    gold_refs = {g["ref"] for q in queries for g in q["gold"] if "ref" in g}
    gold_prefixes = tuple(g["prefix"] for q in queries for g in q["gold"] if "prefix" in g)
    chosen: set[int] = set()
    by_ref: dict[str, list[int]] = {}
    for r in rows:
        by_ref.setdefault(r["ref"], []).append(r["sid"])
        if r["ref"] in gold_refs or (gold_prefixes and r["ref"].startswith(gold_prefixes)):
            chosen.add(r["sid"])
    n_gold = len(chosen)
    for ref in gold_refs:
        m = re.fullmatch(r"(.+?:)(\d+)", ref)  # 'Genesis 1:3' -> 'Genesis 1:' + 3
        if not m:
            m2 = re.fullmatch(r"(.+ \d+:)(\d+)", ref)
            if not m2:
                continue
            m = m2
        base, n = m.group(1), int(m.group(2))
        for d in (-2, -1, 1, 2):
            if n + d >= 1:
                chosen.update(by_ref.get(f"{base}{n + d}", []))
    n_with_neighbours = len(chosen)
    rest = [r["sid"] for r in rows if r["sid"] not in chosen]
    rng = random.Random(SEED)
    chosen.update(rng.sample(rest, max(0, TARGET - len(chosen))))
    sids = sorted(chosen)
    (WORK_DIR / "mini_sids.json").write_text(json.dumps(sids))
    by_group = Counter(rows[s]["group"] for s in sids)
    man = {
        "target": TARGET,
        "segments": len(sids),
        "gold_segments": n_gold,
        "gold_plus_neighbours": n_with_neighbours,
        "random_filler": len(sids) - n_with_neighbours,
        "by_group": dict(sorted(by_group.items())),
        "seed": SEED,
    }
    (OUT_DIR / "mini_manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    print(json.dumps(man, indent=1))


if __name__ == "__main__":
    main()
