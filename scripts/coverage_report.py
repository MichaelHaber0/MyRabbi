# ruff: noqa: E501
"""Measured coverage report over the local library DB (read-only).

Writes ``data/library/coverage_editions.jsonl`` (one row per edition), ``data/library/coverage.json``
(aggregates + checklist) and ``docs/COVERAGE.md``. Everything reported is counted from the DB; the
report states what it could NOT measure. Licences are provider-asserted, status is UNVERIFIED
unless a human/source check says otherwise. Coverage is never claimed complete.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

# (label, predicate over categories+title). First-match is NOT used: each item counted independently.
CHECKLIST: tuple[tuple[str, str, str], ...] = (
    ("Written Torah (Chumash, base text)", "base", r"^Tanakh/Torah$"),
    ("Prophets (base text)", "base", r"^Tanakh/Prophets$"),
    ("Writings (base text)", "base", r"^Tanakh/Writings$"),
    ("Mishnah (base text)", "base", r"^Mishnah/Seder "),
    ("Tosefta (base text)", "base", r"^Tosefta/"),
    ("Babylonian Talmud (base text)", "talmud", r"^Bavli$"),
    ("Jerusalem Talmud (base text)", "talmud", r"^Yerushalmi$"),
    ("Midrash", "cat", r"^Midrash$"),
    ("Rashi (any work)", "title", r"^Rashi on "),
    ("Tosafot (any work)", "title", r"^Tosafot on "),
    ("Ramban (any work)", "title", r"^Ramban on "),
    ("Mishneh Torah (Rambam)", "title", r"^Mishneh Torah"),
    ("Tur", "title", r"^Tur\b|^Arbaah Turim"),
    ("Shulchan Arukh", "title", r"^Shulchan Arukh"),
    ("Mishnah Berurah", "title", r"^Mishnah Berurah"),
    ("Arukh HaShulchan", "title", r"^Arukh HaShulchan"),
    ("Kaf HaChayim", "title", r"^Kaf HaChayim"),
    # Sefaria spells the title "Ben Ish Hai"; the Hebrew edition ingested so far holds the
    # introduction + drashot only (halachot are on RIGHTS_HOLD): see COVERAGE_EXPANSION_PHASE2.md.
    ("Ben Ish Chai (any spelling; may be drashot only)", "title", r"^Ben Ish (Chai|Hai)"),
    ("Shach (Siftei Kohen)", "title", r"^Siftei Kohen on Shulchan Arukh"),
    ("Taz (Turei Zahav)", "title", r"^Turei Zahav on Shulchan Arukh"),
    ("Rav Pealim (Responsa)", "title", r"Rav Pealim"),
    ("Responsa", "cat", r"^Responsa$"),
    ("Siddur / Liturgy", "cat", r"^Liturgy$"),
    ("Zohar / Kabbalah", "cat", r"^Kabbalah$"),
    ("Mussar / Jewish Thought", "cat", r"^Jewish Thought$|^Musar$"),
)
DAF = re.compile(r"^(?P<w>.+) (?P<n>\d+)(?P<s>[ab])$")


def load(db: sqlite3.Connection) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    works = {w: json.loads(b) for w, b in db.execute("SELECT work_id, body FROM works")}
    eds: dict[str, dict[str, Any]] = {}
    for body in (r[0] for r in db.execute("SELECT body FROM editions ORDER BY record_version")):
        e = json.loads(body)
        eds[e["edition_id"]] = e  # last record_version wins (append-only history)
    return list(eds.values()), works


def daf_gaps(db: sqlite3.Connection, edition_id: str, version: int) -> int | None:
    """Missing dapim between first and last daf present (Talmud-style section refs only)."""
    secs = [
        r[0]
        for r in db.execute(
            "SELECT DISTINCT section_ref FROM segments WHERE edition_id=? AND edition_version=?",
            (edition_id, version),
        )
    ]
    pts = [m for s in secs if (m := DAF.match(s))]
    if len(pts) < 2 or len(pts) < len(secs) * 0.9:
        return None
    idx = sorted(int(m["n"]) * 2 + (m["s"] == "b") for m in pts)
    return (idx[-1] - idx[0] + 1) - len(set(idx))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="var/corpus/library.db")
    ap.add_argument("--out", default="data/library")
    ap.add_argument("--doc", default="docs/COVERAGE.md")
    a = ap.parse_args()
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    eds, works = load(db)
    outdir = Path(a.out)
    rows: list[dict[str, Any]] = []
    for e in sorted(eds, key=lambda x: (x["work_id"], x["language"], x["version_title"])):
        w = works.get(e["work_id"], {})
        row = {
            "work": e["work_id"],
            "edition_id": e["edition_id"],
            "version_title": e["version_title"],
            "language": e["language"],
            "license_class": e["license_class"],
            "license_raw": e["license_raw"],
            "segments": e["segment_count"],
            "verification_status": e["verification_status"],
            "classification": w.get("classification", ""),
            "categories": w.get("categories", []),
            "content_version": e["content_version"],
            "daf_gaps": daf_gaps(db, e["edition_id"], e["content_version"])
            if w.get("classification") == "talmud"
            else None,
        }
        rows.append(row)
    with (outdir / "coverage_editions.jsonl").open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")

    agg: dict[str, Any] = {
        "editions": len(rows),
        "works": len({r["work"] for r in rows}),
        "segments": sum(r["segments"] for r in rows),
        "by_license": dict(Counter(r["license_class"] for r in rows)),
        "by_language": dict(Counter(r["language"] for r in rows)),
        "by_verification": dict(Counter(r["verification_status"] for r in rows)),
        "by_classification": dict(Counter(r["classification"] for r in rows)),
    }
    seg_by_class: Counter[str] = Counter()
    seg_by_lang: Counter[str] = Counter()
    for r in rows:
        seg_by_class[r["classification"]] += r["segments"]
        seg_by_lang[r["language"]] += r["segments"]
    agg["segments_by_classification"] = dict(seg_by_class)
    agg["segments_by_language"] = dict(seg_by_lang)

    usable = [r for r in rows if r["verification_status"] != "RIGHTS_HOLD"]
    held_n = len(rows) - len(usable)
    agg["rights_hold_editions"] = held_n
    agg["usable_editions"] = len(usable)
    agg["usable_segments"] = sum(r["segments"] for r in usable)
    check: list[dict[str, Any]] = []
    for label, mode, pat in CHECKLIST:
        rx = re.compile(pat)
        hit = [
            r
            for r in usable
            if (mode == "title" and rx.search(r["work"]))
            or (mode == "cat" and r["categories"] and rx.search(r["categories"][0]))
            or (
                mode == "base"
                and rx.search("/".join(r["categories"]))
                and "Commentary" not in r["categories"]
                and " on " not in r["work"]
            )
            or (
                mode == "talmud"
                and len(r["categories"]) > 1
                and r["categories"][0] == "Talmud"
                and rx.search(r["categories"][1])
                and not re.search(r" on ", r["work"])
            )
        ]
        by_lang: dict[str, dict[str, int]] = defaultdict(lambda: {"editions": 0, "segments": 0})
        for r in hit:
            by_lang[r["language"]]["editions"] += 1
            by_lang[r["language"]]["segments"] += r["segments"]
        check.append(
            {
                "item": label,
                "works": len({r["work"] for r in hit}),
                "editions": len(hit),
                "by_language": dict(by_lang),
                "licenses": dict(Counter(r["license_class"] for r in hit)),
                "status": "NONE IN LIBRARY"
                if not hit
                else "PARTIAL-OR-UNKNOWN (not measured against canon)",
            }
        )
    agg["checklist"] = check
    gaps = [r for r in rows if r["daf_gaps"]]
    agg["talmud_daf_gap_editions"] = len(gaps)
    agg["talmud_daf_gap_examples"] = [
        {
            "work": r["work"],
            "version": r["version_title"],
            "language": r["language"],
            "missing_dapim": r["daf_gaps"],
        }
        for r in gaps[:25]
    ]
    (outdir / "coverage.json").write_text(
        json.dumps(agg, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    L = [
        "# Library coverage (measured)",
        "",
        "Generated by `scripts/coverage_report.py` from the local library DB. **Coverage is NOT claimed "
        "complete**: counts are what was ingested; completeness against a canonical index (every chapter "
        "of every work) was NOT measured except the Talmud daf-gap check below. All licences are "
        "provider-asserted; every edition is `UNVERIFIED` until a source/rabbinic check records otherwise. "
        "Per-edition detail: `data/library/coverage_editions.jsonl`.",
        "",
        f"- Rights-hold editions (ingested but NOT quotable/retrievable; see `data/library/rights_holds.json`): **{held_n:,}**; usable: **{len(usable):,}** editions, **{agg['usable_segments']:,}** segments",
        f"- Editions: **{agg['editions']:,}** over **{agg['works']:,}** works; segments: **{agg['segments']:,}**",
        f"- Segments by language: {agg['segments_by_language']}",
        f"- Editions by licence class (provider-asserted): {agg['by_license']}",
        f"- Verification status: {agg['by_verification']}",
        "",
        "## Segments by work classification",
        "",
        "| classification | editions | segments |",
        "|---|---:|---:|",
    ]
    for k, v in sorted(agg["by_classification"].items(), key=lambda kv: -kv[1]):
        L.append(f"| {k} | {v:,} | {seg_by_class[k]:,} |")
    L += [
        "",
        "## Requested categories",
        "",
        "| item | works | editions | he (ed/seg) | en (ed/seg) | licences | status |",
        "|---|---:|---:|---|---|---|---|",
    ]
    for c in check:
        he = c["by_language"].get("he", {"editions": 0, "segments": 0})
        en = c["by_language"].get("en", {"editions": 0, "segments": 0})
        L.append(
            f"| {c['item']} | {c['works']} | {c['editions']} | {he['editions']}/{he['segments']:,} | "
            f"{en['editions']}/{en['segments']:,} | {c['licenses']} | {c['status']} |"
        )
    L += [
        "",
        "## Missing-section check (only measurable one)",
        "",
        f"Talmud-style editions with a daf missing inside their own first..last range: **{len(gaps)}** "
        "(Sefaria sections that are empty are not ingested). Examples (first 25):",
        "",
    ]
    for g in agg["talmud_daf_gap_examples"]:
        L.append(f"- {g['work']} / {g['version']} ({g['language']}): {g['missing_dapim']} missing")
    L += [
        "",
        "## Not measured",
        "",
        "- Completeness against an external canonical chapter/verse index (none ingested).",
        "- Textual accuracy of any edition (no independent proofreading).",
        "- Edition licence correctness (labels come from the provider; see `docs/research/ALT_SOURCES_RESEARCH.md`).",
        "- Excluded by policy: NC, unknown, copyrighted, and CC-BY-SA editions (see `scripts/inventory_sefaria_export.py` inventory counts in PROJECT_STATE.md).",
        "",
    ]
    Path(a.doc).write_text("\n".join(L), encoding="utf-8")
    print(f"coverage: {agg['editions']} editions, {agg['segments']} segments")


if __name__ == "__main__":
    main()
