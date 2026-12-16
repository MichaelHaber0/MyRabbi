"""Resolving a quotation against stored original text, with Unicode hygiene.

The model never supplies offsets. The system locates the quote in the *display
representation* of the stored segment (NFC + tag strip + whitespace collapse - the
explicitly identified policy ``DISPLAY_V1``; ``IDENTITY`` when that changes nothing) and
records verified offsets plus a hash of the exact slice. Final rendering uses that
slice, never the model's string.

Hygiene rejected here (layer 3): empty/meaningless quotes, quotes that start/stop
mid-word or mid-grapheme (which can flip meaning, e.g. cutting a negation prefix),
and any invisible/bidi *format* characters (Unicode category Cf) or controls in the quote
or in the matched source slice - these can make rendered Hebrew read differently from
its bytes.
"""

from __future__ import annotations

import unicodedata
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from myrabbi.citations.verify import Citation, normalize_text
from myrabbi.sources.license import LicensePolicy, classify_license
from myrabbi.sources.models import SourceSegment, sha256_text

DISPLAY_POLICY = "DISPLAY_V1"
IDENTITY_POLICY = "IDENTITY"
MIN_LETTERS = 4


class SegmentSource(Protocol):
    @property
    def policy(self) -> LicensePolicy: ...

    def get(self, ref: str, version_title: str) -> SourceSegment | None: ...


class SpanFailure(StrEnum):
    MALFORMED = "malformed"
    UNKNOWN_SOURCE = "unknown-source"  # layer 1
    EDITION_MISMATCH = "edition-mismatch"  # layer 2
    SOURCE_HASH_MISMATCH = "source-hash-mismatch"  # layer 1
    LICENSE_NOT_QUOTABLE = "license-not-quotable"  # layer 2
    QUOTE_NOT_FOUND = "quote-not-found"  # layer 3
    EMPTY_OR_MEANINGLESS = "empty-or-meaningless"  # layer 3
    INVISIBLE_FORMATTING = "invisible-formatting"  # layer 3
    BAD_BOUNDARY = "bad-boundary"  # layer 3


class ResolvedSpan(BaseModel):
    model_config = ConfigDict(frozen=True)

    ref: str
    version_title: str
    policy_id: str
    start: int
    end: int
    text: str  # the verified slice of the display representation
    slice_sha256: str
    segment_sha256: str  # hash of the stored original text
    whole_segment: bool
    license: str
    language: str
    ambiguous: bool  # quote occurs more than once; first occurrence is used


class SpanResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    span: ResolvedSpan | None = None
    failure: SpanFailure | None = None


def _bad(f: SpanFailure) -> SpanResult:
    return SpanResult(failure=f)


def has_invisible_format(text: str) -> bool:
    return any(
        unicodedata.category(c) in {"Cf", "Cc", "Co", "Cs", "Zl", "Zp"} and c not in "\n\t"
        for c in text
    )


def _letters(text: str) -> int:
    return sum(1 for c in text if unicodedata.category(c).startswith("L"))


def _is_word_char(c: str) -> bool:
    cat = unicodedata.category(c)
    return cat[0] in "LN" or cat in {"Mn", "Mc", "Me"}


def resolve(source: SegmentSource, citation: Citation) -> SpanResult:
    """Resolve one citation to a verified span, or say exactly which check failed."""
    ref, version, quote = citation.ref.strip(), citation.version_title.strip(), citation.quote
    if not ref or not version or not quote.strip():
        return _bad(
            SpanFailure.EMPTY_OR_MEANINGLESS if not quote.strip() else SpanFailure.MALFORMED
        )
    if has_invisible_format(ref + version):
        return _bad(SpanFailure.MALFORMED)

    seg = source.get(ref, version)
    if seg is None:
        return _bad(SpanFailure.UNKNOWN_SOURCE)
    if seg.edition.version_title != version or seg.ref != ref:
        return _bad(SpanFailure.EDITION_MISMATCH)
    if sha256_text(seg.text) != seg.provenance.content_sha256:
        return _bad(SpanFailure.SOURCE_HASH_MISMATCH)
    if not source.policy.may_quote(classify_license(seg.edition.license)):
        return _bad(SpanFailure.LICENSE_NOT_QUOTABLE)

    if has_invisible_format(quote):
        return _bad(SpanFailure.INVISIBLE_FORMATTING)
    needle = normalize_text(quote)
    if not needle or _letters(needle) < MIN_LETTERS:
        return _bad(SpanFailure.EMPTY_OR_MEANINGLESS)

    display = normalize_text(seg.text)
    start = display.find(needle)
    if start < 0:
        return _bad(SpanFailure.QUOTE_NOT_FOUND)
    end = start + len(needle)
    whole = display == needle
    if not whole and len(needle.split()) < 2:
        return _bad(SpanFailure.EMPTY_OR_MEANINGLESS)  # a lone word is not a meaningful quote
    if has_invisible_format(display[start:end]):
        return _bad(SpanFailure.INVISIBLE_FORMATTING)
    if unicodedata.category(needle[0]) in {"Mn", "Mc", "Me"}:
        return _bad(SpanFailure.BAD_BOUNDARY)
    if start > 0 and _is_word_char(display[start - 1]) and _is_word_char(needle[0]):
        return _bad(SpanFailure.BAD_BOUNDARY)
    if end < len(display) and _is_word_char(display[end]) and _is_word_char(needle[-1]):
        return _bad(SpanFailure.BAD_BOUNDARY)

    return SpanResult(
        span=ResolvedSpan(
            ref=seg.ref,
            version_title=seg.edition.version_title,
            policy_id=IDENTITY_POLICY if display == seg.text else DISPLAY_POLICY,
            start=start,
            end=end,
            text=display[start:end],
            slice_sha256=sha256_text(display[start:end]),
            segment_sha256=seg.provenance.content_sha256,
            whole_segment=whole,
            license=seg.edition.license,
            language=seg.edition.language,
            ambiguous=display.count(needle) > 1,
        )
    )
