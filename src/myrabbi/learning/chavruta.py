"""Chavruta questions built ONLY from source-text pointers.

Nothing here invents content. A question is one of three fixed shapes over a stored segment:

* SAY          "What does <ref> say?"  Not graded by us (we cannot judge an open answer): after the
               learner replies the verbatim segment is shown for self-comparison.
* CLOZE        one word of the stored text is masked; the learner's reply is compared, after the
               library's search normalisation, with that stored word. A mismatch is reported as
               "not the word in this edition", never as a religious or conceptual error.
* NEXT_SEGMENT "What follows <ref>?"  The following stored segment is then revealed.

The masked word is chosen deterministically from the text and reference (no randomness, no model).
"""

from __future__ import annotations

import hashlib
import unicodedata

from myrabbi.hebrew.normalize import search_form
from myrabbi.learning.models import BLANK, QuestionKind

MIN_WORD_LETTERS = 3
MAX_ANSWER_CHARS = 80
ROTATION: tuple[QuestionKind, ...] = (
    QuestionKind.SAY,
    QuestionKind.CLOZE,
    QuestionKind.NEXT_SEGMENT,
)


def _letters(s: str) -> int:
    return sum(1 for c in s if unicodedata.category(c).startswith("L"))


def cloze_candidates(text: str) -> tuple[int, ...]:
    """Token indexes that may be masked: one normalised word of >= 3 letters, no digits."""
    out: list[int] = []
    for i, tok in enumerate(text.split(" ")):
        sf = search_form(tok)
        if (
            sf
            and " " not in sf
            and _letters(sf) >= MIN_WORD_LETTERS
            and not any(c.isdigit() for c in sf)
        ):
            out.append(i)
    return tuple(out)


def choose_blank(ref: str, version_title: str, text: str) -> int | None:
    """Deterministic index of the word to hide, or None if the segment has no suitable word."""
    cands = cloze_candidates(text)
    if not cands:
        return None
    h = hashlib.sha256(f"{ref}\x1f{version_title}\x1f{len(cands)}".encode()).digest()
    return cands[int.from_bytes(h[:4], "big") % len(cands)]


def mask(text: str, index: int) -> str:
    toks = text.split(" ")
    if not 0 <= index < len(toks):
        raise IndexError("blank index outside the text")
    toks[index] = BLANK
    return " ".join(toks)


def expected_word(text: str, index: int) -> str:
    return search_form(text.split(" ")[index])


def grade(text: str, index: int, answer: str) -> bool:
    """True iff ``answer`` equals the hidden stored word after search normalisation."""
    if not answer or len(answer) > MAX_ANSWER_CHARS:
        return False
    got = " ".join(search_form(answer).split())
    return bool(got) and got == expected_word(text, index)
