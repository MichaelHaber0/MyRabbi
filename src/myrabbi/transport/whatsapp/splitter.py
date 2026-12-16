"""Split an ALREADY-SEALED text into WhatsApp-sized parts on safe boundaries.

Invariant (tested): ``"".join(part.content for part in parts) == original_text``. The splitter
only ever *slices* the verified text; it never rewrites, trims, normalises or reorders it.
The only added characters are the fixed framing ``"(i/n)"`` line that is prepended on the wire
when ``n > 1``; it is computed from ``(i, n)`` alone and carries no content.

A cut is only allowed where ALL of the following hold:

* just after whitespace and before a non-whitespace character, so no word (RTL or LTR) is ever
  cut in half and whitespace stays with the preceding part;
* not inside a curly-quote span (U+201C ... U+201D, the project's verified-quotation marker,
  see ``OutboundAuthorizer.dialog``); an unterminated opening quote protects the rest;
* not inside a bidi embedding/isolate/override (depth must be 0);
* not inside a grapheme cluster (approximation: no cut before combining marks, variation
  selectors, ZWJ-joined or emoji-modifier sequences, tag sequences, or between the two regional
  indicators of one flag; the stdlib has no UAX #29 segmenter).

Lone surrogates (the only way a Python ``str`` can hold half of a UTF-16 pair) make the text
unsendable and are refused. If no boundary fits within the limit the split FAILS CLOSED with
``UnsplittableMessageError`` and nothing is sent: an unsplittable quotation is never cut.
Cut preference: paragraph break, line break, sentence end, any whitespace (each only if the
part is at least half full).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from itertools import accumulate

from myrabbi.transport.whatsapp.errors import UnsplittableMessageError

TEXT_LIMIT_UTF16 = 4096  # Meta public docs: text body "Maximum 4096 characters" (unit UNVERIFIED)
LQ, RQ = "\N{LEFT DOUBLE QUOTATION MARK}", "\N{RIGHT DOUBLE QUOTATION MARK}"
_BIDI_OPEN = frozenset(
    "\N{LEFT-TO-RIGHT EMBEDDING}\N{RIGHT-TO-LEFT EMBEDDING}\N{LEFT-TO-RIGHT OVERRIDE}"
    "\N{RIGHT-TO-LEFT OVERRIDE}\N{LEFT-TO-RIGHT ISOLATE}\N{RIGHT-TO-LEFT ISOLATE}"
    "\N{FIRST STRONG ISOLATE}"
)
_BIDI_CLOSE = frozenset("\N{POP DIRECTIONAL FORMATTING}\N{POP DIRECTIONAL ISOLATE}")
_PARA = re.compile(r"\n[ \t\r]*\n[ \t\r]*$")
_LINE = re.compile(r"\n[ \t\r]*$")
_SENTENCE = re.compile(
    r"[.!?\N{HEBREW PUNCTUATION SOF PASUQ}\N{IDEOGRAPHIC FULL STOP}]"
    r"[\N{RIGHT DOUBLE QUOTATION MARK})\"']*[ \t]+$"
)
_MAX_FRAME_DIGITS = 3


def utf16_len(s: str) -> int:
    """Length in UTF-16 code units (>= code points): the conservative reading of "characters"."""
    return len(s.encode("utf-16-le", "surrogatepass")) // 2


def framing(index: int, total: int) -> str:
    """Fixed numbering line. LRM-wrapped so it renders the same inside RTL text."""
    return f"\N{LEFT-TO-RIGHT MARK}({index}/{total})\N{LEFT-TO-RIGHT MARK}\n"


@dataclass(frozen=True, slots=True)
class TextPart:
    index: int  # 1-based
    total: int
    content: str  # an exact slice of the sealed text

    def wire_text(self) -> str:
        return self.content if self.total == 1 else framing(self.index, self.total) + self.content


def _splits_cluster(prev: str, ch: str, regional_run: int) -> bool:
    if unicodedata.category(ch) in ("Mn", "Me", "Mc") or ch in (
        "\N{ZERO WIDTH JOINER}",
        "\N{COMBINING ENCLOSING KEYCAP}",
    ):
        return True
    cp = ord(ch)
    if 0xFE00 <= cp <= 0xFE0F or 0x1F3FB <= cp <= 0x1F3FF or 0xE0020 <= cp <= 0xE007F:
        return True
    if prev == "\N{ZERO WIDTH JOINER}":
        return True
    return 0x1F1E6 <= cp <= 0x1F1FF and regional_run % 2 == 1


def _candidates(text: str) -> list[tuple[int, int]]:
    """``(index, kind)`` for every safe cut BEFORE ``text[index]``; kind 0 para .. 3 space."""
    out: list[tuple[int, int]] = []
    in_quote, depth, regional, seen_word = False, 0, 0, False
    prev = ""
    for i, ch in enumerate(text):
        if (
            seen_word
            and prev.isspace()
            and not ch.isspace()
            and not in_quote
            and depth == 0
            and not _splits_cluster(prev, ch, regional)
        ):
            window = text[max(0, i - 12) : i]
            kind = (
                0
                if _PARA.search(window)
                else 1
                if _LINE.search(window)
                else 2
                if _SENTENCE.search(window)
                else 3
            )
            out.append((i, kind))
        if ch == LQ:
            in_quote = True
        elif ch == RQ:
            in_quote = False
        elif ch in _BIDI_OPEN:
            depth += 1
        elif ch in _BIDI_CLOSE and depth:
            depth -= 1
        regional = regional + 1 if 0x1F1E6 <= ord(ch) <= 0x1F1FF else 0
        seen_word = seen_word or not ch.isspace()
        prev = ch
    return out


def _lone_surrogate(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return True
    return False


def _split_with_budget(text: str, budget: int) -> list[str] | None:
    units = [0, *accumulate(utf16_len(c) for c in text)]  # units[i] = utf16 length of text[:i]
    cands = _candidates(text)
    parts: list[str] = []
    offset = 0
    while units[len(text)] - units[offset] > budget:
        fits = [(c, k) for c, k in cands if c > offset and units[c] - units[offset] <= budget]
        if not fits:
            return None
        chosen = max(c for c, _ in fits)  # fallback: fullest part at any whitespace
        for kind in (0, 1, 2):
            good = [c for c, k in fits if k == kind and 2 * (units[c] - units[offset]) >= budget]
            if good:
                chosen = max(good)
                break
        parts.append(text[offset:chosen])
        offset = chosen
    parts.append(text[offset:])
    return parts


def split_sealed_text(
    text: str, *, limit: int = TEXT_LIMIT_UTF16, max_parts: int = 10
) -> tuple[TextPart, ...]:
    """Split ``text`` (taken from a seal-verified message) into numbered parts."""
    if not text.strip():
        raise UnsplittableMessageError("empty text")
    if _lone_surrogate(text):
        raise UnsplittableMessageError("text contains a lone surrogate")
    total_units = utf16_len(text)
    if total_units <= limit:
        return (TextPart(1, 1, text),)
    if total_units > limit * max_parts:  # cheap bound before any per-character scanning
        raise UnsplittableMessageError("message needs too many parts")
    for digits in range(1, _MAX_FRAME_DIGITS + 1):
        overhead = utf16_len(framing(10**digits - 1, 10**digits - 1))
        pieces = _split_with_budget(text, limit - overhead)
        if pieces is None:
            raise UnsplittableMessageError("no safe boundary within the length limit")
        if len(str(len(pieces))) <= digits:
            if len(pieces) > max_parts:
                raise UnsplittableMessageError("message needs too many parts")
            total = len(pieces)
            return tuple(TextPart(i, total, p) for i, p in enumerate(pieces, start=1))
    raise UnsplittableMessageError("message needs too many parts")
