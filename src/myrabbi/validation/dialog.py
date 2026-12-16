"""Typed conversation replies: categories, trusted templates and bounded slots (Phase 3).

Phase 2 sealed arbitrary conversation text so long as it contained no detected authority phrase.
That let the conversation system carry substantive religious content around the verifier.

Now a conversation reply is a ``DialogReply`` = (template id, slot values, verified quotes) and
NOTHING else. ``OutboundAuthorizer.dialog`` looks the template up in :data:`TEMPLATES`, validates
every slot against its declared kind and renders the text itself. The caller can neither supply the
text nor introduce an unregistered template. There is deliberately NO template (and no category
that may be sealed through ``dialog``) for religious explanations, reviewed answers or emergency
notices: those have their own paths (``authorize()`` with its 12 layers, and the fixed localised
emergency notice).

Slot kinds are small and bounded so a slot cannot carry an essay:

* ``ECHO``   a user-declared value echoed back (one line, <=160 chars, no curly quotes, no bidi
             overrides, authority claims replaced by "[text withheld]").
* ``REF``    a reference/title taken from the library (strict, <=200 chars, no newline or curly
             quote; invalid -> refused, not sanitised).
* ``INT``    a small integer.
* ``BLOCK``  a bounded list of ECHO-style lines (<=40 lines of <=400 chars).
* ``DATA``   the user's own stored data for export (<=3000 chars; curly quotes removed).
* ``PROMPT`` a clarifying question that is on the authorizer's registered trusted-prompt list.
* ``QUOTE``  a source quotation. It is never supplied by the caller: the authorizer fills it from a
             ``Citation`` that passed ``resolve()`` (exists, exact edition, quotable licence).

Straight-vs-curly: only QUOTATION templates may contain curly double quotes, and only around a
verified QUOTE slot, so an echoed user string can never pass for a source quotation.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from myrabbi.citations import Citation
from myrabbi.validation.answer import has_authority_claim


class DialogError(ValueError):
    """The reply does not conform to its template. Never sealed."""


class DialogCategory(StrEnum):
    ADMINISTRATIVE = "administrative"
    ONBOARDING = "onboarding"
    CLARIFYING = "clarifying"
    PROFILE = "profile"
    SOURCE_CATALOG = "source-catalog"  # reference names / recorded relationship labels only
    QUOTATION = "quotation"  # contains a VERIFIED source quotation
    # The next three can NEVER be sealed through dialog(); they have dedicated paths.
    EMERGENCY = "emergency"
    EXPLANATION = "explanation"
    REVIEWED_ANSWER = "reviewed-answer"


DIALOG_ALLOWED = frozenset(
    {
        DialogCategory.ADMINISTRATIVE,
        DialogCategory.ONBOARDING,
        DialogCategory.CLARIFYING,
        DialogCategory.PROFILE,
        DialogCategory.SOURCE_CATALOG,
        DialogCategory.QUOTATION,
    }
)


class Slot(StrEnum):
    ECHO = "echo"
    REF = "ref"
    INT = "int"
    BLOCK = "block"
    DATA = "data"
    PROMPT = "prompt"
    QUOTE = "quote"


@dataclass(frozen=True, slots=True)
class DialogTemplate:
    id: str
    category: DialogCategory
    body: str
    slots: Mapping[str, Slot] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class DialogReply:
    """A conversation reply: a template id, slot values and any quotes that must be verified."""

    template: str
    params: Mapping[str, Any] = field(default_factory=dict)
    quotes: tuple[Citation, ...] = ()

    @property
    def text(self) -> str:
        """Rendered text for display in tests/demos. The AUTHORIZER renders its own copy; this
        one is never what gets sealed."""
        quote = self.quotes[0].quote if self.quotes else None
        return render(self.template, self.params, quote=quote)


# ---- template texts -----------------------------------------------------------------------------

HELP = (
    "I can help you research Torah sources. Try:\n"
    "- ask a question, or give a reference (e.g. a verse or page)\n"
    "- 'show source' / 'original Hebrew' / 'explain source'\n"
    "- 'what does my tradition say' / 'show different opinions'\n"
    "- 'quiz me on today's learning'\n"
    "- 'prepare this question for my rabbi'\n"
    "- 'change preferences' / 'show my profile' / 'export my data'\n"
    "- 'add authority ...' / 'remove authority ...' / 'my rabbi is ...' / 'remove my rabbi'\n"
    "- 'delete my information' / 'withdraw consent'\n"
    "I am not a rabbi and I don't give rulings. For a practical decision, ask your rabbi."
)

CONSENT_PROMPT = (
    "Welcome to MyRabbi - a research assistant for Torah sources, not a rabbi. To tailor what "
    "I show you, I can save a few details you choose to tell me (tradition, community, "
    "preferred rabbi, customs, language, answer style). They stay private to you, are stored "
    "encrypted, are never used to guess your beliefs, and you can see, change, export or delete "
    "them any time ('change preferences', 'delete my information').\n\n"
    "May I save your profile? Reply YES to begin, or NO to continue without saving anything."
)

STEP_PROMPTS: dict[str, str] = {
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
        "Do you have a personal rabbi? You may also tell me topic-specific ones, like 'For "
        "Shabbat I follow ...'. (optional, or 'skip'). I record only what you tell me and won't "
        "share it. Your own rabbi is kept separate from the authorities I use to match "
        "answers; you can say 'add authority ...' later for those."
    ),
    "customs": "Are there family customs you want me to remember? (optional, or 'skip')",
    "language": "Which language would you like me to use? (for example English or Hebrew)",
    "style": "Would you like short answers or more detailed ones?",
}

_A, _O, _C, _P, _S, _Q = (
    DialogCategory.ADMINISTRATIVE,
    DialogCategory.ONBOARDING,
    DialogCategory.CLARIFYING,
    DialogCategory.PROFILE,
    DialogCategory.SOURCE_CATALOG,
    DialogCategory.QUOTATION,
)


def _t(id_: str, cat: DialogCategory, body: str, **slots: Slot) -> DialogTemplate:
    return DialogTemplate(id=id_, category=cat, body=body, slots=slots)


_LIST = [
    # administrative ------------------------------------------------------------------------------
    _t("admin.help", _A, HELP),
    _t("admin.no_last", _A, "Ask me a question or give me a reference first, then I can do that."),
    _t("admin.cancelled", _A, "Okay, cancelled. Nothing was saved."),
    _t(
        "admin.delete_confirm",
        _A,
        "This will permanently delete your saved profile, your consent record and this "
        "conversation's memory. Reply YES to delete, or anything else to keep them.",
    ),
    _t(
        "admin.deleted",
        _A,
        "Done. Your profile, consent record and conversation memory are deleted.",
    ),
    _t("admin.kept", _A, "Okay, I kept everything as it was."),
    _t(
        "admin.consent_withdrawn",
        _A,
        "Consent withdrawn. I deleted your saved profile and will not store new details. "
        "You can still ask questions.",
    ),
    _t(
        "admin.export",
        _A,
        "Everything I have saved about you (profile):\n{data}",
        data=Slot.DATA,
    ),
    _t(
        "admin.explain_source",
        _A,
        "I can't explain what a source means: a made-up explanation could be wrong in ways I "
        "can't check. I can show the source in full (say 'show source'), show the original "
        "Hebrew, list catalogued commentaries ('commentaries'), show recorded differing "
        "opinions, or prepare the question for your rabbi.",
    ),
    _t(
        "admin.quiz_need_two",
        _A,
        "I need a question with at least two passages first. Ask me something, then say "
        "'quiz me on today's learning'.",
    ),
    _t("admin.quiz_correct", _A, "Correct."),
    _t(
        "admin.quiz_wrong",
        _A,
        "Not quite - the answer was {letter}. Say 'show source' to re-read it.",
        letter=Slot.ECHO,
    ),
    _t("admin.rabbi_brief", _A, "{lines}", lines=Slot.BLOCK),
    # onboarding ----------------------------------------------------------------------------------
    _t("onboarding.consent", _O, CONSENT_PROMPT),
    _t(
        "onboarding.declined",
        _O,
        "No problem. I won't save anything. You can still ask me questions, and say 'change "
        "preferences' whenever you like.",
    ),
    *(_t(f"onboarding.step.{k}", _O, v) for k, v in STEP_PROMPTS.items()),
    _t(
        "onboarding.custom_confirm",
        _O,
        "I didn't recognise that. Shall I record your wording exactly as: {wording} ? Reply YES "
        "to record it as written, or NO to answer again.",
        wording=Slot.ECHO,
    ),
    _t("onboarding.style_retry", _O, "Please say 'short' or 'detailed' (or 'skip')."),
    # profile -------------------------------------------------------------------------------------
    _t("profile.show", _P, "{lines}", lines=Slot.BLOCK),
    _t(
        "profile.none",
        _P,
        "I have no saved profile for you. Say 'change preferences' to set one up.",
    ),
    _t(
        "profile.which_part",
        _P,
        "{lines}\n\nWhich part would you like to change? (tradition, community, rabbi, customs, "
        "language, style)",
        lines=Slot.BLOCK,
    ),
    _t("profile.confirm", _P, "{lines}", lines=Slot.BLOCK),
    _t(
        "profile.saved",
        _P,
        "Saved. I'll use this only to tailor what I show you. Say 'show my profile', 'change "
        "preferences', 'export my data' or 'delete my information' any time.",
    ),
    _t(
        "profile.which_field",
        _P,
        "Which part should I change? (tradition, community, rabbi, customs, language, style)",
    ),
    _t(
        "profile.pick_retry",
        _P,
        "Please name the part: tradition, community, rabbi, customs, language or style.",
    ),
    _t(
        "profile.edit_no_profile",
        _P,
        "I have no saved profile for you, so there is nothing to edit. Say 'change preferences' "
        "to set one up (it needs your consent first).",
    ),
    _t(
        "profile.edit_refused",
        _P,
        "I changed nothing: {reason}. Say 'show my profile' to check.",
        reason=Slot.ECHO,
    ),
    _t("profile.edit_done", _P, "Done.\n{lines}", lines=Slot.BLOCK),
    # clarifying ----------------------------------------------------------------------------------
    _t(
        "clarify.intent",
        _C,
        "Is this about a real situation you are facing now, or are you learning about it in "
        "general? (real / learning)",
    ),
    _t("clarify.ask", _C, "{prompt}", prompt=Slot.PROMPT),
    _t(
        "clarify.hand_to_rabbi",
        _C,
        "I can't be sure about the details this depends on, and I won't guess. A rabbi should "
        "answer this. Say 'prepare this question for my rabbi' and I'll write up a short summary "
        "you can send.",
    ),
    # source catalog ------------------------------------------------------------------------------
    _t(
        "catalog.no_commentary",
        _S,
        "No commentary is catalogued for these texts in my library (that doesn't mean none "
        "exists).",
    ),
    _t(
        "catalog.commentary",
        _S,
        "Catalogued commentary (references only):\n{lines}",
        lines=Slot.BLOCK,
    ),
    _t(
        "catalog.no_opinions",
        _S,
        "I have no recorded differing opinions for these texts. That does NOT mean there are "
        "none - my records are incomplete. A rabbi can tell you more.",
    ),
    _t(
        "catalog.relationships",
        _S,
        "Recorded relationships (not verified rulings unless marked RABBINIC_APPROVED):\n{lines}",
        lines=Slot.BLOCK,
    ),
    # quotation -----------------------------------------------------------------------------------
    _t(
        "quiz.question",
        _Q,
        "Quick check - which passage begins with: “{quote}” ?\n{options}\nReply A, B or C. "
        "(This only tests recall of what we looked at.)",
        quote=Slot.QUOTE,
        options=Slot.BLOCK,
    ),
]

TEMPLATES: dict[str, DialogTemplate] = {t.id: t for t in _LIST}
if len(TEMPLATES) != len(_LIST):
    raise RuntimeError("duplicate dialog template id")

# ---- rendering ----------------------------------------------------------------------------

_CTRL = re.compile("[\\x00-\\x1f\\x7f\\u2028\\u2029]")
_BIDI_ZW = re.compile("[\\u200b-\\u200f\\u202a-\\u202e\\u2060\\u2066-\\u2069\\ufeff]")
_CURLY = re.compile("[\\u201c\\u201d\\u201e\\u201f]")
_WS = re.compile(r"\s+")
ECHO_LIMIT = 160
REF_LIMIT = 200
BLOCK_MAX_LINES = 40
BLOCK_LINE_LIMIT = 400
DATA_LIMIT = 3000
WITHHELD = "[text withheld]"


def _clean(s: str, limit: int) -> str:
    s = unicodedata.normalize("NFC", s)
    s = _CURLY.sub("", _BIDI_ZW.sub("", s))
    s = _WS.sub(" ", _CTRL.sub(" ", s)).strip()
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def _echo(v: object, limit: int = ECHO_LIMIT) -> str:
    if not isinstance(v, str):
        raise DialogError("echo slot must be text")
    s = _clean(v, limit)
    return WITHHELD if has_authority_claim(s) else s


def _ref(v: object) -> str:
    if not isinstance(v, str) or not v.strip() or len(v) > REF_LIMIT:
        raise DialogError("reference slot invalid")
    if _CTRL.search(v) or _CURLY.search(v) or _BIDI_ZW.search(v):
        raise DialogError("reference slot contains forbidden characters")
    return v.strip()


def _block(v: object) -> str:
    if isinstance(v, str) or not isinstance(v, Sequence):
        raise DialogError("block slot must be a list of lines")
    if len(v) > BLOCK_MAX_LINES:
        raise DialogError("block slot too long")
    lines = []
    for item in v:
        if not isinstance(item, str):
            raise DialogError("block lines must be text")
        # a block line may carry a leading bullet and is bounded; it is never free prose
        c = _CTRL.sub(" ", _BIDI_ZW.sub("", _CURLY.sub("", item)))
        c = _WS.sub(" ", c).strip()
        if len(c) > BLOCK_LINE_LIMIT:
            c = c[: BLOCK_LINE_LIMIT - 1].rstrip() + "…"
        lines.append(WITHHELD if has_authority_claim(c) else c)
    return "\n".join(lines)


def _data(v: object) -> str:
    if not isinstance(v, str) or len(v) > DATA_LIMIT:
        raise DialogError("data slot invalid or too long")
    return _CURLY.sub("", _BIDI_ZW.sub("", re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", v)))


def render(
    template_id: str,
    params: Mapping[str, Any],
    *,
    quote: str | None = None,
    trusted_prompts: frozenset[str] | None = None,
) -> str:
    """Render ``template_id``. ``trusted_prompts=None`` skips the PROMPT trust check (display
    only); the authorizer always passes its registered set."""
    t = TEMPLATES.get(template_id)
    if t is None:
        raise DialogError(f"unknown dialog template {template_id!r}")
    given = set(params)
    wanted = {n for n, k in t.slots.items() if k is not Slot.QUOTE}
    if given != wanted:
        raise DialogError(f"slots {sorted(given)} do not match template slots {sorted(wanted)}")
    values: dict[str, str] = {}
    for name, kind in t.slots.items():
        if kind is Slot.QUOTE:
            if not quote:
                raise DialogError("a quotation template requires a verified quote")
            values[name] = quote
            continue
        v = params[name]
        if kind is Slot.ECHO:
            values[name] = _echo(v)
        elif kind is Slot.REF:
            values[name] = _ref(v)
        elif kind is Slot.INT:
            if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 1_000_000:
                raise DialogError("int slot invalid")
            values[name] = str(v)
        elif kind is Slot.BLOCK:
            values[name] = _block(v)
        elif kind is Slot.DATA:
            values[name] = _data(v)
        else:  # PROMPT
            if not isinstance(v, str):
                raise DialogError("prompt slot must be text")
            if trusted_prompts is not None and v not in trusted_prompts:
                raise DialogError("clarifying prompt is not on the trusted list")
            values[name] = v
    text = t.body
    for name, val in values.items():
        text = text.replace("{" + name + "}", val)
    return text
