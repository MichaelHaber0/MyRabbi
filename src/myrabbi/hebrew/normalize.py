"""Hebrew/Aramaic/English text normalisation for SEARCH. Never used for quotation.

Principles (Phase 1, section 6):
* The stored original is never modified. Everything here produces a *separate search
  representation*.
* A user typing unpointed text must find pointed text, so niqqud, cantillation, meteg,
  sof-pasuq, maqaf and invisible/bidi controls are removed on both sides.
* Final letters are folded (ך->כ ...) because many sources and typists differ.
* Geresh/gershayim/ASCII quotes used as abbreviation marks are removed, so רש"י, רש״י
  and רשי all meet. This conflates a few distinct words; that is acceptable for *recall*
  (search) and is exactly why search results are never treated as verification.
"""

from __future__ import annotations

import re
import unicodedata

NIQQUD = {*range(0x05B0, 0x05BE), 0x05BF, 0x05C1, 0x05C2, 0x05C4, 0x05C5, 0x05C7}
CANTILLATION = set(range(0x0591, 0x05B0))
_STRIP = {chr(c) for c in NIQQUD | CANTILLATION}
_STRIP |= {"׃"}  # sof pasuq
_INVISIBLE = {
    *map(chr, range(0x200B, 0x2010)),  # zero-width + LRM/RLM
    *map(chr, range(0x202A, 0x202F)),  # bidi embedding/override
    *map(chr, range(0x2066, 0x206A)),  # bidi isolates
    "﻿",
    "­",
    "؜",
    "⁠",
}
_FINALS = str.maketrans("ךםןףץ", "כמנפצ")
_ABBREV_MARKS = re.compile(r"[׳״\"'`´’‘״׳]")
_NONWORD = re.compile(r"[^\w\s]", re.UNICODE)
_WS = re.compile(r"\s+")
_HTML = re.compile(r"<[^>]+>")


def is_hebrew_letter(ch: str) -> bool:
    return "א" <= ch <= "ת"


def strip_marks(text: str) -> str:
    """Remove points, cantillation, sof-pasuq; maqaf -> space; drop invisible controls."""
    text = unicodedata.normalize("NFKC", text)  # presentation forms (FB1D..) -> letters
    out = []
    for ch in text:
        if ch in _STRIP or ch in _INVISIBLE:
            continue
        out.append(" " if ch == "־" else ch)
    return "".join(out)


def search_form(text: str) -> str:
    """The canonical *search* representation of Hebrew/Aramaic/English/mixed text."""
    text = _HTML.sub(" ", text)
    text = strip_marks(text)
    text = _ABBREV_MARKS.sub("", text)
    # Latin: casefold and drop diacritics (e.g. "Rashí" -> "rashi"); leave Hebrew untouched
    decomposed = unicodedata.normalize("NFD", text)
    kept = []
    for ch in decomposed:
        if unicodedata.category(ch) == "Mn":
            continue
        kept.append(ch)
    text = unicodedata.normalize("NFC", "".join(kept)).casefold().translate(_FINALS)
    text = _NONWORD.sub(" ", text)
    return _WS.sub(" ", text).strip()


def tokens(text: str) -> list[str]:
    return search_form(text).split()


def has_hebrew(text: str) -> bool:
    return any(is_hebrew_letter(c) for c in text)


def suspicious_formatting(text: str) -> list[str]:
    """Names of invisible/bidi/format characters present (for flagging, not stripping)."""
    return sorted({f"U+{ord(c):04X}" for c in text if unicodedata.category(c) == "Cf"})
