"""Known-item retrieval benchmark on the REAL local library (mechanics, not relevance).

For N randomly sampled stored segments (fixed seed) a phrase is cut from the segment itself and
used as the query; success = a returned hit carries the same text. This measures whether the
index/normalisation/search machinery can find text that is certainly present (including pointed
Hebrew queried without niqqud). It does NOT measure relevance, halachic usefulness or answer
quality, which need human-judged gold sets (none exist yet).
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from myrabbi.hebrew.normalize import strip_marks, tokens
from myrabbi.library.models import Collection
from myrabbi.library.store import LibraryStore
from myrabbi.retrieval.engine import Retriever


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="var/corpus/library.db")
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--seed", type=int, default=20261213)
    ap.add_argument("--out", default="bench/results/retrieval_real_v0.json")
    a = ap.parse_args()
    store = LibraryStore(Path(a.db), collection=Collection.CORE)
    try:
        ret = Retriever(store)
        db = store.raw()
        max_rowid = db.execute("SELECT MAX(rowid) FROM segments").fetchone()[0]
        rng = random.Random(a.seed)  # noqa: S311  - benchmark sampling, not security
        report: dict[str, object] = {"seed": a.seed, "db_segments": store.segment_count()}
        for lang in ("he", "en"):
            ok1 = ok10 = tried = 0
            lat: list[float] = []
            misses: list[str] = []
            while tried < a.n:
                rid = rng.randint(1, max_rowid)
                row = db.execute(
                    "SELECT s.ref, s.text FROM segments s JOIN editions e ON "
                    "e.edition_id=s.edition_id AND json_extract(e.body,'$.content_version')="
                    "s.edition_version WHERE s.rowid>=? AND e.language=? LIMIT 1",
                    (rid, lang),
                ).fetchone()
                if row is None:
                    continue
                ref, text = row
                toks = tokens(text)
                if len(toks) < 6:
                    continue
                start = rng.randint(0, len(toks) - 5)
                phrase_toks = toks[start : start + 4]
                query = " ".join(phrase_toks)
                if lang == "he":
                    query = strip_marks(query)
                tried += 1
                t0 = time.perf_counter()
                hits = ret.search(query, phrase=True, language=lang, limit=10)
                lat.append((time.perf_counter() - t0) * 1000)
                texts = [h.text for h in hits]
                ok10 += text in texts
                ok1 += bool(texts) and texts[0] == text
                if text not in texts:
                    misses.append(ref)
            report[lang] = {
                "queries": tried,
                "known_item_hit_at_1": round(ok1 / tried, 4),
                "known_item_hit_at_10": round(ok10 / tried, 4),
                "latency_ms_p50": round(pct(lat, 0.5), 1),
                "latency_ms_p95": round(pct(lat, 0.95), 1),
                "missed_refs_sample": misses[:10],
                "note": "hit@1 can be < 1 when identical phrases occur in other segments",
            }
        Path(a.out).write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(json.dumps(report, indent=2))
    finally:
        store.close()


if __name__ == "__main__":
    main()
