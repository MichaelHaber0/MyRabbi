"""Query-side helpers for the bench-only BM25 variants (stdlib + myrabbi.hebrew only)."""

from __future__ import annotations

from myrabbi.hebrew.normalize import is_hebrew_letter, tokens

STOP_EN = set(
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
        "me",
        "please",
    ]
)
STOP_HE = set(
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
    ]
)
_PREFIX = set("והבלמכש")


def content_tokens(text: str) -> list[str]:
    return [t for t in tokens(text) if t not in STOP_EN and t not in STOP_HE]


def heb_stems(tok: str) -> list[str]:
    """Crude clitic stripping (UNVERIFIED heuristic, bench-only): drop up to 2 leading prefix letters."""
    if not tok or not is_hebrew_letter(tok[0]):
        return []
    out: list[str] = []
    cur = tok
    for _ in range(2):
        if len(cur) >= 4 and cur[0] in _PREFIX:
            cur = cur[1:]
            out.append(cur)
        else:
            break
    return out


def expand_plus(toks: list[str]) -> list[str]:
    res: list[str] = []
    for t in toks:
        res.append(t)
        res.extend(heb_stems(t))
    return res
