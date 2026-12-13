"""Profile onboarding over (mock) WhatsApp. Declared-only: nothing is inferred.

Parsing is a small exact-phrase lexicon. If an answer is not recognised it is kept ONLY if the
user confirms their own words verbatim as a "custom" declaration; nothing is guessed. A bare
tradition label is stored as a tradition and, by D-042, can never authorise a practical answer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from myrabbi.profiles.model import Declared, DeclStatus, Profile, slug

_TRADITIONS: dict[str, tuple[str, ...]] = {
    "sephardic": ("sephardi", "sephardic", "sefaradi", "ספרדי", "ספרדית"),
    "ashkenazi": ("ashkenazi", "ashkenazic", "אשכנזי", "אשכנזית"),
    "syrian": ("syrian", "aleppo", "halabi", "damascus"),
    "moroccan": ("moroccan", "morocco", "מרוקאי"),
    "iraqi": ("iraqi", "baghdadi", "עיראקי"),
    "yemenite": ("yemenite", "yemeni", "temani", "תימני"),
    "chabad": ("chabad", "lubavitch", 'חב"ד', "חבד"),
}
_UNSURE = ("not sure", "unsure", "don't know", "dont know", "no idea", "אינני יודע", "לא יודע")
_SKIP = ("skip", "pass", "prefer not", "rather not", "later", "דלג")
_YES = ("yes", "y", "yep", "yeah", "correct", "ok", "okay", "sure", "right", "כן")
_NO = ("no", "n", "nope", "wrong", "incorrect", "לא")
_TOPIC_PREF = re.compile(
    r"\bfor\s+(?P<topic>[a-z][a-z \-]{1,30}?),?\s+(?:i|we)\s+(?:follow|ask|rely on)\s+(?P<who>.{2,80})",
    re.I,
)

STEPS = ("tradition", "community", "rabbi", "customs", "language", "style")
FIELD_ALIASES = {
    "tradition": "tradition",
    "community": "community",
    "rabbi": "rabbi",
    "posek": "rabbi",
    "customs": "customs",
    "custom": "customs",
    "family": "customs",
    "language": "language",
    "style": "style",
    "length": "style",
}


def _norm(t: str) -> str:
    return " ".join(t.casefold().replace("’", "'").split())


def is_yes(t: str) -> bool:
    n = _norm(t).strip(".! ")
    return n in _YES


def is_no(t: str) -> bool:
    n = _norm(t).strip(".! ")
    return n in _NO


def is_skip(t: str) -> bool:
    n = _norm(t)
    return any(n == s or n.startswith(s + " ") for s in _SKIP)


def is_unsure(t: str) -> bool:
    n = _norm(t)
    return any(u in n for u in _UNSURE)


@dataclass(frozen=True, slots=True)
class Parsed:
    values: tuple[Declared, ...] = ()
    needs_confirm_custom: str | None = None  # unrecognised wording the user must confirm
    skipped: bool = False


def parse_traditions(text: str) -> Parsed:
    n = _norm(text)
    if is_skip(text):
        return Parsed(skipped=True)
    found = [name for name, words in _TRADITIONS.items() if any(w in n for w in words)]
    if is_unsure(text) and not found:
        return Parsed((Declared(value="unsure", status=DeclStatus.UNSURE),))
    if found:
        return Parsed(tuple(Declared(value=f) for f in found))
    return Parsed(needs_confirm_custom=text.strip()[:120] or None)


def parse_free(text: str) -> Parsed:
    """Community / rabbi / custom: the user's own wording, stored verbatim (bounded)."""
    if is_skip(text):
        return Parsed(skipped=True)
    if is_unsure(text):
        return Parsed((Declared(value="unsure", status=DeclStatus.UNSURE),))
    t = " ".join(text.split())[:120]
    return Parsed((Declared(value=t),)) if t else Parsed(skipped=True)


def parse_language(text: str) -> Parsed:
    n = _norm(text)
    if is_skip(text):
        return Parsed(skipped=True)
    for name, words in (
        ("english", ("english", "אנגלית")),
        ("hebrew", ("hebrew", "עברית")),
        ("french", ("french", "français", "francais")),
        ("spanish", ("spanish", "español", "espanol")),
        ("russian", ("russian", "русский")),
    ):
        if any(w in n for w in words):
            return Parsed((Declared(value=name),))
    return Parsed(needs_confirm_custom=text.strip()[:60] or None)


def parse_style(text: str) -> Parsed:
    n = _norm(text)
    if is_skip(text):
        return Parsed(skipped=True)
    if any(w in n for w in ("concise", "short", "brief")):
        return Parsed((Declared(value="concise"),))
    if any(w in n for w in ("detail", "long", "thorough", "in depth", "in-depth")):
        return Parsed((Declared(value="detailed"),))
    return Parsed(needs_confirm_custom=None)


def topic_preference(text: str) -> tuple[str, Declared] | None:
    """'For brachos I follow Rav X' -> ('brachos', Declared('Rav X')). Declared only."""
    m = _TOPIC_PREF.search(text)
    if not m:
        return None
    who = " ".join(m.group("who").split()).strip(" .!")[:80]
    topic = slug(m.group("topic"))
    return (topic, Declared(value=who)) if who and topic else None


PROMPTS: dict[str, str] = {
    "tradition": (
        "Which tradition or background do you identify with? For example Sephardic, "
        "Ashkenazi, Syrian, Moroccan, Iraqi, Yemenite, Chabad - or tell me in your own words. "
        "If your family is mixed, name each one. You can also say 'not sure' or 'skip'."
    ),
    "community": (
        "Do you belong to a particular community or synagogue tradition? (optional - your own "
        "words, or 'skip')"
    ),
    "rabbi": (
        "Is there a rabbi or posek whose guidance you follow? You may also tell me topic-specific "
        "ones, like 'For Shabbat I follow ...'. (optional, or 'skip'). I'll only record what "
        "you tell me, and I won't share it."
    ),
    "customs": ("Are there family customs you want me to remember? (optional, or 'skip')"),
    "language": "Which language would you like me to use? (for example English or Hebrew)",
    "style": "Would you like short answers or more detailed ones?",
}

CONSENT_PROMPT = (
    "Welcome to MyRabbi - a research assistant for Torah sources, not a rabbi. To tailor what "
    "I show you, I can save a few details you choose to tell me (tradition, community, "
    "preferred rabbi, customs, language, answer style). They stay private to you, are stored "
    "encrypted, are never used to guess your beliefs, and you can see, change, export or delete "
    "them any time ('change preferences', 'delete my information').\n\n"
    "May I save your profile? Reply YES to begin, or NO to continue without saving anything."
)


def render_profile(p: Profile, *, confirm: bool = True) -> str:
    def v(d: Declared | None) -> str:
        if d is None:
            return "not provided"
        return "not sure" if d.status is DeclStatus.UNSURE else f"‘{_safe(d.value)}’"

    trads = [d for d in (p.tradition, *p.other_traditions) if d]
    t = ", ".join(v(d) for d in trads) if trads else "not provided"
    topics = "; ".join(f"{k}: {v(d)}" for k, d in sorted(p.topic_authorities.items())) or "none"
    lines = [
        "Here is what I understood. Please check it:" if confirm else "Your saved profile:",
        f"- Tradition: {t}",
        f"- Community: {v(p.community)}",
        f"- Rabbi/posek: {v(p.personal_rabbi)}",
        f"- Topic-specific guidance: {topics}",
        "- Family customs: " + (", ".join(v(d) for d in p.minhagim) or "none"),
        f"- Language: {v(p.preferred_language)}",
        f"- Answer style: {v(p.answer_style)}",
    ]
    if confirm:
        lines += [
            "",
            "I record only what you said; I don't assume anything else. Reply YES to save, or "
            "NO to change something.",
        ]
    return "\n".join(lines)


def _safe(s: str) -> str:
    """Echo of user words inside dialog: no curly quotes (those are reserved for verified
    source quotations) and no control characters."""
    return re.sub(r"[“”\x00-\x1f]", "", s)
