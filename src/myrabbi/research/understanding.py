# ruff: noqa: RUF001
"""Deterministic question understanding for the research agent (stages 1-3).

Everything here is a RECALL/ROUTING heuristic over the user's wording. None of it decides what is
true, binding, or more authoritative. Results are used transiently; the agent records only COUNTS
from them (never the wording).

The requested-authority table below names authorities and the work-id prefixes their texts carry
in the library. Naming an authority is not ranking one. Completeness of the table is UNVERIFIED.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from myrabbi.hebrew.normalize import has_hebrew, search_form

_EN_STOP = (
    "a an the of on in at to for from by with about and or but if is are was were be been being "
    "am do does did what which who whom whose how why when where that this these those it its he "
    "she they them his her their i me my we us our you your there here so than then also not no "
    "can could should would will shall may might must into over under up down out any some all "
    "each per says say said tell please give show find explain mean means meaning have has had "
    "get got one more most very just only again s t passage passages text texts source sources"
)
_HE_STOP = (
    "מה מי איך למה מדוע היכן האם את של על אל זה זו זאת הוא היא אני אתה עם כל מן אם או גם לא כי "
    "אשר עוד כך יש היה היו מהו מהי איזה איזו כמה איפה אומר אומרת אמר כאשר"
)
STOPWORDS: frozenset[str] = frozenset(search_form(w) for w in (_EN_STOP + " " + _HE_STOP).split())

_PRONOUN = re.compile(r"\b(it|that|this|those|these|he|she|they|him|her|them)\b")
_SPLIT = re.compile(
    r"\?|;|\s+(?:and|or|versus|vs\.?|compared to|as opposed to)\s+|\s+(?:לעומת|או)\s+",
    re.IGNORECASE,
)


def content_tokens(tokens: Sequence[str]) -> tuple[str, ...]:
    return tuple(t for t in tokens if t not in STOPWORDS and len(t) > 1)


@dataclass(frozen=True, slots=True)
class Understanding:
    """Transient (never stored): the normalised view of one question."""

    tokens: tuple[str, ...]
    content: tuple[str, ...]
    language: str  # 'he' | 'en' | 'mixed'
    sub_questions: tuple[str, ...]  # raw fragments of the question (>= 2 only when it splits)
    is_followup: bool


def _language(tokens: Sequence[str]) -> str:
    he = sum(1 for t in tokens if has_hebrew(t))
    if he == 0:
        return "en"
    return "he" if he == len(tokens) else "mixed"


def split_sub_questions(question: str, base_content: Sequence[str], max_n: int) -> tuple[str, ...]:
    """Fragments of the question that each carry content words. Empty unless it really splits."""
    parts = [p.strip() for p in _SPLIT.split(question) if p and p.strip()]
    keep: list[str] = []
    for p in parts:
        c = content_tokens(search_form(p).split())
        if c and tuple(c) != tuple(base_content) and p not in keep:
            keep.append(p)
    return tuple(keep[:max_n]) if len(keep) >= 2 else ()


def understand(
    question: str, context: Sequence[str] = (), *, max_sub_questions: int = 3
) -> Understanding:
    toks = tuple(search_form(question).split())
    content = content_tokens(toks)
    followup = bool(context) and (
        len(content) <= 3 or (bool(_PRONOUN.search(" ".join(toks))) and len(content) <= 5)
    )
    return Understanding(
        tokens=toks,
        content=content,
        language=_language(toks),
        sub_questions=split_sub_questions(question, content, max_sub_questions),
        is_followup=followup,
    )


def rewrite_followup(content: Sequence[str], context: Sequence[str], max_extra: int = 6) -> str:
    """Follow-up rewriting from conversation context: the current content words plus the content
    words of the last two earlier turns that are not already present. '' if nothing to add."""
    have = set(content)
    extra: list[str] = []
    for turn in context[-2:]:
        for t in content_tokens(search_form(turn).split()):
            if t not in have and t not in extra:
                extra.append(t)
    extra = extra[:max_extra]
    return " ".join([*content, *extra]) if extra else ""


# ---- requested authority ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AuthorityRef:
    key: str  # closed-vocabulary key, safe to record
    names: tuple[str, ...]  # normalised spellings (Latin and Hebrew)
    work_prefixes: tuple[str, ...]  # work_id prefixes of this authority's texts in the library


def _auth(key: str, names: Sequence[str], prefixes: Sequence[str]) -> AuthorityRef:
    return AuthorityRef(key, tuple(search_form(n) for n in names), tuple(prefixes))


AUTHORITY_TABLE: tuple[AuthorityRef, ...] = (
    _auth("rashi", ("rashi", "רש״י", "רשי"), ("Rashi on ",)),
    _auth("ramban", ("ramban", "nachmanides", "nahmanides", "רמב״ן"), ("Ramban on ",)),
    _auth("ibn-ezra", ("ibn ezra", "אבן עזרא"), ("Ibn Ezra on ",)),
    _auth("sforno", ("sforno", "ספורנו"), ("Sforno on ",)),
    _auth("rashbam", ("rashbam", "רשב״ם"), ("Rashbam on ",)),
    _auth(
        "rambam",
        ("rambam", "maimonides", "mishneh torah", "רמב״ם", "משנה תורה"),
        ("Mishneh Torah",),
    ),
    _auth(
        "shulchan-arukh",
        ("shulchan aruch", "shulchan arukh", "shulchan oruch", "שולחן ערוך"),
        ("Shulchan Arukh",),
    ),
    _auth(
        "mishnah-berurah", ("mishnah berurah", "mishna berura", "משנה ברורה"), ("Mishnah Berurah",)
    ),
    _auth("chinuch", ("sefer hachinuch", "chinuch", "chinukh", "חינוך"), ("Sefer HaChinukh",)),
    _auth("bartenura", ("bartenura", "ברטנורא"), ("Bartenura on ",)),
    _auth("tosafot", ("tosafot", "tosfot", "תוספות"), ("Tosafot on ",)),
    _auth("onkelos", ("onkelos", "אונקלוס"), ("Onkelos ",)),
)


def detect_requested_authorities(tokens: Sequence[str]) -> tuple[AuthorityRef, ...]:
    """Authorities NAMED in the question (closed table, exact token/phrase match)."""
    padded = " " + " ".join(tokens) + " "
    return tuple(a for a in AUTHORITY_TABLE if any(f" {n} " in padded for n in a.names if n))
