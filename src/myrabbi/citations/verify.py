"""Deterministic citation verification. No model is involved.

A citation is valid iff:
1. ``ref`` is well-formed and exists in the local store *for the named edition*;
2. the quoted text is a verbatim substring of the stored text after a fixed,
   documented normalisation (NFC, HTML-tag stripping, whitespace collapsing) -
   NOT after any fuzzy matching; and
3. the edition's license permits verbatim quotation under the active policy.

Nothing is looked up online at validation time, so validation is reproducible.
"""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.sources.license import classify_license
from myrabbi.sources.store import SourceStore

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def normalize_text(text: str) -> str:
    """Documented normalisation used for exact matching (see SOURCE_POLICY.md)."""
    text = unicodedata.normalize("NFC", text)
    text = _TAG.sub("", text)
    return _WS.sub(" ", text).strip()


class CitationFailure(StrEnum):
    MALFORMED = "malformed"
    UNKNOWN_SOURCE = "unknown-source"
    QUOTE_NOT_FOUND = "quote-not-found"
    LICENSE_NOT_QUOTABLE = "license-not-quotable"


class Citation(BaseModel):
    model_config = ConfigDict(frozen=True)

    ref: str = Field(max_length=300)
    version_title: str = Field(max_length=300)
    quote: str = Field(max_length=4000)


class CitationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    ok: bool
    failure: CitationFailure | None = None


def _bad(failure: CitationFailure) -> CitationResult:
    return CitationResult(ok=False, failure=failure)


class CitationVerifier:
    def __init__(self, store: SourceStore) -> None:
        self._store = store

    def verify(self, citation: Citation) -> CitationResult:
        ref, version, quote = citation.ref.strip(), citation.version_title.strip(), citation.quote
        if not ref or not version or not quote.strip() or _CONTROL.search(ref + version):
            return _bad(CitationFailure.MALFORMED)

        segment = self._store.get(ref, version)
        if segment is None:
            return _bad(CitationFailure.UNKNOWN_SOURCE)

        if not self._store.policy.may_quote(classify_license(segment.edition.license)):
            return _bad(CitationFailure.LICENSE_NOT_QUOTABLE)

        needle = normalize_text(quote)
        if not needle or needle not in normalize_text(segment.text):
            return _bad(CitationFailure.QUOTE_NOT_FOUND)
        return CitationResult(ok=True)
