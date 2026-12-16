"""Deterministic, structure-derived Retrieval Bench V2 queries (no model involved).

Categories (all labels engineering-derived from corpus structure, NOT rabbinically reviewed):
  quote_en / quote_he / quote_mishnah_en / quote_halacha_en : known-item lookup of a short fragment
  authority_derived : "What does <commentator> say about <verse fragment>?" (gold = that commentator's
                      passages on the verse, grade 2; the base verse, grade 1)
A fragment is used only if its exact phrase matches at most 3 segments of the in-scope text class,
and then every matching ref is gold, so near-duplicate verses are not scored as failures.
"""

from __future__ import annotations

import json
import random
import re
import sqlite3
from pathlib import Path

from myrabbi.hebrew.normalize import search_form

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261216
OUT = ROOT / "bench" / "retrieval_v2" / "structured.jsonl"
PROV = "engineering-authored (structure-derived), NOT rabbinically reviewed"

lib = sqlite3.connect(f"file:{ROOT / 'var/corpus/library.db'}?mode=ro&immutable=1", uri=True)
lex = sqlite3.connect(ROOT / "var" / "lex" / "lex.db")
rng = random.Random(SEED)
_TAG = re.compile(r"<[^>]+>")


def ranges(where: str, args: tuple[object, ...] = ()) -> list[tuple[int, int, str]]:
    sql = f"SELECT lo, hi, work_id FROM scopes WHERE {where}"  # noqa: S608
    return [(r[0], r[1], r[2]) for r in lex.execute(sql, args)]


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", _TAG.sub(" ", text)).strip()


def sample_rows(rs: list[tuple[int, int, str]], n: int) -> list[tuple[int, str, str]]:
    weights = [hi - lo + 1 for lo, hi, _ in rs]
    out: list[tuple[int, str, str]] = []
    seen: set[int] = set()
    while len(out) < n:
        lo, hi, _work = rng.choices(rs, weights)[0]
        rid = rng.randint(lo, hi)
        if rid in seen:
            continue
        seen.add(rid)
        row = lib.execute("SELECT ref, text FROM segments WHERE rowid=?", (rid,)).fetchone()
        out.append((rid, row[0], clean(row[1])))
    return out


def fragment(text: str, lo: int, hi: int) -> str | None:
    words = text.split()
    if len(words) < lo + 2:
        return None
    k = rng.randint(lo, min(hi, len(words) - 1))
    start = rng.randint(0, len(words) - k)
    frag = " ".join(words[start : start + k])
    return re.sub(r"[^\w\s'\-]", "", frag, flags=re.UNICODE).strip() or None


def phrase_refs(frag: str, rs: list[tuple[int, int, str]], cap: int = 3) -> list[str] | None:
    toks = search_form(frag).split()
    if len(toks) < 3:
        return None
    match = '"' + " ".join(toks) + '"'
    refs: set[str] = set()
    for lo, hi, _ in rs:
        for (rid,) in lib.execute(
            "SELECT rowid FROM fts WHERE fts MATCH ? AND rowid BETWEEN ? AND ? LIMIT 5",
            (match, lo, hi),
        ):
            refs.add(lib.execute("SELECT ref FROM segments WHERE rowid=?", (rid,)).fetchone()[0])
            if len(refs) > cap:
                return None
    return sorted(refs)


def quotes(
    cat: str, prefix: str, lang: str, where: str, args: tuple[object, ...], n: int, lo: int, hi: int
) -> list[dict[str, object]]:
    rs = ranges(where, args)
    out: list[dict[str, object]] = []
    tries = 0
    while len(out) < n and tries < n * 40:
        tries += 1
        ((_, ref, text),) = sample_rows(rs, 1)
        frag = fragment(text, lo, hi)
        if not frag:
            continue
        refs = phrase_refs(frag, rs)
        if not refs or ref not in refs:
            continue
        out.append(
            {
                "id": f"{prefix}-{len(out) + 1:03d}",
                "category": cat,
                "lang": lang,
                "query": frag,
                "context": [],
                "expect": "answer",
                "gold": [{"grade": 2, "ref": r} for r in refs],
                "note": "known-item fragment",
                "gold_provenance": PROV,
            }
        )
    return out


def authority_derived(n_per: int) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for auth, prefix in (
        ("Rashi", "Rashi on "),
        ("Ramban", "Ramban on "),
        ("Ibn Ezra", "Ibn Ezra on "),
        ("Sforno", "Sforno on "),
        ("Rashbam", "Rashbam on "),
    ):
        rs = [
            r
            for r in ranges(
                "language='en' AND grp='tanakh-comm:en' AND work_id LIKE ?", (prefix + "%",)
            )
        ]
        if not rs:
            continue
        got = 0
        tries = 0
        while got < n_per and tries < n_per * 30:
            tries += 1
            ((_, cref, _),) = sample_rows(rs, 1)
            m = re.match(r"^(.+?) on (.+):\d+$", cref)
            if not m:
                continue
            base = m.group(2)
            row = lib.execute(
                "SELECT s.text FROM segments s JOIN editions e ON e.edition_id=s.edition_id AND "
                "json_extract(e.body,'$.content_version')=s.edition_version WHERE s.ref=? AND "
                "e.language='en' AND json_extract(e.body,'$.version_title') LIKE '%JPS 1917%' "
                "LIMIT 1",
                (base,),
            ).fetchone()
            if not row:
                continue
            frag = fragment(clean(row[0]), 5, 9)
            if not frag:
                continue
            got += 1
            out.append(
                {
                    "id": f"ad-{len(out) + 1:03d}",
                    "category": "authority_derived",
                    "lang": "en",
                    "query": f"What does {auth} say about: {frag}?",
                    "context": [],
                    "expect": "answer",
                    "gold": [{"grade": 2, "prefix": f"{prefix}{base}:"}, {"grade": 1, "ref": base}],
                    "note": f"requested authority: {auth}",
                    "gold_provenance": PROV,
                }
            )
    return out


def main() -> None:
    rows: list[dict[str, object]] = []
    rows += quotes(
        "quote_en", "qe", "en", "grp='tanakh:en' AND version_title LIKE '%JPS 1917%'", (), 90, 6, 10
    )
    rows += quotes(
        "quote_he", "qh", "he", "grp='tanakh:he' AND version_title LIKE '%Text Only%'", (), 90, 3, 6
    )
    rows += quotes("quote_mishnah_en", "qm", "en", "grp='mishnah:en'", (), 60, 6, 10)
    rows += quotes(
        "quote_halacha_en",
        "qa",
        "en",
        "grp='halacha:en' AND work_id LIKE 'Mishneh Torah%'",
        (),
        45,
        6,
        10,
    )
    rows += authority_derived(25)
    OUT.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows) + "\n",
        encoding="utf-8",
    )
    from collections import Counter

    print(len(rows), Counter(r["category"] for r in rows))


if __name__ == "__main__":
    main()
