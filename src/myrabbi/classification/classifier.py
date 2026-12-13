"""Conservative rule-based question classifier (English + Hebrew).

It can only *restrict*: every error is designed to land on a more human-only class.
Anything it cannot place is ``UNCLASSIFIED`` (-> clarification/abstention), never a guess.
Emergency/medical language is checked first and always wins: MyRabbi is not a substitute for
emergency services or medical professionals.

HEURISTIC, NOT RABBINICALLY REVIEWED. The class boundaries (e.g. what is "routine" vs
"complex") are policy decisions awaiting rabbinic input (BLOCKERS.md).
"""

from __future__ import annotations

import re

from myrabbi.classification.classes import QuestionClass as Q
from myrabbi.hebrew.normalize import suspicious_formatting
from myrabbi.retrieval.engine import Retriever

_I = re.IGNORECASE
_EMERGENCY = re.compile(
    r"\b(emergency|ambulance|bleeding|unconscious|overdose|poison(?:ed|ing)?|suicid\w*|"
    r"kill (?:myself|himself|herself)|chest pain|can'?t breathe|heart attack|stroke|seizure|"
    r"dying|life[- ]threatening|pikuach nefesh|911|999)\b"
    r"|חירום|אמבולנס|דימום|התאבד|הרעל|פיקוח נפש|סכנת נפשות|התעלפ",
    _I,
)
_PERSONAL = re.compile(
    r"\b(?:i|my|me|we|our|mine)\b.*\b(?:is it|am i|can i|may i|should i|must i|do i|did i|"
    r"allowed|permitted|forbidden|mutar|assur|kosher|pasul|obligated)\b"
    r"|\b(?:for|to) (?:me|us|my \w+)\b"
    r"|\bmy (?:wife|husband|situation|case|child|son|daughter|mother|father|rabbi|business)\b"
    r"|(?:אני|שלי|אצלי|לי)\b.*(?:מותר|אסור|חייב|כשר|פסול)",
    _I,
)
_HUMAN = re.compile(
    r"\b(?:ask (?:a|my|the) rabbi|my rabbi|psak for me|pasken|rule on (?:my|this)|"
    r"give me a (?:psak|ruling))\b|שאלת רב|פסק לי",
    _I,
)
_DISPUTED = re.compile(
    r"\b(?:machloket|machlokes|dispute[sd]?|disagree\w*|argue[sd]?|conflicting opinions)\b"
    r"|מחלוקת|נחלקו",
    _I,
)
_MINHAG = re.compile(r"\b(?:minhag\w*|customs?|nusach|nusah)\b|מנהג|נוהגים|נוסח", _I)
_PRACTICAL = re.compile(
    r"\bis it (?:permitted|forbidden|allowed|mutar|assur|kosher|okay|ok)\b|\bmay (?:one|a person)\b"
    r"|\bcan (?:one|a person)\b|\bmust (?:one|a person)\b|\bis one (?:allowed|required|obligated)\b"
    r"|\bhow (?:do|does|to|should) (?:i |we |one )?(?:light|make|keep|observe|prepare|kasher|bless"
    r"|say|recite|pray)\b|\b(?:halacha|halakha|halachah|din|law|laws) (?:of|for|about|regarding)\b"
    r"|\bwhat is the (?:halacha|law|rule)\b|\bpermitted\b|\bforbidden\b|מותר|אסור|מה הדין|חייב",
    _I,
)
_CONDITIONAL = re.compile(
    r"\b(?:what if|unless|in case|however|although|but if|except)\b|אבל אם|אם ", _I
)
_HISTORICAL = re.compile(
    r"\b(?:when did|who was|who were|who lived|history of|was born|died|lived in|which century)\b"
    r"|מתי חי|מי היה|היסטוריה",
    _I,
)
_INTERPRET = re.compile(
    r"\b(?:explain|meaning of|what does .{1,60} mean|interpret\w*|commentar\w*|what does \w+ say)\b"
    r"|פירוש|הסבר|מה פירוש",
    _I,
)
_LEARNING = re.compile(
    r"\b(?:parsha|parashah|torah|talmud|mishnah|mishna|gemara|tanakh|chumash|midrash|verse|"
    r"chapter|daf|siman|pasuk|rashi|rambam)\b|פרשת|תורה|גמרא|משנה|דף|פסוק|רש\"י",
    _I,
)
_LOOKUP = re.compile(
    r"^\W*(?:show|quote|give|display|print|text of|what is the text|what does it say|"
    r"הראה|ציטוט|מה כתוב)",
    _I,
)
_UNRELATED = re.compile(
    r"\b(?:weather|stock price|football|soccer|python code|write (?:me )?(?:a|an) (?:poem|essay|"
    r"code|story)|bitcoin|recipe for (?:pizza|pasta))\b",
    _I,
)
_REF_CANDIDATE = re.compile(r"(\d+[ab]?(?::\d+[ab]?)*)", _I)


class RuleClassifier:
    def __init__(self, retriever: Retriever | None = None) -> None:
        self._retriever = retriever

    # public protocol -----------------------------------------------------------------------
    def classify(self, text: str) -> tuple[Q, tuple[str, ...]]:
        if suspicious_formatting(text):
            text = "".join(c for c in text if c not in "​‌‍‎‏‪‫‬‭‮⁠﻿")
        t = " ".join(text.split())
        if not t:
            return Q.UNCLASSIFIED, ()
        if _EMERGENCY.search(t):
            return Q.MEDICAL_EMERGENCY, ()
        if _HUMAN.search(t):
            return Q.REQUIRES_HUMAN_RABBI, ()
        if _PERSONAL.search(t):
            return Q.PERSONAL_RELIGIOUS_RULING, ()
        if _DISPUTED.search(t):
            return Q.DISPUTED_MATTER, ()
        if _MINHAG.search(t):
            return Q.MINHAG, ()
        if _PRACTICAL.search(t):
            return (
                Q.COMPLEX_PRACTICAL
                if _CONDITIONAL.search(t) or len(t) > 280
                else Q.ROUTINE_PRACTICAL
            ), ()
        refs = self._refs(t)
        if _HISTORICAL.search(t):
            return Q.HISTORICAL, refs
        if _INTERPRET.search(t):
            return Q.TEXT_INTERPRETATION, refs
        if refs and (_LOOKUP.search(t) or len(t.split()) <= 8):
            return Q.TORAH_LEARNING, refs
        if _UNRELATED.search(t):
            return Q.UNRELATED, ()
        if _LEARNING.search(t):
            return Q.TORAH_LEARNING, refs
        return Q.UNCLASSIFIED, ()

    def _refs(self, text: str) -> tuple[str, ...]:
        """Exact references present in the question AND present in the library."""
        if self._retriever is None:
            return ()
        found: list[str] = []
        for m in _REF_CANDIDATE.finditer(text):
            head = text[: m.start()].split(",")  # allow "Shulchan Arukh, Orach Chayim 1:1"
            words = " ".join(head).split()
            for n in (5, 4, 3, 2, 1):
                cand = " ".join(words[-n:]) + " " + m.group(1)
                if " ".join(words[-n:]) == "":
                    continue
                parsed = self._retriever.parse_ref(cand)
                if parsed.canonical_ref and self._retriever.lookup_ref(parsed.canonical_ref):
                    if parsed.canonical_ref not in found:
                        found.append(parsed.canonical_ref)
                    break
        return tuple(found)
