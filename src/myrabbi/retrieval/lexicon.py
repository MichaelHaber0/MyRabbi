"""Curated terminology groups (spelling variants, EN/HE/Aramaic renderings, abbreviations).

A group is a *recall* statement ("these strings usually denote the same thing in a query"); it is
neither a definition nor an authority claim. The data file records that it is engineering-authored
and not rabbinically reviewed. Latin triggers of one or two letters are ignored (too ambiguous).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from myrabbi.hebrew.normalize import search_form

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "lexicon" / "terms.json"


@dataclass(frozen=True)
class TermGroup:
    group_id: str
    singles: frozenset[str]  # one-token members (normalised)
    phrases: tuple[tuple[str, ...], ...]  # multi-token members (normalised tokens)

    def all_tokens(self) -> frozenset[str]:
        toks = set(self.singles)
        for p in self.phrases:
            toks.update(p)
        return frozenset(toks)


class Lexicon:
    def __init__(self, groups: list[TermGroup]) -> None:
        self.groups = groups
        self._by_single: dict[str, list[int]] = {}
        self._phrase_index: dict[str, list[tuple[int, tuple[str, ...]]]] = {}
        for i, g in enumerate(groups):
            for s in g.singles:
                self._by_single.setdefault(s, []).append(i)
            for p in g.phrases:
                self._phrase_index.setdefault(p[0], []).append((i, p))

    def match(self, tokens: list[str]) -> list[TermGroup]:
        """Groups triggered by any single token or contiguous phrase of ``tokens``."""
        hit: dict[int, None] = {}
        for t in tokens:
            for i in self._by_single.get(t, ()):
                hit[i] = None
        for pos, t in enumerate(tokens):
            for i, p in self._phrase_index.get(t, ()):
                if tuple(tokens[pos : pos + len(p)]) == p:
                    hit[i] = None
        return [self.groups[i] for i in hit]


def _is_ambiguous_latin(tok: str) -> bool:
    return len(tok) <= 2 and tok.isascii()


def load_lexicon(path: Path = DEFAULT_PATH) -> Lexicon:
    raw = json.loads(path.read_text(encoding="utf-8"))
    groups: list[TermGroup] = []
    for g in raw["groups"]:
        singles: set[str] = set()
        phrases: list[tuple[str, ...]] = []
        for term in g["terms"]:
            toks = search_form(term).split()
            if not toks:
                continue
            if len(toks) == 1:
                if not _is_ambiguous_latin(toks[0]):
                    singles.add(toks[0])
            else:
                phrases.append(tuple(toks))
        if singles or phrases:
            groups.append(TermGroup(g["id"], frozenset(singles), tuple(dict.fromkeys(phrases))))
    return Lexicon(groups)


@lru_cache(maxsize=1)
def default_lexicon() -> Lexicon:
    return load_lexicon()
