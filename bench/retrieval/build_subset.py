"""Select the corpus SUBSET used for embedding evaluation (deterministic, honest, documented).

The library holds ~3.0M usable segments; embedding all of them on this 2-thread CPU budget is not
feasible. The subset is chosen by explicit rules (editions, not random sampling) so that it
contains Tanakh, Mishnah, Rashi/Ramban on the Torah, English Bavli, Mishneh Torah (en), Sefer
HaChinukh and Shulchan Arukh. It therefore contains ALL gold targets of the benchmark by
construction (validated by generate_queries.py) plus a large number of realistic distractors.
It is NOT a random sample of the library and numbers measured on it do not transfer 1:1 to the
3M-segment index (more distractors there).

Output: var/bench_retrieval/subset.jsonl (git-ignored; contains corpus text) and
bench/retrieval/subset_manifest.json (editions + counts only, no text).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from common import JOIN_CURRENT, LATEST_VISIBLE, OUT_DIR, WORK_DIR, embed_text, open_ro, write_jsonl

TORAH = ("Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy")
JPS = "The Holy Scriptures: A New Translation (JPS 1917)"
CHAVEL = (
    "Commentary on the Torah by Ramban (Nachmanides). Translated and annotated by Charles B. "
    "Chavel. New York, Shilo Pub. House, 1971-1976"
)


def rule(work: dict[str, Any], lang: str, vt: str) -> str | None:
    """Return the subset group name if (work, language, version_title) is selected."""
    cats = work["categories"]
    wid = work["work_id"]
    if re.search(r"\[[a-z]{2}\]", vt):  # foreign-language translations mislabelled as 'en'/'he'
        return None
    if cats[:2] in (["Tanakh", "Torah"], ["Tanakh", "Prophets"], ["Tanakh", "Writings"]):
        if lang == "he" and vt == "Tanach with Text Only":
            return "tanakh_he"
        if lang == "en" and vt == JPS:
            return "tanakh_en"
    is_mishnah = (
        work["classification"] == "mishnah-tosefta" and cats[0] == "Mishnah" and len(cats) == 2
    )
    if is_mishnah and (cats[1].startswith("Seder") or wid == "Pirkei Avot"):
        if lang == "he" and vt == "Mishnah, ed. Romm, Vilna 1913":
            return "mishnah_he"
        if lang == "en" and vt == "Mishnah Yomit by Dr. Joshua Kulp":
            return "mishnah_en"
    m = re.fullmatch(r"(Rashi|Ramban) on (\w+)", wid)
    if m and m.group(2) in TORAH:
        if m.group(1) == "Rashi" and vt == "Rashi Chumash, Metsudah Publications, 2009":
            return f"rashi_{lang}"
        if m.group(1) == "Ramban":
            if lang == "he" and vt == "Sefaria Vocalized Edition":
                return "ramban_he"
            if lang == "en" and vt == CHAVEL:
                return "ramban_en"
    is_bavli_en = cats[:2] == ["Talmud", "Bavli"] and len(cats) == 3 and lang == "en"
    if is_bavli_en and (
        vt.startswith("Tractate Berakot by A. Cohen") or vt == "Sefaria Community Translation"
    ):
        return "bavli_en"
    if wid.startswith("Mishneh Torah,") and lang == "en":
        if vt.startswith("The Mishneh Torah by Maimonides. trans. by Moses Hyamson"):
            return "mishneh_torah_en"
        if vt.startswith("Sefaria Edition. Translated by R. Francis Nataf"):
            return "mishneh_torah_en"
    if wid == "Sefer HaChinukh":
        if lang == "he" and vt == "Sefaria Vocalized Edition":
            return "chinukh_he"
        if lang == "en" and vt.startswith("Sefer HaChinukh, translated by R. Francis Nataf"):
            return "chinukh_en"
    if wid.startswith("Shulchan Arukh,") and cats[:2] == ["Halakhah", "Shulchan Arukh"]:
        if lang == "en" and vt == "Sefaria Community Translation":
            return "shulchan_arukh_en"
        if lang == "he" and ("Lemberg" in vt):
            return "shulchan_arukh_he"
    return None


def main() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    db = open_ro()
    eds = db.execute(
        "SELECT e.edition_id, e.work_id, e.language, e.version_title, "  # noqa: S608
        "json_extract(e.body,'$.content_version'), w.body FROM editions e JOIN works w "
        "ON w.work_id=e.work_id AND w.record_version="
        "(SELECT MAX(record_version) FROM works WHERE work_id=e.work_id) "
        f"WHERE {LATEST_VISIBLE} ORDER BY e.work_id, e.version_title"
    ).fetchall()
    rows: list[dict[str, Any]] = []
    manifest: list[dict[str, Any]] = []
    for eid, wid, lang, vt, cv, wbody in eds:
        work = json.loads(wbody)
        grp = rule(work, lang, vt)
        if grp is None:
            continue
        segs = db.execute(
            f"SELECT s.ref, s.text FROM {JOIN_CURRENT} WHERE s.edition_id=? AND "  # noqa: S608
            "s.edition_version=? ORDER BY s.ordinal",
            (eid, cv),
        ).fetchall()
        for ref, text in segs:
            et = embed_text(text)
            if not et:
                continue
            rows.append(
                {
                    "ref": ref,
                    "work_id": wid,
                    "edition_id": eid,
                    "version_title": vt,
                    "lang": lang,
                    "group": grp,
                    "text": text,
                    "embed_text": et,
                }
            )
        manifest.append(
            {
                "group": grp,
                "work_id": wid,
                "version_title": vt,
                "language": lang,
                "edition_id": eid,
                "segments": len(segs),
            }
        )
    for i, r in enumerate(rows):
        r["sid"] = i
    write_jsonl(WORK_DIR / "subset.jsonl", rows)
    by_group = Counter(r["group"] for r in rows)
    words = [len(r["embed_text"].split()) for r in rows]
    summary = {
        "segments_total": len(rows),
        "editions": len(manifest),
        "by_group": dict(sorted(by_group.items())),
        "mean_words": round(sum(words) / len(words), 1),
        "max_words": max(words),
        "distinct_refs": len({r["ref"] for r in rows}),
    }
    (OUT_DIR / "subset_manifest.json").write_text(
        json.dumps({"summary": summary, "editions": manifest}, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
