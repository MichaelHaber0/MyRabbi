# ruff: noqa: RUF001
"""Claim verification for model drafts (stage 17). Deterministic; no model is involved.

A draft survives ONLY if every checkable thing in it checks out; otherwise the whole draft is
DROPPED (fail closed). Checks (all use the project's own normalisation and quote machinery):

* every quoted string in the draft text is an exact substring (``citations.normalize_text``
  normalisation, no fuzziness) of a retrieved passage whose licence permits quotation;
* every cited ``ref`` exists in the dossier (and, if an edition is named, that edition), and the
  cited quote is an exact substring of THAT passage;
* every reference-looking string in the draft text matches a ref in the dossier;
* a quotation found verbatim in the stored text must also pass ``hebrew.quote.render_quote``
  (grapheme boundaries, no invisible/bidi characters);
* an optional ``QuoteVerifier`` (e.g. ``citations.CitationVerifier``) must also accept each cited
  quote;
* a draft with no quote, citation or reference at all is unverifiable and dropped.

Passing proves only that the draft's quotations and references are real. It does not make the
draft's explanation correct. Drafts are internal and never shown to a user.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from typing import Protocol

from myrabbi.citations import Citation, CitationResult, normalize_text
from myrabbi.errors import CitationError
from myrabbi.hebrew.quote import render_quote
from myrabbi.research.dossier_v2 import DraftVerification
from myrabbi.research.model import DossierPassage
from myrabbi.research.model_roles import DraftOutput
from myrabbi.sources.license import LicensePolicy, classify_license

_QUOTED = re.compile(r"“([^”]{2,})”|\"([^\"]{2,})\"|«([^»]{2,})»|„([^“”]{2,})[“”]")
_REFLIKE = re.compile(
    r"\b[A-Z][\w'’\-]*(?: [\w'’\-]+){0,4} (?:\d+[ab](?::\d+[ab]?)*|\d+(?::\d+[ab]?)+)"
)
MAX_CHECKED = 40  # more quotes/refs than this => dropped (a draft this busy is not reviewable)


class QuoteVerifier(Protocol):
    """``myrabbi.citations.CitationVerifier`` satisfies this."""

    def verify(self, citation: Citation) -> CitationResult: ...


def quoted_strings(text: str) -> list[str]:
    out: list[str] = []
    for m in _QUOTED.finditer(text):
        q = next(g for g in m.groups() if g is not None)
        if q.strip():
            out.append(q)
    return out


def _ref_mentions(text: str) -> list[str]:
    return [m.group(0) for m in _REFLIKE.finditer(text)]


def _ref_known(mention: str, refs: Sequence[str]) -> bool:
    """A mention is known when some trailing run of its words (>= name + number) lies inside a
    dossier ref ('According to Genesis 1:1' -> 'Genesis 1:1')."""
    words = mention.split()
    for i in range(max(1, len(words) - 1)):
        cand = " ".join(words[i:])
        if any(cand in r for r in refs):
            return True
    return False


def _quotable(p: DossierPassage, policy: LicensePolicy) -> bool:
    return policy.may_quote(classify_license(p.license))


def _contains(p: DossierPassage, quote: str) -> bool:
    needle = normalize_text(quote)
    return bool(needle) and needle in normalize_text(p.text)


def _grapheme_safe(p: DossierPassage, quote: str) -> bool:
    start = p.text.find(quote)
    if start < 0:
        return True  # matched only after normalisation: nothing to slice
    try:
        render_quote(p.text, start, start + len(quote))
    except CitationError:
        return False
    return True


def verify_draft(
    draft: DraftOutput,
    passages: Sequence[DossierPassage],
    *,
    model_id: str,
    policy: LicensePolicy | None = None,
    verifier: QuoteVerifier | None = None,
) -> DraftVerification:
    policy = policy or LicensePolicy()
    reasons: list[str] = []

    def fail(code: str) -> None:
        if code not in reasons:
            reasons.append(code)

    if not draft.text.strip():
        fail("empty-draft")
    refs = [p.ref for p in passages]
    quotes = quoted_strings(draft.text)
    mentions = _ref_mentions(draft.text)
    if len(quotes) + len(draft.citations) + len(mentions) > MAX_CHECKED:
        fail("too-many-anchors-to-review")
    if not (quotes or draft.citations or mentions):
        fail("no-verifiable-anchor")

    # quoted strings in the prose: verbatim in some passage, quotable, grapheme-safe
    for q in quotes[:MAX_CHECKED]:
        holders = [p for p in passages if _contains(p, q)]
        if not holders:
            fail("quote-not-in-any-passage")
            continue
        usable = [p for p in holders if _quotable(p, policy)]
        if not usable:
            fail("license-not-quotable")
        elif not any(_grapheme_safe(p, q) for p in usable):
            fail("quote-splits-grapheme")

    # explicit citations: the cited ref (and edition) must be in the dossier, quote inside it
    for c in draft.citations[:MAX_CHECKED]:
        cited = [
            p
            for p in passages
            if p.ref == c.ref.strip()
            and (not c.version_title.strip() or p.version_title == c.version_title.strip())
        ]
        if not cited:
            fail("cited-ref-not-in-dossier")
            continue
        holders = [p for p in cited if _contains(p, c.quote)]
        if not holders:
            fail("citation-quote-not-in-cited-passage")
            continue
        usable = [p for p in holders if _quotable(p, policy)]
        if not usable:
            fail("license-not-quotable")
        elif not any(_grapheme_safe(p, c.quote) for p in usable):
            fail("quote-splits-grapheme")
        elif verifier is not None and not verifier.verify(c).ok:
            fail("citation-verifier-rejected")

    for m in mentions[:MAX_CHECKED]:
        if not _ref_known(m, refs):
            fail("ref-in-text-not-in-dossier")

    ok = not reasons
    return DraftVerification(
        model_id=model_id,
        verified=ok,
        dropped=not ok,
        reasons=tuple(reasons),
        n_quotes_checked=len(quotes),
        n_refs_checked=len(draft.citations) + len(mentions),
        draft_sha256=hashlib.sha256(draft.text.encode()).hexdigest() if ok else None,
    )
