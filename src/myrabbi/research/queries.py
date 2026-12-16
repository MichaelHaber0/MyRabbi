"""Query generation and reformulation (stages 6, 7-9 follow-up rounds, and 13).

All of it is deterministic and RECALL-oriented. A query's wording carries no authority; the
retriever's score for what it returns carries none either. Queries are held as text only while a
run is in progress; the dossier stores only :func:`hash_query` digests.
"""

from __future__ import annotations

import hashlib
import hmac
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from myrabbi.hebrew.normalize import has_hebrew, search_form
from myrabbi.research.cues import (
    ALT_OPINION_CUES_EN,
    ALT_OPINION_CUES_HE,
    opposite_of,
)
from myrabbi.research.dossier_v2 import QueryKind
from myrabbi.research.understanding import STOPWORDS, AuthorityRef, Understanding, rewrite_followup
from myrabbi.retrieval.lexicon import Lexicon, TermGroup

DEFAULT_HASH_KEY = b"myrabbi/research-agent/query-hash/v1"
MAX_QUERY_CHARS = 500


@dataclass(frozen=True, slots=True)
class QuerySpec:
    text: str
    kind: QueryKind
    origin: str = "deterministic"  # 'deterministic' | 'model' | 'profile' | 'policy'
    with_context: bool = False  # pass the conversation context to the retriever


def hash_query(text: str, key: bytes = DEFAULT_HASH_KEY) -> str:
    """Keyed digest of the NORMALISED query (case/punctuation/niqqud-insensitive).

    A hash of a short query can be guessed by brute force; a deployment that wants more should
    inject a secret ``key``. 16 hex digits are stored in the dossier; dedupe uses the same value.
    """
    norm = search_form(text)
    return hmac.new(key, norm.encode(), hashlib.sha256).hexdigest()[:16]


def _join(tokens: Sequence[str]) -> str:
    return " ".join(tokens)[:MAX_QUERY_CHARS]


def _alternatives(group: TermGroup, trigger: set[str]) -> tuple[list[str], list[str]]:
    """(hebrew-script, latin-script) members of ``group`` that are not what the user wrote."""
    alts = sorted(group.singles - trigger, key=lambda t: (len(t), t))
    return [t for t in alts if has_hebrew(t)], [t for t in alts if not has_hebrew(t)]


def lexicon_variants(
    tokens: Sequence[str], content: Sequence[str], lexicon: Lexicon, max_n: int
) -> list[QuerySpec]:
    """Hebrew / Latin (English spelling, transliteration) variants from curated term groups.

    One variant per (group, script): the user's trigger words are replaced by ONE alternative
    member. Groups are a recall statement, not a definition (see ``retrieval.lexicon``).
    """
    out: list[QuerySpec] = []
    for g in lexicon.match(list(tokens)):
        trigger = {t for t in content if t in g.singles}
        for p in g.phrases:
            if " " + " ".join(p) + " " in " " + " ".join(tokens) + " ":
                trigger.update(p)
        if not trigger:
            continue
        he, la = _alternatives(g, trigger)
        rest = [t for t in content if t not in trigger]
        for kind, pool in ((QueryKind.VARIANT_HEBREW, he), (QueryKind.VARIANT_LATIN, la)):
            if pool:
                out.append(QuerySpec(_join([*rest, pool[0]]), kind))
        if len(out) >= max_n:
            break
    return out[:max_n]


def build_initial_queries(
    question: str,
    u: Understanding,
    authorities: Sequence[AuthorityRef],
    lexicon: Lexicon,
    context: Sequence[str],
    *,
    max_variants: int,
    extra_authority_names: Mapping[str, str] | None = None,
    extra_origin: str = "policy",
) -> list[QuerySpec]:
    """Round-1 queries in a fixed order: base, sub-questions, authority-specific, variants,
    follow-up rewrite. Duplicates (by normalised hash) are dropped; the first occurrence wins."""
    specs: list[QuerySpec] = []
    q = " ".join(question.split())[:MAX_QUERY_CHARS]
    if q:
        specs.append(QuerySpec(q, QueryKind.BASE, with_context=bool(context)))
    for sub in u.sub_questions:
        specs.append(QuerySpec(" ".join(sub.split())[:MAX_QUERY_CHARS], QueryKind.SUB_QUESTION))
    for a in authorities:
        name_tokens = {t for n in a.names for t in n.split()}
        rest = [t for t in u.content if t not in name_tokens]
        specs.append(QuerySpec(_join([a.names[0], *rest]), QueryKind.AUTHORITY))
    for name in sorted((extra_authority_names or {}).values()):
        specs.append(
            QuerySpec(_join([search_form(name), *u.content]), QueryKind.AUTHORITY, extra_origin)
        )
    specs.extend(lexicon_variants(u.tokens, u.content, lexicon, max_variants))
    if u.is_followup:
        rewritten = rewrite_followup(u.content, context)
        if rewritten:
            specs.append(QuerySpec(rewritten, QueryKind.FOLLOWUP_REWRITE, with_context=True))
    return dedupe(specs)


def dedupe(specs: Sequence[QuerySpec], key: bytes = DEFAULT_HASH_KEY) -> list[QuerySpec]:
    seen: set[str] = set()
    out: list[QuerySpec] = []
    for s in specs:
        h = hash_query(s.text, key)
        if search_form(s.text) and h not in seen:
            seen.add(h)
            out.append(s)
    return out


# ---- follow-up reformulations -----------------------------------------------------------------


def feedback_terms(text: str, exclude: set[str], k: int = 2) -> list[str]:
    """Pseudo-relevance feedback: up to ``k`` content terms of the best passage (most frequent in
    it, then longest, then alphabetical) that the query does not already contain. A recall aid
    whose usefulness is UNVERIFIED; a term gains no weight as evidence by being chosen."""
    toks = [
        t
        for t in search_form(text).split()
        if len(t) >= 4 and t not in STOPWORDS and t not in exclude and not t.isdigit()
    ]
    counts = Counter(toks)
    ranked = sorted(counts, key=lambda t: (-counts[t], -len(t), t))
    return ranked[:k]


def group_members(label: str, groups: Mapping[str, TermGroup], exclude: set[str]) -> list[str]:
    g = groups.get(label)
    if g is None:
        return []
    return sorted((t for t in g.singles if t not in exclude), key=lambda t: (len(t), t))[:1]


def expand_query(
    content: Sequence[str],
    matched: Sequence[str],
    best_text: str,
    groups: Mapping[str, TermGroup],
) -> str:
    """Base content words + the best passage's matched concepts' group members + feedback terms."""
    have = set(content)
    extra: list[str] = []
    for label in matched:
        for t in group_members(label, groups, have | set(extra)):
            extra.append(t)
    for t in feedback_terms(best_text, have | set(extra)):
        extra.append(t)
    return _join([*content, *extra[:4]]) if extra else ""


def relaxed_queries(content: Sequence[str], supported: set[str], max_n: int = 3) -> list[str]:
    """Leave-one-out variants. Tokens the best passage did NOT support are dropped first."""
    if len(content) < 2:
        return []
    order = [i for i, t in reversed(list(enumerate(content))) if t not in supported] or list(
        range(len(content) - 1, -1, -1)
    )
    out = [_join([t for j, t in enumerate(content) if j != i]) for i in order]
    return list(dict.fromkeys(out))[:max_n]


def tightened_queries(content: Sequence[str], max_n: int = 2) -> list[str]:
    """Narrow, adjacency-focused queries: neighbouring content-word pairs (the retriever gives
    a phrase-adjacency bonus). Only meaningful with 3+ content words."""
    if len(content) < 3:
        return []
    return [_join(content[i : i + 2]) for i in range(len(content) - 1)][:max_n]


def base_ref_of_commentary(ref: str) -> str | None:
    """'Rashi on Genesis 1:1:1' -> 'Genesis 1:1' (the ref structure only; never inferred)."""
    head, sep, tail = ref.partition(" on ")
    if not sep or not head or ":" not in tail:
        return None
    base, _, last = tail.rpartition(":")
    return base if base and last.isdigit() else None


# ---- stage 13 ---------------------------------------------------------------------------------


def contradiction_queries(content: Sequence[str], language: str, max_n: int) -> list[QuerySpec]:
    """Queries for the dedicated contradictory-evidence pass: the subject with the OPPOSITE
    polarity word (permitted <-> forbidden) first, then alternative-opinion cues. Retrieval by
    cue is a lead for a human, not evidence of disagreement."""
    subject = [t for t in content if opposite_of(t) is None][:4]
    out: list[QuerySpec] = []
    for t in content:
        opp = opposite_of(t)
        if opp is not None:
            out.append(QuerySpec(_join([*subject, opp]), QueryKind.CONTRADICTION))
    cue_sets = (
        (*ALT_OPINION_CUES_HE, *ALT_OPINION_CUES_EN)
        if language == "he"
        else (*ALT_OPINION_CUES_EN, *ALT_OPINION_CUES_HE)
    )
    if subject:
        for cue in cue_sets:
            out.append(QuerySpec(_join([*subject, *cue]), QueryKind.CONTRADICTION))
    return dedupe(out)[:max_n]
