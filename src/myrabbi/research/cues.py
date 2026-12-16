"""Cue phrases (stage 12 and the stage-13 contradiction pass).

* Exception/condition cues are POINTERS for a human reviewer. A cue match says "this wording
  often introduces an exception or condition"; it never says the text states one, never says what
  it applies to, and never changes a release category.
* Opposite-polarity and alternative-opinion cues only steer a second RECALL pass. Whatever that
  pass retrieves is labelled as found-by-cue; it is not evidence that a disagreement exists.

Matching runs on a view of the text with niqqud/cantillation/invisible controls removed, and
offsets are mapped back to the stored original string. The cue tables are engineering-authored
and UNVERIFIED (not rabbinically reviewed); they are recall aids.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from myrabbi.hebrew.normalize import CANTILLATION, NIQQUD, search_form


@dataclass(frozen=True, slots=True)
class CueMatch:
    cue_id: str
    kind: str  # 'exception' | 'condition' | 'qualification'
    start: int
    end: int


_CUE_SPECS: tuple[tuple[str, str, str], ...] = (
    ("unless", "exception", r"\bunless\b"),
    ("except", "exception", r"\bexcept(?:ing)?\b"),
    ("provided-that", "condition", r"\bprovided that\b|\bon condition that\b"),
    ("only-if", "condition", r"\bonly (?:if|when)\b"),
    ("if-not", "condition", r"\bif not\b"),
    ("in-case", "condition", r"\bin case\b|\bin the event that\b"),
    ("but-if", "qualification", r"\bbut if\b|\bhowever\b|\bnevertheless\b"),
    ("he-unless", "exception", r"אלא אם"),
    ("he-except", "exception", r"(?<![א-ת])חוץ מ"),
    ("he-condition", "condition", r"בתנאי ש|ובלבד ש|על מנת ש"),
    ("he-but-if", "qualification", r"אבל אם"),
    ("he-excluding", "exception", r"(?<![א-ת])פרט ל"),
    ("he-if-not", "condition", r"אם לא"),
)
_CUES: tuple[tuple[str, str, re.Pattern[str]], ...] = tuple(
    (cid, kind, re.compile(rx, re.IGNORECASE)) for cid, kind, rx in _CUE_SPECS
)


def _view(text: str) -> tuple[str, list[int]]:
    """Text without points/cantillation/invisible controls, plus index map back to ``text``."""
    out: list[str] = []
    idx: list[int] = []
    for i, ch in enumerate(text):
        o = ord(ch)
        if o in NIQQUD or o in CANTILLATION or unicodedata.category(ch) == "Cf":
            continue
        out.append(" " if ch == "־" else ch)
        idx.append(i)
    return "".join(out), idx


def scan_cues(text: str, max_matches: int = 8) -> list[CueMatch]:
    """Cue matches in ``text`` ordered by position; offsets index ``text`` exactly."""
    view, idx = _view(text)
    found: list[CueMatch] = []
    for cid, kind, rx in _CUES:
        for m in rx.finditer(view):
            start = idx[m.start()]
            end = idx[m.end() - 1] + 1
            found.append(CueMatch(cid, kind, start, end))
    found.sort(key=lambda c: (c.start, c.end, c.cue_id))
    return found[:max_matches]


# ---- contradiction-pass cues ------------------------------------------------------------------

_OPPOSITE_PAIRS: tuple[tuple[str, str], ...] = (
    ("permitted", "forbidden"),
    ("allowed", "prohibited"),
    ("mutar", "assur"),
    ("kosher", "treif"),
    ("obligated", "exempt"),
    ("מותר", "אסור"),
    ("חייב", "פטור"),
    ("כשר", "פסול"),
)
OPPOSITES: dict[str, str] = {}
for _a, _b in _OPPOSITE_PAIRS:
    OPPOSITES[search_form(_a)] = search_form(_b)
    OPPOSITES[search_form(_b)] = search_form(_a)

ALT_OPINION_CUES_EN: tuple[tuple[str, ...], ...] = (("disagree", "dispute"), ("others", "hold"))
ALT_OPINION_CUES_HE: tuple[tuple[str, ...], ...] = (
    (search_form("חולק"),),
    (search_form("ויש"), search_form("אומרים")),
)


def opposite_of(token: str) -> str | None:
    return OPPOSITES.get(token)
