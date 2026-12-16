"""Query-side lexical resources derived from the existing FTS index (no re-indexing).

``build_lexdb`` reads the library DB **read-only** and writes a small side database under
``var/lex/`` (git-ignored, regenerable):

* ``vocab``   every indexed term and its document frequency (from ``fts5vocab``);
* ``tkey``    transliteration skeleton keys of Hebrew and Latin terms (see ``translit``);
* ``scopes``  one row per visible edition: contiguous ``rowid`` range, work id, language and a
  coarse scope group, so hits can be filtered/routed without joining JSON ``editions`` rows.

Nothing here is evidence: it is a recall aid. A term being "in the vocabulary" says nothing about
what it means or whether any text containing it is authoritative.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from myrabbi.retrieval.translit import hebrew_keys, latin_keys

_DDL = """
CREATE TABLE vocab (term TEXT PRIMARY KEY, doc INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE tkey (key TEXT NOT NULL, term TEXT NOT NULL, doc INTEGER NOT NULL,
  script TEXT NOT NULL, PRIMARY KEY (key, term)) WITHOUT ROWID;
CREATE TABLE scopes (lo INTEGER PRIMARY KEY, hi INTEGER NOT NULL, edition_id TEXT NOT NULL,
  work_id TEXT NOT NULL, language TEXT NOT NULL, classification TEXT NOT NULL,
  is_commentary INTEGER NOT NULL, grp TEXT NOT NULL, version_title TEXT NOT NULL);
CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
"""

_ON = re.compile(r"^(?P<author>.+?) on (?P<base>.+)$")
_HE = re.compile("[א-ת]")
_LAT = re.compile("^[a-z]+$")
BUILD_VERSION = 1


def scope_group(work_id: str, classification: str, language: str, categories: list[str]) -> str:
    """Coarse scope of an edition: ``<kind>:<lang>``, derived from metadata only."""
    commentary = bool(_ON.match(work_id)) or classification == "commentary"
    if classification in {"written-torah", "nevi'im-ketuvim"}:
        base = "tanakh-comm" if commentary else "tanakh"
        if "Targum" in categories:
            base = "targum"
    elif classification == "mishnah-tosefta":
        base = "mishnah-comm" if commentary else "mishnah"
    elif classification == "talmud":
        base = "talmud-comm" if commentary else "talmud"
    elif classification == "commentary":
        base = "halacha-comm" if "Mishneh Torah" in work_id else "comm-other"
    elif classification == "halachic-code":
        base = "halacha"
    else:
        base = classification
    return f"{base}:{language}"


def _vocab_rows(db: sqlite3.Connection) -> Iterable[tuple[str, int]]:
    db.execute("DROP TABLE IF EXISTS temp.fv")
    db.execute("CREATE VIRTUAL TABLE temp.fv USING fts5vocab(main, fts, 'row')")
    yield from db.execute("SELECT term, doc FROM temp.fv")


def build_lexdb(library_db: Path, out: Path) -> dict[str, int]:
    """(Re)build the side database. The library DB is opened read-only/immutable."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    src = sqlite3.connect(f"file:{library_db}?mode=ro&immutable=1", uri=True)
    dst = sqlite3.connect(tmp)
    dst.executescript(_DDL)

    works: dict[str, tuple[str, list[str]]] = {}
    for (body,) in src.execute(
        "SELECT body FROM works w WHERE record_version="
        "(SELECT MAX(record_version) FROM works WHERE work_id=w.work_id)"
    ):
        w = json.loads(body)
        works[w["work_id"]] = (w.get("classification", "other"), list(w.get("categories", [])))

    ranges = {
        (r[0], r[1]): (r[2], r[3], r[4])
        for r in src.execute(
            "SELECT edition_id, edition_version, min(rowid), max(rowid), count(*) FROM segments "
            "GROUP BY edition_id, edition_version"
        )
    }
    n_scopes = 0
    for (body,) in src.execute(
        "SELECT body FROM editions e WHERE record_version="
        "(SELECT MAX(record_version) FROM editions WHERE edition_id=e.edition_id)"
    ):
        ed = json.loads(body)
        if ed.get("verification_status") == "RIGHTS_HOLD":
            continue
        rng = ranges.get((ed["edition_id"], ed["content_version"]))
        if rng is None or rng[1] - rng[0] + 1 != rng[2]:
            continue  # absent or non-contiguous: excluded (fail closed)
        cls, cats = works.get(ed["work_id"], ("other", []))
        grp = scope_group(ed["work_id"], cls, ed["language"], cats)
        dst.execute(
            "INSERT INTO scopes VALUES (?,?,?,?,?,?,?,?,?)",
            (
                rng[0],
                rng[1],
                ed["edition_id"],
                ed["work_id"],
                ed["language"],
                cls,
                int(bool(_ON.match(ed["work_id"]))),
                grp,
                ed["version_title"],
            ),
        )
        n_scopes += 1

    n_vocab = n_keys = 0
    batch_v: list[tuple[str, int]] = []
    batch_k: list[tuple[str, str, int, str]] = []
    for term, doc in _vocab_rows(src):
        batch_v.append((term, doc))
        n_vocab += 1
        if doc >= 2 and len(term) >= 3:
            if _HE.search(term):
                keys, script = hebrew_keys(term), "H"
            elif _LAT.match(term):
                keys, script = latin_keys(term), "L"
            else:
                keys, script = set(), ""
            for k in keys:
                batch_k.append((k, term, doc, script))
                n_keys += 1
        if len(batch_v) >= 100_000:
            dst.executemany("INSERT OR IGNORE INTO vocab VALUES (?,?)", batch_v)
            dst.executemany("INSERT OR IGNORE INTO tkey VALUES (?,?,?,?)", batch_k)
            batch_v, batch_k = [], []
    dst.executemany("INSERT OR IGNORE INTO vocab VALUES (?,?)", batch_v)
    dst.executemany("INSERT OR IGNORE INTO tkey VALUES (?,?,?,?)", batch_k)
    dst.execute("INSERT INTO meta VALUES ('build_version', ?)", (str(BUILD_VERSION),))
    dst.execute("CREATE INDEX ix_tkey_term ON tkey(term)")
    dst.commit()
    dst.close()
    src.close()
    tmp.replace(out)
    return {"vocab": n_vocab, "tkeys": n_keys, "scopes": n_scopes}


@dataclass(frozen=True)
class Scope:
    lo: int
    hi: int
    edition_id: str
    work_id: str
    language: str
    classification: str
    is_commentary: bool
    grp: str
    version_title: str


class LexDB:
    """Read-only handle on the side database."""

    def __init__(self, path: Path) -> None:
        self._db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
        self._scopes: list[Scope] = [
            Scope(r[0], r[1], r[2], r[3], r[4], r[5], bool(r[6]), r[7], r[8])
            for r in self._db.execute(
                "SELECT lo,hi,edition_id,work_id,language,classification,is_commentary,grp,"
                "version_title FROM scopes ORDER BY lo"
            )
        ]
        self._los = [s.lo for s in self._scopes]

    def close(self) -> None:
        self._db.close()

    # ---- vocabulary ----------------------------------------------------------------------

    def df(self, terms: Iterable[str]) -> dict[str, int]:
        """Document frequency of each term that occurs in the index (absent terms omitted)."""
        out: dict[str, int] = {}
        ts = list(dict.fromkeys(terms))
        for i in range(0, len(ts), 500):
            chunk = ts[i : i + 500]
            q = ",".join("?" * len(chunk))
            sql = f"SELECT term, doc FROM vocab WHERE term IN ({q})"  # noqa: S608 - '?' only
            for term, doc in self._db.execute(sql, chunk):
                out[term] = doc
        return out

    def by_key(self, keys: Iterable[str], script: str, limit: int) -> list[tuple[str, int]]:
        """Terms of ``script`` ('H' Hebrew / 'L' Latin) sharing any skeleton key, best df first."""
        ks = list(dict.fromkeys(keys))
        if not ks:
            return []
        q = ",".join("?" * len(ks))
        sql = (  # only '?' placeholders are interpolated
            f"SELECT term, MAX(doc) AS d FROM tkey WHERE key IN ({q}) AND script=? "  # noqa: S608
            "GROUP BY term ORDER BY d DESC LIMIT ?"
        )
        rows = self._db.execute(sql, [*ks, script, limit]).fetchall()
        return [(r[0], r[1]) for r in rows]

    def total_docs(self) -> int:
        return int(self._scopes[-1].hi) if self._scopes else 0

    # ---- scopes --------------------------------------------------------------------------

    def scope_of(self, rowid: int) -> Scope | None:
        import bisect

        i = bisect.bisect_right(self._los, rowid) - 1
        if i < 0:
            return None
        s = self._scopes[i]
        return s if s.lo <= rowid <= s.hi else None

    def scopes(self) -> list[Scope]:
        return self._scopes

    def groups(self) -> dict[str, list[Scope]]:
        out: dict[str, list[Scope]] = {}
        for s in self._scopes:
            out.setdefault(s.grp, []).append(s)
        return out
