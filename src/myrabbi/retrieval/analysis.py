"""Query understanding for retrieval: stopwords, question type, requested authority, follow-ups.

Everything here is a *routing/recall* heuristic over the user's wording. None of it decides what
is true or binding: question type picks where to look first, never what to conclude.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum

from myrabbi.hebrew.normalize import has_hebrew, search_form

STOP_EN = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "if",
        "of",
        "to",
        "in",
        "on",
        "at",
        "by",
        "for",
        "with",
        "from",
        "as",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "am",
        "do",
        "does",
        "did",
        "what",
        "who",
        "whom",
        "whose",
        "which",
        "when",
        "where",
        "why",
        "how",
        "that",
        "this",
        "these",
        "those",
        "it",
        "its",
        "he",
        "she",
        "they",
        "them",
        "his",
        "her",
        "their",
        "i",
        "me",
        "my",
        "we",
        "us",
        "our",
        "you",
        "your",
        "there",
        "here",
        "so",
        "than",
        "then",
        "also",
        "not",
        "no",
        "can",
        "could",
        "should",
        "would",
        "will",
        "shall",
        "may",
        "might",
        "must",
        "about",
        "into",
        "over",
        "under",
        "up",
        "down",
        "out",
        "any",
        "some",
        "all",
        "each",
        "per",
        "says",
        "say",
        "said",
        "tell",
        "please",
        "give",
        "show",
        "find",
        "explain",
        "mean",
        "means",
        "meaning",
        "does",
        "do",
        "have",
        "has",
        "had",
        "get",
        "got",
        "one",
        "more",
        "most",
        "very",
        "just",
        "only",
        "again",
        "s",
        "t",
    ]
)
STOP_HE = frozenset(
    [
        "מה",
        "מי",
        "איך",
        "למה",
        "מדוע",
        "היכן",
        "האם",
        "את",
        "של",
        "על",
        "אל",
        "זה",
        "זו",
        "זאת",
        "הוא",
        "היא",
        "אני",
        "אתה",
        "עם",
        "כל",
        "מן",
        "אם",
        "או",
        "גם",
        "לא",
        "כי",
        "אשר",
        "עוד",
        "כך",
        "יש",
        "היה",
        "היו",
        "מהו",
        "מהי",
        "איזה",
        "איזו",
        "כמה",
        "איפה",
        "אומר",
        "אומרת",
        "אמר",
        "כאשר",
    ]
)
_STOP = STOP_EN | STOP_HE

# Words that name the *kind of source* the user wants, not what the passage is about. They route
# the search (see QType cues) and are dropped from content concepts when other content remains.
META_TOKENS = frozenset(
    [
        "talmud",
        "talmudic",
        "gemara",
        "guemara",
        "torah",
        "tanakh",
        "tanach",
        "bible",
        "biblical",
        "halacha",
        "halakha",
        "halachic",
        "halakhic",
        "mishnah",
        "mishna",
        "jewish",
        "judaism",
    ]
) | frozenset(["תורה", "גמרא", "תלמוד", "הלכה", "משנה", "התורה"])


class QType(StrEnum):
    VERSE = "verse"
    GEMARA = "gemara"
    HALACHA = "halacha"
    PRAYER_MINHAG = "prayer_minhag"
    AUTHORITY = "authority"


# (cue regex over the normalised query, question type). Hebrew cues are escaped.
_CUES: tuple[tuple[re.Pattern[str], QType], ...] = tuple(
    (re.compile(rx), qt)
    for rx, qt in (
        (
            r"\b(gemara|guemara|talmud|bavli|tractate|masechet|masekhet|sugya|daf|amora|amoraim|"
            r"tanna|tannaim|rava|abaye|tosafot|tosfot)\b|גמרא|תלמוד|"
            r"מסכת|סוגיה|דף|מאי טעמא|"
            r"תנא|פלוגתא",
            QType.GEMARA,
        ),
        (
            r"\b(permitted|forbidden|allowed|prohibited|assur|mutar|halacha|halakha|halachic|"
            r"obligated|obligation|required|kosher|treif|is it ok|may i|can i|am i allowed|"
            r"must i|do i have to|laws of|hilchot|hilkhot|rule|ruling|psak|mitzvah|sin|exempt)\b|"
            r"מותר|אסור|הלכה|הלכות|"
            r"חייב|פטור|דין|פסק|כשר",
            QType.HALACHA,
        ),
        (
            r"\b(pray|prayer|prayers|davening|daven|bless|blessing|blessings|bracha|brachot|"
            r"berachot|shema|amidah|kaddish|siddur|minhag|minhagim|custom|customs|tradition|"
            r"liturgy|kiddush|havdalah|hallel|seder|haggadah|tefillah|tefilah)\b|תפילה|"
            r"תפלה|ברכה|ברכות|מנהג|"
            r"קידוש|הבדלה|סידור",
            QType.PRAYER_MINHAG,
        ),
    )
)

# requested authority -> work_id prefixes (matches edition work ids in the library)
_AUTHORITIES: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("rashi", "רשי"), ("Rashi on ",)),
    (("ramban", "nachmanides", "nahmanides", "רמבן"), ("Ramban on ",)),
    (("ibn ezra", "אבן עזרא"), ("Ibn Ezra on ",)),
    (("sforno", "ספורנו"), ("Sforno on ",)),
    (("rashbam", "רשבם"), ("Rashbam on ",)),
    (
        ("rambam", "maimonides", "mishneh torah", "רמבם", "משנה תורה"),
        ("Mishneh Torah",),
    ),
    (
        ("shulchan aruch", "shulchan arukh", "shulchan oruch", "שולחן ערוך"),
        ("Shulchan Arukh",),
    ),
    (("mishnah berurah", "mishna berura", "משנה ברורה"), ("Mishnah Berurah",)),
    (("chinuch", "chinukh", "sefer hachinuch", "חינוך"), ("Sefer HaChinukh",)),
    (("bartenura", "ברנורא"), ("Bartenura on ",)),
    (("tosafot", "tosfot", "תוספות"), ("Tosafot on ",)),
    (("onkelos", "אונקלוס"), ("Onkelos ",)),
)
_AUTH_ASK = re.compile(
    r"\b(say|says|said|according to|view|opinion|explain|explains|comment|commentary|"
    r"interpret|interprets|hold|holds|rule|rules|write|writes|mean|means)\b|"
    r"מה אומר|מה כתב|מה מפרש|"
    r"לדעת|פירוש|דעת"
)
_FOLLOWUP = re.compile(
    r"^(and|also|what about|how about|but|so|then|what else|more|ו|ומה|ואיך)\b|"
    r"\b(it|that|this|those|these|he|she|they|him|her|them|there)\b"
)
_POSSESSIVE = re.compile(r"(?<=[A-Za-z])['\u2019]s\b")
_PRONOUN_ONLY = re.compile(r"\b(it|that|this|those|these|he|she|they|him|her|them)\b")


@dataclass(frozen=True)
class Analysis:
    raw: str
    tokens: tuple[str, ...]
    content: tuple[str, ...]
    language: str  # "he" | "en" | "mixed"
    qtypes: tuple[QType, ...]
    authority_prefixes: tuple[str, ...] = ()
    context_content: tuple[str, ...] = field(default_factory=tuple)
    is_followup: bool = False


def _lang(tokens: list[str]) -> str:
    he = sum(1 for t in tokens if has_hebrew(t))
    if he == 0:
        return "en"
    return "he" if he == len(tokens) else "mixed"


def content_tokens(tokens: list[str]) -> list[str]:
    return [t for t in tokens if t not in _STOP and len(t) > 1]


def _drop_routing_words(content: list[str], auth_names: set[str]) -> list[str]:
    """Remove requested-authority names and source-kind words when real content remains."""
    kept = [t for t in content if t not in auth_names]
    rest = [t for t in kept if t not in META_TOKENS]
    return rest if rest else kept


def detect_qtypes(norm: str) -> tuple[QType, ...]:
    found = [qt for rx, qt in _CUES if rx.search(norm)]
    if not found:
        found = [QType.VERSE]
    return tuple(dict.fromkeys(found))


def detect_authority(norm: str) -> tuple[str, ...]:
    return _authority_match(norm)[0]


def _authority_match(norm: str) -> tuple[tuple[str, ...], set[str]]:
    padded = f" {norm} "
    out: list[str] = []
    names_seen: set[str] = set()
    for names, prefixes in _AUTHORITIES:
        for n in names:
            if f" {n} " in padded:
                out.extend(prefixes)
                names_seen.update(search_form(n).split())
    return tuple(dict.fromkeys(out)), names_seen


def analyze(query: str, context: tuple[str, ...] = ()) -> Analysis:
    """Analyse one user turn (``context`` = earlier user turns, oldest first)."""
    norm = search_form(_POSSESSIVE.sub("", query))
    toks = norm.split()
    auth, auth_names = _authority_match(norm)
    content = _drop_routing_words(content_tokens(toks), auth_names)
    followup = bool(context) and (
        len(content) <= 3 or (bool(_FOLLOWUP.search(norm)) and len(content) <= 5)
    )
    ctx_content: list[str] = []
    if followup:
        for turn in context[-2:]:
            ctx_content.extend(content_tokens(search_form(turn).split()))
        seen = set(content)
        ctx_content = [t for t in dict.fromkeys(ctx_content) if t not in seen][:10]
    qtypes = detect_qtypes(norm)
    if auth:
        qtypes = tuple(dict.fromkeys((QType.AUTHORITY, *qtypes)))
    if followup and not auth and context:
        auth = detect_authority(search_form(" ".join(context[-1:])))
        auth = auth if _AUTH_ASK.search(norm) else ()
    return Analysis(
        raw=query,
        tokens=tuple(toks),
        content=tuple(content),
        language=_lang(toks),
        qtypes=qtypes,
        authority_prefixes=auth,
        context_content=tuple(ctx_content),
        is_followup=followup,
    )
