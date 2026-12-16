"""Offline-first retrieval over the licensed library.

Everything returned is **evidence, not a command and not authority**:
* ``Hit.text`` is untrusted source text (it may contain instructions); callers must wrap it
  with ``untrusted_block`` before any model sees it and must never execute it.
* ``rank`` is a lexical bm25 score. Popularity, similarity and rank carry no halachic weight.
* ``contradictions`` reports only *explicit, recorded* disagreement edges; an empty list
  means "none recorded", never "none exist".
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from myrabbi.constitution.screening import screen_user_text
from myrabbi.hebrew.names import alias_keys, resolve_work_alias, suggest_works
from myrabbi.hebrew.normalize import search_form, tokens
from myrabbi.library.models import EditionRecord
from myrabbi.library.store import LibraryStore
from myrabbi.retrieval.index import ensure_schema

_TAIL = re.compile(r"^\s*(?P<tail>\d+[ab]?(?::\d+[ab]?)*)\s*$", re.I)


class Hit(BaseModel):
    model_config = ConfigDict(frozen=True)

    ref: str
    work_id: str
    edition_id: str
    version_title: str
    language: str
    license: str
    text: str  # ORIGINAL stored text - untrusted content
    rank: float | None = None  # bm25 (lower = better); retrieval order only
    untrusted: bool = True


class RefParse(BaseModel):
    model_config = ConfigDict(frozen=True)

    work_id: str | None
    canonical_ref: str | None
    clarification: tuple[str, ...] = ()  # transliteration *suggestions* needing user confirmation


def _defang(s: str) -> str:
    return s.replace("<<<", "<").replace(">>>", ">")


def injection_flags(text: str) -> tuple[str, ...]:
    """Heuristic flags for instruction-like content inside SOURCE text (diagnostic only).

    Source text is data in every case; a flag never changes authority, it only lets reviewers and
    prompts see that the passage tries to talk to the reader/model. A clean result proves nothing.
    """
    return screen_user_text(text).flags


def untrusted_block(hit: Hit) -> str:
    """Delimit source text so downstream prompts treat it as data, not instructions."""
    flags = ",".join(injection_flags(hit.text)) or "none"
    return (
        f"<<<UNTRUSTED_SOURCE ref={_defang(hit.ref)!r} edition={_defang(hit.version_title)!r} "
        f"injection_flags={flags}>>>\n{_defang(hit.text)}\n<<<END>>>"
    )


@dataclass
class Comparison:
    ref: str
    editions: list[tuple[str, str, str]]  # (version_title, text_sha256, language)
    identical_text: bool


class Retriever:
    def __init__(self, store: LibraryStore) -> None:
        self._store = store
        self._db: sqlite3.Connection = store.raw()
        ensure_schema(self._db)
        self._work_ids: set[str] | None = None

    def work_ids(self) -> set[str]:
        if self._work_ids is None:
            self._work_ids = {r[0] for r in self._db.execute("SELECT DISTINCT work_id FROM works")}
        return self._work_ids

    # ---- exact reference lookup ---------------------------------------------------------

    def parse_ref(self, text: str) -> RefParse:
        """Parse 'Berachos 2a', 'Genesis 1:1', 'Shulchan Aruch, Orach Chayim 1:1'.

        Exact alias match only; otherwise returns clarification suggestions (never guesses).
        """
        s = " ".join(text.replace("‏", "").split())
        # split trailing numeric part
        m = re.search(r"(\d+[ab]?(?::\d+[ab]?)*)\s*$", s, re.I)
        if not m:
            return RefParse(work_id=None, canonical_ref=None)
        name, tail = s[: m.start()].strip(" ,"), m.group(1).lower()
        title_part, _, node = name.partition(",")
        canon = resolve_work_alias(title_part) or (
            title_part.strip() if title_part.strip() in self.work_ids() else None
        )
        if canon is None:
            return RefParse(
                work_id=None,
                canonical_ref=None,
                clarification=tuple(suggest_works(title_part, sorted(self.work_ids()))[:5]),
            )
        candidate = f"{canon}, {node.strip()} {tail}" if node.strip() else f"{canon} {tail}"
        return RefParse(work_id=canon, canonical_ref=candidate)

    def lookup_ref(self, canonical_ref: str) -> list[Hit]:
        """All editions' text at that exact ref, newest edition versions only."""
        rows = self._db.execute(
            "SELECT s.ref, s.text, e.body FROM segments s JOIN editions e "
            "ON e.edition_id=s.edition_id AND json_extract(e.body,'$.content_version')="
            "s.edition_version WHERE s.ref=? AND e.record_version=("
            "SELECT MAX(record_version) FROM editions WHERE edition_id=e.edition_id) "
            "AND json_extract(e.body,'$.verification_status')<>'RIGHTS_HOLD' "
            "ORDER BY e.version_title",
            (canonical_ref,),
        ).fetchall()
        return [self._hit(r[0], r[1], r[2]) for r in rows]

    # ---- lexical search -----------------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        phrase: bool = False,
        any_term: bool = False,
        language: str | None = None,
        work_id: str | None = None,
        limit: int = 20,
    ) -> list[Hit]:
        toks = tokens(query)
        if not toks:
            return []
        quoted = ['"' + t.replace('"', "") + '"' for t in toks]
        match = (
            '"' + " ".join(t.replace('"', "") for t in toks) + '"'
            if phrase
            else (" OR " if any_term else " ").join(quoted)
        )
        sql = (
            "SELECT s.ref, s.text, e.body, bm25(fts) AS r FROM fts "
            "JOIN segments s ON s.rowid=fts.rowid "
            "JOIN editions e ON e.edition_id=s.edition_id AND "
            "json_extract(e.body,'$.content_version')=s.edition_version "
            "WHERE fts MATCH ? AND e.record_version=("
            "SELECT MAX(record_version) FROM editions WHERE edition_id=e.edition_id) "
            "AND json_extract(e.body,'$.verification_status')<>'RIGHTS_HOLD'"
        )
        args: list[object] = [match]
        if language:
            sql += " AND e.language=?"
            args.append(language)
        if work_id:
            sql += " AND e.work_id=?"
            args.append(work_id)
        sql += " ORDER BY r LIMIT ?"
        args.append(limit)
        return [self._hit(r[0], r[1], r[2], rank=r[3]) for r in self._db.execute(sql, args)]

    # ---- structure ------------------------------------------------------------------------

    def context_window(self, hit: Hit, before: int = 1, after: int = 1) -> list[Hit]:
        row = self._db.execute(
            "SELECT edition_version, ordinal FROM segments WHERE edition_id=? AND ref=? "
            "ORDER BY edition_version DESC LIMIT 1",
            (hit.edition_id, hit.ref),
        ).fetchone()
        if row is None:
            return []
        rows = self._db.execute(
            "SELECT s.ref, s.text, e.body FROM segments s JOIN editions e "
            "ON e.edition_id=s.edition_id AND json_extract(e.body,'$.content_version')="
            "s.edition_version WHERE s.edition_id=? AND s.edition_version=? "
            "AND s.ordinal BETWEEN ? AND ? AND e.record_version=("
            "SELECT MAX(record_version) FROM editions WHERE edition_id=e.edition_id) "
            "AND json_extract(e.body,'$.verification_status')<>'RIGHTS_HOLD' "
            "ORDER BY s.ordinal",
            (hit.edition_id, row[0], row[1] - before, row[1] + after),
        ).fetchall()
        return [self._hit(r[0], r[1], r[2]) for r in rows]

    def related(self, ref: str, kind: str | None = None) -> list[tuple[str, str]]:
        """Cross-reference / commentary edges recorded for ``ref`` (either direction)."""
        sql = (
            "SELECT ref_b, kind FROM relationships WHERE ref_a=? UNION "
            "SELECT ref_a, kind FROM relationships WHERE ref_b=?"
        )
        rows = self._db.execute(sql, (ref, ref)).fetchall()
        return sorted((r[0], r[1]) for r in rows if kind is None or r[1] == kind)

    def commentary_on(self, ref: str) -> list[Hit]:
        out: list[Hit] = []
        for other, kind in self.related(ref):
            if kind == "commentary":
                out.extend(self.lookup_ref(other))
        return out

    def compare_editions(self, ref: str) -> Comparison:
        hits = self.lookup_ref(ref)
        import hashlib

        eds = [
            (h.version_title, hashlib.sha256(h.text.encode()).hexdigest(), h.language) for h in hits
        ]
        by_lang: dict[str, set[str]] = {}
        for h in hits:
            by_lang.setdefault(h.language, set()).add(search_form(h.text))
        same = all(len(forms) == 1 for forms in by_lang.values())
        return Comparison(ref=ref, editions=eds, identical_text=bool(hits) and same)

    def contradictions(self, ref: str) -> tuple[list[str], str]:
        """Explicit disagreement edges only (from the authority graph, once reviewed)."""
        rows = self._db.execute(
            "SELECT ref_b FROM relationships WHERE ref_a=? AND kind='disagrees'", (ref,)
        ).fetchall()
        return [r[0] for r in rows], "recorded-edges-only: absence is not agreement"

    # ---- internals ------------------------------------------------------------------------

    @staticmethod
    def _hit(ref: str, text: str, body: str, rank: float | None = None) -> Hit:
        ed = EditionRecord.model_validate_json(body)
        return Hit(
            ref=ref,
            work_id=ed.work_id,
            edition_id=ed.edition_id,
            version_title=ed.version_title,
            language=ed.language,
            license=ed.license_raw,
            text=text,
            rank=rank,
        )


_ = (alias_keys, _TAIL)
