"""Generate UNAPPROVED review candidates for the six everyday topics.

Each candidate is a QUESTION plus retrieval suggestions. It contains NO answer. Evidence entries
hold only identifiers and a sha256 of the stored text (no source text is republished). Anchor
refs are my suggestions of where the topic is discussed; relevance is UNVERIFIED and the reviewer
decides. An anchor that is not found in the corpus is skipped and reported, never invented.

    uv run python scripts/make_candidates.py [--corpus var/corpus/library.db] [--out ...]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from myrabbi.library.collections import CORE_POLICY
from myrabbi.library.store import LibraryStore
from myrabbi.retrieval.engine import Hit, Retriever
from myrabbi.review.models import CandidateEvidence, CandidatePackage

# (candidate_id, topic, neutral question, retrieval query, anchor refs to look up)
SPECS: tuple[tuple[str, str, str, str, tuple[str, ...]], ...] = (
    (
        "prayer-obligation",
        "prayer",
        "What are the obligations regarding daily prayer?",
        "prayer obligation daily",
        ("Mishneh Torah, Prayer and the Priestly Blessing 1:1", "Mishnah Berakhot 4:1"),
    ),
    (
        "prayer-times",
        "prayer",
        "What are the times for the morning prayer?",
        "morning prayer time",
        ("Shulchan Arukh, Orach Chayim 89:1", "Mishnah Berakhot 1:2"),
    ),
    (
        "prayer-shema",
        "prayer",
        "What is the obligation to recite the Shema and when does it apply?",
        "recite Shema time",
        ("Mishnah Berakhot 1:1", "Mishneh Torah, Reading the Shema 1:1"),
    ),
    (
        "blessings-fruit",
        "blessings",
        "Which blessing is said before eating fruit?",
        "blessing before eating fruit",
        ("Mishnah Berakhot 6:1", "Shulchan Arukh, Orach Chayim 202:1"),
    ),
    (
        "blessings-general",
        "blessings",
        "What is the basis for saying blessings before and after enjoyment?",
        "blessing before enjoyment",
        ("Mishneh Torah, Blessings 1:1", "Mishnah Berakhot 6:1"),
    ),
    (
        "blessings-bread",
        "blessings",
        "What is the blessing over bread and what does it cover?",
        "blessing over bread",
        ("Mishnah Berakhot 6:1", "Shulchan Arukh, Orach Chayim 167:1"),
    ),
    (
        "shabbat-melachot",
        "shabbat",
        "What are the categories of work prohibited on Shabbat?",
        "forbidden work Sabbath categories",
        ("Mishnah Shabbat 7:2", "Mishneh Torah, Sabbath 1:1"),
    ),
    (
        "shabbat-candles",
        "shabbat",
        "What is the practice of lighting candles before Shabbat?",
        "Sabbath candles lighting",
        ("Shulchan Arukh, Orach Chayim 263:1", "Mishneh Torah, Sabbath 5:1"),
    ),
    (
        "shabbat-preparation",
        "shabbat",
        "What preparations are made on the eve of Shabbat?",
        "preparation eve of Sabbath",
        ("Shulchan Arukh, Orach Chayim 242:1", "Mishneh Torah, Sabbath 30:1"),
    ),
    (
        "holidays-yomtov-work",
        "holidays",
        "How does work on a festival differ from work on Shabbat?",
        "festival work permitted food preparation",
        ("Mishneh Torah, Rest on a Holiday 1:1", "Mishnah Beitzah 5:2"),
    ),
    (
        "holidays-seder",
        "holidays",
        "What are the main elements of the Passover seder?",
        "Passover eve seder matzah",
        ("Mishnah Pesachim 10:1", "Mishneh Torah, Leavened and Unleavened Bread 7:1"),
    ),
    (
        "holidays-new-year",
        "holidays",
        "What does the tradition say about the days of the year that mark a new year?",
        "new year four",
        ("Mishnah Rosh Hashanah 1:1",),
    ),
    (
        "kashrut-meat-milk",
        "kashrut",
        "What are the laws on mixing meat and milk?",
        "meat and milk",
        (
            "Mishnah Chullin 8:1",
            "Mishneh Torah, Forbidden Foods 9:1",
            "Shulchan Arukh, Yoreh De'ah 87:1",
        ),
    ),
    (
        "kashrut-waiting",
        "kashrut",
        "How long is waiting between meat and dairy?",
        "waiting between meat and milk",
        ("Shulchan Arukh, Yoreh De'ah 89:1",),
    ),
    (
        "kashrut-blood",
        "kashrut",
        "What is the prohibition on eating blood and how is meat treated?",
        "blood prohibited eating",
        ("Mishneh Torah, Forbidden Foods 6:1",),
    ),
    (
        "everyday-morning-hands",
        "everyday-practice",
        "What is the practice of washing hands in the morning?",
        "washing hands morning",
        ("Shulchan Arukh, Orach Chayim 4:1", "Mishneh Torah, Prayer and the Priestly Blessing 4:1"),
    ),
    (
        "everyday-rising",
        "everyday-practice",
        "How does the tradition describe the start of the day?",
        "rise in the morning",
        ("Shulchan Arukh, Orach Chayim 1:1",),
    ),
    (
        "everyday-eating-hands",
        "everyday-practice",
        "What is the practice of washing hands before a meal?",
        "washing hands before eating bread",
        ("Shulchan Arukh, Orach Chayim 158:1", "Mishnah Berakhot 8:2"),
    ),
)


def _evidence(hits: list[Hit], query: str) -> list[CandidateEvidence]:
    return [
        CandidateEvidence(
            ref=h.ref,
            version_title=h.version_title,
            language=h.language,
            license_label=h.license,
            text_sha256=hashlib.sha256(h.text.encode()).hexdigest(),
            retrieval_query=query,
        )
        for h in hits
    ]


def build(corpus: Path) -> tuple[list[CandidatePackage], list[str]]:
    store = LibraryStore(corpus, policy=CORE_POLICY)
    try:
        r = Retriever(store)
        packages: list[CandidatePackage] = []
        report: list[str] = []
        for cid, topic, question, query, anchors in SPECS:
            ev: list[CandidateEvidence] = []
            seen: set[tuple[str, str]] = set()
            for ref in anchors:
                hits = r.lookup_ref(ref)
                if not hits:
                    report.append(f"{cid}: anchor not in corpus (skipped): {ref}")
                    continue
                ev.extend(
                    e for e in _evidence(hits, f"ref:{ref}") if (e.ref, e.version_title) not in seen
                )
                seen.update((h.ref, h.version_title) for h in hits)
            found = r.search(query, limit=3)
            ev.extend(e for e in _evidence(found, query) if (e.ref, e.version_title) not in seen)
            if not ev:
                report.append(f"{cid}: NO evidence found; candidate omitted")
                continue
            packages.append(
                CandidatePackage(
                    candidate_id=cid,
                    topic=topic,
                    canonical_question=question,
                    retrieved_evidence=tuple(ev),
                )
            )
        return packages, report
    finally:
        store.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, default=Path("var/corpus/library.db"))
    ap.add_argument("--out", type=Path, default=Path("data/review/candidates"))
    args = ap.parse_args(argv)
    if not args.corpus.exists():
        print(f"corpus not found: {args.corpus} (build it with scripts/ingest_library.py)")
        return 2
    packages, report = build(args.corpus)
    args.out.mkdir(parents=True, exist_ok=True)
    for old in args.out.glob("*.json"):
        old.unlink()
    for p in packages:
        (args.out / f"{p.candidate_id}.json").write_text(
            json.dumps(json.loads(p.model_dump_json()), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    for line in report:
        print("NOTE:", line)
    print(f"wrote {len(packages)} UNAPPROVED candidate packages to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
