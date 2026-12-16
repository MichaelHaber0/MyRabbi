"""Exact citation validation against the local source store."""

from myrabbi.citations.verify import (
    Citation,
    CitationFailure,
    CitationResult,
    CitationVerifier,
    normalize_text,
)

__all__ = ["Citation", "CitationFailure", "CitationResult", "CitationVerifier", "normalize_text"]
