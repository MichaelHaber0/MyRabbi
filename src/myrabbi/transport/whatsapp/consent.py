"""Opt-out / resume keyword recognition (pure, deterministic, model-free).

Matching rule: the WHOLE message, after normalisation, must equal a keyword or a listed phrase.
Normalisation is used for MATCHING ONLY; the original text is never altered or stored:
NFKC, drop format characters (zero-width, bidi controls), drop combining marks (Hebrew points),
casefold, drop punctuation/symbols/emoji, collapse whitespace. A sentence that merely contains
"stop" ("please don't stop explaining") is NOT an opt-out. A false negative (a user who writes
a free-form request) is handled by the human escalation path documented in
docs/WHATSAPP_ADAPTER.md; the list below is DRAFT and needs Hebrew-speaker review (BLOCKERS).
"""

from __future__ import annotations

import unicodedata
from enum import StrEnum

OPT_OUT_KEYWORDS: frozenset[str] = frozenset(
    {
        # English
        "stop",
        "stopall",
        "stop all",
        "unsubscribe",
        "opt out",
        "optout",
        "remove me",
        "stop messaging me",
        "stop sending me messages",
        "stop texting me",
        # Hebrew: stop / stop messages / remove me / unsubscribe / stop sending me messages
        "הפסק",
        "הפסק הודעות",
        "הפסיקו",
        "הסר",
        "הסר אותי",
        "בטל הרשמה",
        "הפסק לשלוח לי הודעות",
    }
)
RESUME_KEYWORDS: frozenset[str] = frozenset(
    {
        "start",
        "resume",
        "unstop",
        "התחל",
        "התחל מחדש",
    }
)
PLATFORM_BLOCK_CODES: frozenset[int] = frozenset({130403, 131050})
"""Delivery error codes treated as "the platform will not deliver to this user" (the user blocked
the business or stopped receiving our messages). DRAFT and UNVERIFIED: taken from the "do not
retry" guidance on Meta's public error-codes page (see docs/WHATSAPP_ADAPTER.md section 2); live
semantics were never observed. Over-inclusion is the safe direction: a user flagged here is sent
NOTHING, emergency referral included, until a human clears the flag."""
_MAX_NORMALISED_LEN = 40


class ConsentIntent(StrEnum):
    OPT_OUT = "opt-out"
    RESUME = "resume"
    NONE = "none"


def normalise_for_match(text: str) -> str:
    """Matching key only. Never use the result as message content."""
    if len(text) > 4 * _MAX_NORMALISED_LEN:
        return ""
    out: list[str] = []
    for ch in unicodedata.normalize("NFKC", text):
        cat = unicodedata.category(ch)
        if cat in ("Cf", "Mn", "Me", "Mc") or (cat[0] in ("P", "S", "C") and not ch.isspace()):
            continue
        out.append(ch)
    return " ".join("".join(out).casefold().split())


def classify_consent_intent(text: str) -> ConsentIntent:
    key = normalise_for_match(text)
    if not key or len(key) > _MAX_NORMALISED_LEN:
        return ConsentIntent.NONE
    if key in OPT_OUT_KEYWORDS:
        return ConsentIntent.OPT_OUT
    if key in RESUME_KEYWORDS:
        return ConsentIntent.RESUME
    return ConsentIntent.NONE
