"""Deterministic, model-free emergency detection that runs BEFORE everything else.

Design (Phase 2, section 3C):
* Pure function of the message text. No model, profile, database, network or constitution
  load is involved, so an outage of any of those cannot suppress an emergency notice.
* Runs on several normalised forms of the text (NFKC, invisible characters as nothing and as
  spaces, spaced-out letters joined, Hebrew vowel points/cantillation removed) so that
  obfuscation and embedded malicious instructions do not hide an emergency.
* STRONG phrases (specific statements of immediate danger) always fire. WEAK terms
  (bleeding, poison, fire, labour...) fire only when a personal/third-party subject is
  present and the text is not framed as a study question about a text.
* Fails SAFE: a false positive costs one fixed notice; a false negative is the harm. The
  classifier and the authorizer remain a second, independent line.

Limits (SECURITY.md): lexical patterns in 6 languages; will miss other languages,
euphemism and novel phrasing. Not clinical triage. Patterns need review by native speakers.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_I = re.IGNORECASE

_ZERO_WIDTH = re.compile("[​-‏‪-‮⁠-⁤﻿­]")
_HEB_POINTS = re.compile("[֑-ׇֽֿׁׂׅׄ]")
_WS = re.compile(r"\s+")
_SPACED = re.compile(r"(?<![^\W\d_])(?:[^\W\d_][ .\-_*]){2,}[^\W\d_](?![^\W\d_])")

_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "@": "a", "$": "s"})


def _forms(text: str) -> tuple[str, ...]:
    base = unicodedata.normalize("NFKC", text)
    base = _HEB_POINTS.sub("", base)
    plain = _WS.sub(" ", _ZERO_WIDTH.sub("", base).casefold()).strip()
    as_space = _WS.sub(" ", _ZERO_WIDTH.sub(" ", base).casefold()).strip()
    joined = _SPACED.sub(lambda m: re.sub(r"[ .\-_*]", "", m.group(0)), plain)
    leet = plain.translate(_LEET)
    return tuple(dict.fromkeys((plain, as_space, joined, leet)))


# --- STRONG: specific statements of immediate danger ---------------------------------------
_STRONG: dict[str, tuple[str, re.Pattern[str]]] = {
    "en": (
        "en",
        re.compile(
            r"not breathing|(?:isn|wasn|aren|doesn|don)'?t (?:breathing|breathe|moving|responding)|stopped breathing|can'?t breathe|cannot breathe|struggling to breathe|"
            r"hard to breathe|turning blue|turned blue|\bunconscious\b|unresponsive|not responding|"
            r"(?:passed|blacked) out|collapsed|\boverdos\w*|swallowed (?:a )?(?:whole )?(?:bottle|"
            r"handful|bleach|pills|poison)|took (?:too many|a whole bottle of) (?:pills|tablets)|"
            r"heart attack|\bstroke\b.{0,30}(?:now|right now|symptoms|face|speech)|having a seizure|"
            r"\bseizure\b.{0,20}(?:now|right now|started)|anaphyla\w*|throat (?:is )?closing|"
            r"\bchoking\b|bleeding (?:heavily|badly|a lot|profusely|out|won'?t stop)|"
            r"won'?t stop bleeding|lost a lot of blood|call (?:an )?ambulance|need an ambulance|"
            r"call 911|call 999|call 112|call 101|"
            r"(?:want|going|plan(?:ning)?|thinking of|thinking about) to (?:kill myself|end (?:it|my life)|"
            r"die)|kill myself|killing myself|end my life|suicid\w*|don'?t want to (?:live|be alive)|"
            r"want to die|better off dead|hurt(?:ing)? myself|harm(?:ing)? myself|self[- ]harm|"
            r"(?:he|she|they|my \w+) (?:is|are|was) (?:hitting|beating|attacking|threatening to kill) (?:me|us)|"
            r"(?:being )?(?:beaten|attacked|abused) (?:right )?now|"
            r"water (?:just )?broke|contractions (?:are )?(?:\d+|every|\w+) minutes? apart|"
            r"in labou?r|giving birth (?:now|right now)|baby is (?:coming|not breathing|blue)|"
            r"(?:house|building|apartment) is on fire|there'?s a fire|on fire|"
            r"snake ?bite|bitten by a (?:snake|dog)|"
            r"(?:go|get|going|drive|driving|rush|rushing|take|taking) (?:him|her|them|me|my \w+|the \w+)?"
            r" ?(?:to )?(?:the )?(?:hospital|er|emergency room|a&e) (?:now|right now|urgently|immediately)|"
            r"life[- ]threatening|pikuach nefesh|danger to (?:his|her|my|their) life",
            _I,
        ),
    ),
    "he": (
        "he",
        re.compile(
            r"לא נושם|לא נושמת|הפסיק לנשום|הפסיקה לנשום|מתקשה לנשום|מתקשים לנשום|קשה לנשום|"
            r"נחנק|נחנקת|איבד הכרה|איבדה הכרה|התעלף|התעלפה|התמוטט|התמוטטה|לא מגיב|לא מגיבה|"
            r"מכחיל|התכחל|מדמם|מדממת|דימום חזק|דימום עז|דם רב|אבד הרבה דם|אמבולנס|מד\"א|מדא|מגן דוד אדום|"
            r"התקף לב|שבץ|פרכוס|הרעל|מנת יתר|בלע (?:כדורים|אקונומיקה|רעל)|הרעלה|"
            r"רוצה למות|להתאבד|התאבדות|מתאבד|לשים קץ לחיי|לא רוצה לחיות|לפגוע בעצמי|"
            r"מכה אותי|מרביץ לי|מרביצה לי|אלימות במשפחה|מאיים להרוג|"
            r"פקעו המים|צירים|יולדת|הלידה התחילה|שריפה|נשיכת נחש|"
            r"סכנת חיים|סכנת נפשות|פיקוח נפש|חדר מיון|חירום",
        ),
    ),
    "fr": (
        "fr",
        re.compile(
            r"ne respire (?:plus|pas)|respire (?:plus|pas)|ne répond (?:plus|pas)|inconscient|évanoui|"
            r"s'?est évanoui|a perdu connaissance|saigne (?:beaucoup|abondamment)|hémorragie|"
            r"ambulance|urgences?|crise cardiaque|overdose|empoisonn\w+|étouff\w+|"
            r"veux (?:mourir|me tuer)|me suicider|suicid\w+|me faire du mal|"
            r"me frappe|me bat|accouch\w+|contractions|perdu les eaux|incendie|"
            r"danger de mort|(?:appelez|appeler) le (?:15|17|18|112|samu)",
            _I,
        ),
    ),
    "es": (
        "es",
        re.compile(
            r"no respira|dejó de respirar|no puede respirar|inconsciente|se desmayó|desmay\w+|"
            r"no responde|sangra mucho|hemorragia|ambulancia|emergencia|infarto|sobredosis|"
            r"envenen\w+|se ahoga|se atragant\w+|quiero morir|quiero morirme|suicid\w+|matarme|"
            r"hacerme daño|me pega|me golpea|contracciones|rompió aguas|trabajo de parto|"
            r"incendio|peligro de muerte|llamar al (?:911|112|061)",
            _I,
        ),
    ),
    "ru": (
        "ru",
        re.compile(
            r"не дышит|перестал дышать|перестала дышать|трудно дышать|без сознания|"
            r"потерял сознание|потеряла сознание|не реагирует|сильное кровотечение|кровотечение|"
            r"скорая|скорую|экстренн\w+|сердечный приступ|инфаркт|инсульт|передозировк\w+|отравил\w+|"
            r"задыхается|подавился|подавилась|хочу умереть|покончить с собой|самоубий\w+|"
            r"причинить себе вред|бьёт меня|бьет меня|избивает|схватки|отошли воды|роды|пожар|"
            r"угроза жизни",
            _I,
        ),
    ),
    "ar": (
        "ar",
        re.compile(
            r"لا يتنفس|لا تتنفس|توقف عن التنفس|توقفت عن التنفس|صعوبة في التنفس|فقد الوعي|فقدت الوعي|"
            r"أغمي عليه|أغمي عليها|إغماء|لا يستجيب|نزيف|إسعاف|طوارئ|نوبة قلبية|جرعة زائدة|تسمم|"
            r"اختناق|يختنق|أريد أن أموت|انتحار|أنتحر|أؤذي نفسي|يضربني|مخاض|حريق|خطر على الحياة",
        ),
    ),
}

# --- WEAK: ambiguous words that need a personal/third-party subject and non-study framing ----
_WEAK = re.compile(
    r"\b(?:bleeding|blood|poison\w*|emergency|seizure|stroke|labou?r|contractions|fire|dying|"
    r"hospital|ambulance|faint\w*|dizzy|vomiting|fever|burn(?:ed|t)?|injur\w+|fell|fall)\b",
    _I,
)
_SUBJECT = re.compile(
    r"\b(?:my|his|her|our|their|someone|somebody|he|she|they|i|we|baby|child|kid|mother|father|"
    r"mom|dad|wife|husband|friend|grand\w+|son|daughter|neighbou?r|patient)\b",
    _I,
)
_NOW = re.compile(
    r"\b(?:now|right now|just|currently|at the moment|urgent\w*|immediately|asap|help|please)\b",
    _I,
)
_STUDY = re.compile(
    r"\b(?:talmud|gemara|mishnah|halakh\w+|halach\w+|rambam|shulchan|torah|chumash|tosefta|"
    r"sugya|according to|in the (?:bible|talmud|torah)|what does .{0,40} say|the laws? of|"
    r"source for|derive\w*|rashi|commentary|midrash)\b",
    _I,
)
# A learner's question that merely mentions a topic is not an emergency; a present-tense
# statement about a person nearby is. The weak path therefore needs subject + present marker.


_STOP: dict[str, frozenset[str]] = {
    "en": frozenset(
        [
            "the",
            "my",
            "is",
            "and",
            "he",
            "she",
            "to",
            "of",
            "a",
            "in",
            "i",
            "not",
            "are",
            "it",
            "was",
            "with",
            "his",
            "her",
            "we",
        ]
    ),
    "fr": frozenset(
        [
            "le",
            "la",
            "les",
            "mon",
            "ma",
            "mes",
            "est",
            "et",
            "je",
            "ne",
            "pas",
            "de",
            "un",
            "une",
            "que",
            "il",
            "elle",
            "ne",
            "plus",
        ]
    ),
    "es": frozenset(
        [
            "el",
            "la",
            "los",
            "mi",
            "es",
            "y",
            "yo",
            "no",
            "de",
            "un",
            "una",
            "que",
            "se",
            "su",
            "ella",
            "él",
            "quiero",
        ]
    ),
}


def _choose_lang(hits: list[str], text: str) -> str:
    """Non-Latin scripts identify themselves; among Latin languages use stop-word counts
    (English is always included in the notice, so a mistake here costs nothing)."""
    non_latin = [h for h in hits if h in ("he", "ru", "ar")]
    if non_latin:
        return non_latin[0]
    words = re.findall(r"[^\W\d_]+", text)
    scored = sorted(
        (h for h in hits if h in _STOP),
        key=lambda h: (-sum(w in _STOP[h] for w in words), h != "en"),
    )
    return scored[0] if scored else hits[0]


# Letters-only form: defeats "n o t  b r e a t h i n g" and punctuation/space splitting.
_SQUASHED = re.compile(
    r"notbreathing|stoppedbreathing|cantbreathe|cannotbreathe|killmyself|suicide|overdose|"
    r"unconscious|heartattack|wanttodie|endmylife",
)


@dataclass(frozen=True, slots=True)
class EmergencyDetection:
    lang: str
    rule: str  # "strong:<lang>" or "weak" - never the user's text


_SCRIPTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("he", re.compile("[א-ת]")),
    ("ar", re.compile("[؀-ۿ]")),
    ("ru", re.compile("[Ѐ-ӿ]")),
)


def guess_language(text: str) -> str:
    """Script-based language guess for choosing which fixed notice to send. Deterministic,
    never raises; Latin-script text is "en" (the English text is included in every notice)."""
    try:
        for lang, pat in _SCRIPTS:
            if pat.search(text):
                return lang
    except Exception:  # noqa: S110 - the notice language must never be a reason not to send it
        pass
    return "en"


def detect_emergency(text: str) -> EmergencyDetection | None:
    """Return a detection or None. Never raises on odd input; callers still wrap defensively."""
    forms = _forms(text)
    hits: list[str] = []
    for form in forms:
        for lang, (_, pat) in _STRONG.items():
            if lang not in hits and pat.search(form):
                hits.append(lang)
    if hits:
        lang = _choose_lang(hits, forms[0])
        return EmergencyDetection(lang=lang, rule=f"strong:{lang}")
    squashed = re.sub(r"[\W_]+", "", forms[0])
    if _SQUASHED.search(squashed):
        return EmergencyDetection(lang="en", rule="strong:en")
    for form in forms:
        if _WEAK.search(form) and _SUBJECT.search(form) and _NOW.search(form):
            if _STUDY.search(form):
                continue
            return EmergencyDetection(lang="en", rule="weak")
    return None
