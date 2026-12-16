"""Final quotation rendering from verified original-text offsets.

A quotation is rendered ONLY by ``render_quote(segment, start, end)``: the slice of the
*stored original* text, after checks that the offsets sit on grapheme boundaries (never
splitting a letter from its niqqud/cantillation) and that the slice contains no invisible
or bidi formatting characters. The slice hash is returned so a caller can bind it.
"""

from __future__ import annotations

import unicodedata

from pydantic import BaseModel, ConfigDict

from myrabbi.errors import CitationError
from myrabbi.sources.models import sha256_text


class RenderedQuote(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    start: int
    end: int
    slice_sha256: str


def _is_combining(ch: str) -> bool:
    return unicodedata.category(ch) in {"Mn", "Mc", "Me"}


def render_quote(original: str, start: int, end: int) -> RenderedQuote:
    if not (0 <= start < end <= len(original)):
        raise CitationError("offsets out of range")
    if _is_combining(original[start]):
        raise CitationError("start offset splits a grapheme")
    if end < len(original) and _is_combining(original[end]):
        raise CitationError("end offset splits a grapheme")
    piece = original[start:end]
    if not piece.strip():
        raise CitationError("empty quotation")
    if any(unicodedata.category(c) in {"Cf", "Cc", "Co", "Cs"} and c not in "\n\t" for c in piece):
        raise CitationError("quotation contains invisible/bidi formatting characters")
    return RenderedQuote(text=piece, start=start, end=end, slice_sha256=sha256_text(piece))
