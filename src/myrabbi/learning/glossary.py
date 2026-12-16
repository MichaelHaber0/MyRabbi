"""Term glossary backed by the curated recall lexicon (``data/lexicon/terms.json``).

The lexicon's own header says: groups are *recall* statements (spelling variants and Hebrew /
Aramaic / English renderings of one technical term); they carry no halachic or textual meaning and
are engineering-authored, NOT rabbinically reviewed. So an entry here shows only "these strings
usually denote the same term" under the fixed label ``GLOSSARY_LABEL``. It is never a definition.

``myrabbi.retrieval.lexicon`` keeps only normalised search forms (final letters folded, marks
stripped), which cannot be displayed. This module therefore has its own small loader that keeps
the original strings and matches with the same ``search_form`` normalisation.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from myrabbi.hebrew.normalize import search_form
from myrabbi.learning.models import GLOSSARY_LABEL, GlossaryItem, LearningError

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "lexicon" / "terms.json"
MAX_VARIANTS_SHOWN = 12
MAX_TERM_CHARS = 80


class GlossaryGroup(BaseModel):
    model_config = ConfigDict(frozen=True)

    group_id: str
    variants: tuple[str, ...]


def _ambiguous_latin(tok: str) -> bool:
    return len(tok) <= 2 and tok.isascii()


class Glossary:
    def __init__(self, groups: list[GlossaryGroup]) -> None:
        self._groups = tuple(groups)
        self._forms: list[frozenset[str]] = []  # full normalised variants per group
        self._singles: dict[str, list[int]] = {}
        self._phrases: list[tuple[int, tuple[str, ...]]] = []
        for i, g in enumerate(self._groups):
            forms: set[str] = set()
            for v in g.variants:
                toks = search_form(v).split()
                if not toks:
                    continue
                forms.add(" ".join(toks))
                if len(toks) == 1:
                    if not _ambiguous_latin(toks[0]):
                        self._singles.setdefault(toks[0], []).append(i)
                else:
                    self._phrases.append((i, tuple(toks)))
            self._forms.append(frozenset(forms))

    @classmethod
    def load(cls, path: Path = DEFAULT_PATH) -> Glossary:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            groups = [
                GlossaryGroup(
                    group_id=str(g["id"]),
                    variants=tuple(
                        dict.fromkeys(str(t).strip() for t in g["terms"] if str(t).strip())
                    ),
                )
                for g in raw["groups"]
            ]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise LearningError("glossary data unreadable") from exc
        return cls([g for g in groups if g.variants])

    def __len__(self) -> int:
        return len(self._groups)

    def lookup(self, term: str) -> tuple[GlossaryGroup, ...]:
        """Every group having ``term`` as a whole variant. If several do, ALL are returned
        (the glossary never picks one)."""
        if len(term) > MAX_TERM_CHARS:
            return ()
        form = " ".join(search_form(term).split())
        if not form or _ambiguous_latin(form):
            return ()
        return tuple(g for g, forms in zip(self._groups, self._forms, strict=True) if form in forms)

    def terms_in(self, text: str, *, limit: int = 6) -> tuple[GlossaryGroup, ...]:
        """Groups whose variant occurs in ``text`` (file order; at most ``limit``)."""
        toks = search_form(text).split()
        hit: dict[int, None] = {}
        for t in toks:
            for i in self._singles.get(t, ()):
                hit[i] = None
        for i, phrase in self._phrases:
            n = len(phrase)
            if i not in hit and any(tuple(toks[p : p + n]) == phrase for p in range(len(toks))):
                hit[i] = None
        return tuple(self._groups[i] for i in sorted(hit))[:limit]


def to_item(group: GlossaryGroup, *, refs: tuple[str, ...] = ()) -> GlossaryItem:
    return GlossaryItem(
        group_id=group.group_id,
        variants=group.variants[:MAX_VARIANTS_SHOWN],
        label=GLOSSARY_LABEL,
        refs=refs,
    )
