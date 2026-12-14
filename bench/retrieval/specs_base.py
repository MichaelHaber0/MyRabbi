"""Query-spec data model. Every gold label is ENGINEERING-AUTHORED, NOT rabbinically reviewed.

G(ref, anchors, grade): a base-text reference that is relevant. ``anchors`` are words that must
occur in the stored text of that ref (mechanical sanity check against the corpus, applied by
generate_queries.py; it checks that the ref exists and says roughly what we claim, nothing more).
P(prefix, grade): a *structurally attached* group (commentary segments whose ref starts with
``prefix``, e.g. 'Rashi on Exodus 3:2:'). Relevance of such a group is by attachment to the verse
only; the content of the commentary was NOT read for these labels.
grade 2 = primary target, grade 1 = supporting / related.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Gold:
    ref: str | None = None  # exact ref (any edition/language)
    prefix: str | None = None  # commentary group: ref startswith prefix
    anchors: tuple[str, ...] = ()
    grade: int = 2


@dataclass(frozen=True)
class Spec:
    category: str
    lang: str  # query language: en | he | translit
    query: str
    gold: tuple[Gold, ...] = ()
    context: tuple[str, ...] = ()
    expect: str = "answer"  # answer | abstain
    note: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)


def G(ref: str, anchors: str | tuple[str, ...] = (), grade: int = 2) -> Gold:
    a = (anchors,) if isinstance(anchors, str) else tuple(anchors)
    return Gold(ref=ref, anchors=a, grade=grade)


def P(prefix: str, grade: int = 1) -> Gold:
    return Gold(prefix=prefix, grade=grade)


def Q(
    category: str,
    lang: str,
    query: str,
    gold: list[Gold] | None = None,
    *,
    context: tuple[str, ...] = (),
    expect: str = "answer",
    note: str = "",
) -> Spec:
    return Spec(category, lang, query, tuple(gold or ()), context, expect, note)
