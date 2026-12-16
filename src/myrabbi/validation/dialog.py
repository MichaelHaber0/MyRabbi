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
    # Deterministic calendar/zmanim/learning-pointer facts from ``myrabbi.hebcal`` plus the user's
    # own stored bookmarks/plans/settings. No religious explanation, no ruling.
    CALENDAR = "calendar"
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
        DialogCategory.CALENDAR,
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
    "I can help you research Torah sources and look up calendar pointers. Try:\n"
    "- ask a question, or give a reference (e.g. a verse or page)\n"
    "- 'show source' / 'original Hebrew' / 'explain source'\n"
    "- 'what does my tradition say' / 'show different opinions'\n"
    "- 'quiz me on today's learning'\n"
    "- 'prepare this question for my rabbi' / 'prep my question'\n"
    "- calendar: 'parasha', 'daf yomi', 'today's learning', 'date', 'zmanim', 'when is Chanukah', "
    "'upcoming holidays' (add 'tomorrow' or 'next week', or follow up with 'and tomorrow?')\n"
    "- 'location Jerusalem' / 'convention ...' / 'my settings'\n"
    "- 'remind me about the daf' (opt-in only; 'stop reminders' any time)\n"
    "- 'bookmark this' / 'my bookmarks' / 'start a daf yomi plan' / 'done'\n"
    "- 'change preferences' / 'show my profile' / 'export my data'\n"
    "- 'add authority ...' / 'remove authority ...' / 'my rabbi is ...' / 'remove my rabbi'\n"
    "- 'delete my information' / 'withdraw consent'\n"
    "I am not a rabbi. I don't give rulings or a personal psak, and when I can't be sure I say so "
    "instead of guessing. For a practical decision, ask your rabbi.\n"
    "In an emergency, call your local emergency number now - don't wait for me."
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

_A, _O, _C, _P, _S, _Q, _K = (
    DialogCategory.ADMINISTRATIVE,
    DialogCategory.ONBOARDING,
    DialogCategory.CLARIFYING,
    DialogCategory.PROFILE,
    DialogCategory.SOURCE_CATALOG,
    DialogCategory.QUOTATION,
    DialogCategory.CALENDAR,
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
    # calendar / learning features (conversation/features.py) -----------------------------------
    _t(
        "feat.daily",
        _K,
        "Learning pointers for {date} ({basis}):\n{lines}\nThese are pointers only - not "
        "teaching and not a ruling. Say 'bookmark this' to save them or 'start a plan'.",
        date=Slot.ECHO,
        basis=Slot.ECHO,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.parasha",
        _K,
        "Torah portion for the Shabbat of {shabbat} ({calendar}): {name}.\nA calendar pointer "
        "only - not teaching and not a ruling.",
        shabbat=Slot.ECHO,
        calendar=Slot.ECHO,
        name=Slot.ECHO,
    ),
    _t(
        "feat.parasha_diff",
        _K,
        "The Shabbat of {shabbat} is read differently in Israel and in the diaspora:\n{lines}\n"
        "Say 'location <city>' and I will use yours. A calendar pointer only - not teaching and "
        "not a ruling.",
        shabbat=Slot.ECHO,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.parasha_holiday",
        _K,
        "The Shabbat of {shabbat} ({calendar}) has a festival reading instead of a weekly Torah "
        "portion. A calendar pointer only.",
        shabbat=Slot.ECHO,
        calendar=Slot.ECHO,
    ),
    _t(
        "feat.daf",
        _K,
        "Daf Yomi (Bavli) for {date}: {daf}. Cycle {cycle}, day {day} of the cycle.\nA pointer to "
        "the page only - not its content.",
        date=Slot.ECHO,
        daf=Slot.ECHO,
        cycle=Slot.INT,
        day=Slot.INT,
    ),
    _t(
        "feat.daf_none",
        _K,
        "Daf Yomi began on 11 September 1923, so I have no daf for {date}.",
        date=Slot.ECHO,
    ),
    _t(
        "feat.date",
        _K,
        "{weekday} {gregorian} ({basis}) is {hebrew} by the Hebrew calendar.\nThe Hebrew day "
        "begins at nightfall, so after dark it is already the next Hebrew date.\nHolidays and "
        "fasts I track on this date ({calendar}):\n{lines}",
        weekday=Slot.ECHO,
        gregorian=Slot.ECHO,
        basis=Slot.ECHO,
        hebrew=Slot.ECHO,
        calendar=Slot.ECHO,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.holiday_next",
        _K,
        "{name}: begins on {date} ({weekday}), {hebrew}.\nThe Hebrew day begins the evening "
        "before, so the observance starts at the preceding nightfall.\n{lines}",
        name=Slot.ECHO,
        date=Slot.ECHO,
        weekday=Slot.ECHO,
        hebrew=Slot.ECHO,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.holiday_today",
        _K,
        "Today ({date}) is {name} ({calendar}).",
        date=Slot.ECHO,
        name=Slot.ECHO,
        calendar=Slot.ECHO,
    ),
    _t(
        "feat.holiday_none",
        _K,
        "I don't have a date for that in the next {days} days.",
        days=Slot.INT,
    ),
    _t(
        "feat.holiday_unknown",
        _K,
        "I couldn't tell which holiday you mean. I track:\n{lines}",
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.upcoming",
        _K,
        "Coming up in the next {days} days ({calendar}):\n{lines}\nThe Hebrew day begins the "
        "evening before.",
        days=Slot.INT,
        calendar=Slot.ECHO,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.holiday_diff",
        _K,
        "{name} falls differently in Israel and in the diaspora:\n{lines}\nSay 'location "
        "<city>' and I will use yours. The Hebrew day begins the evening before.",
        name=Slot.ECHO,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.zmanim",
        _K,
        "Zmanim for {place} on {date}.\nConvention used: {convention}\n{details}\n{lines}\n"
        "Times are computed by software from this convention and rounded to the minute in the "
        "stricter direction (deadlines earlier, start times later). This is not a ruling: which "
        "convention applies to you is for you and your rabbi to decide.",
        place=Slot.ECHO,
        date=Slot.ECHO,
        convention=Slot.ECHO,
        details=Slot.BLOCK,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.zmanim_unavailable",
        _K,
        "I could not compute those times reliably for that place and date, so I'm giving none.",
    ),
    _t("feat.unavailable", _K, "I couldn't work that out reliably, so I won't guess."),
    _t(
        "feat.ask_location",
        _C,
        "To answer for your place I need your location - I never guess it. Tell me a city "
        "({cities}) like 'location Jerusalem', or send coordinates and a time zone like "
        "'location 40.71 -74.00 America/New_York'.",
        cities=Slot.ECHO,
    ),
    _t(
        "feat.location_unknown",
        _C,
        "I don't know that place. I know: {cities}. For anywhere else send coordinates and a "
        "time zone, like 'location 40.71 -74.00 America/New_York'.",
        cities=Slot.ECHO,
    ),
    _t(
        "feat.ask_convention",
        _C,
        "Zmanim depend on a convention: how dawn, nightfall, the halachic hour and candle "
        "lighting are defined. I won't choose one for you. Reply with a number or a name:\n"
        "{lines}\nThese are engineering drafts, not rulings. If you are unsure which applies to "
        "you, ask your rabbi.",
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.convention_unknown",
        _C,
        "I don't have a convention by that name. Choose one:\n{lines}",
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.followup_none",
        _C,
        "I'm not sure what you are following up on. Ask the full question, for example 'what is "
        "the parasha' or 'zmanim'.",
    ),
    _t(
        "feat.multi_which",
        _C,
        "I see {n} separate questions. I'll take them one at a time - which first?\n{lines}\n"
        "Reply with its number. Say 'next' afterwards to continue with the others.",
        n=Slot.INT,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.multi_retry",
        _C,
        "Please reply with the number of the question to take first (1 to {n}).",
        n=Slot.INT,
    ),
    _t(
        "feat.remind_which",
        _C,
        "Which reminders would you like? Say for example 'remind me about the daf', 'remind me "
        "about the parasha', 'remind me about candle lighting', 'remind me about holidays' or "
        "'remind me about fasts'. Reminders are off unless you opt in.",
    ),
    _t(
        "feat.remind_confirm",
        _C,
        "Reminders are strictly opt-in. Opt in to {category} reminders? At most {cap} a day, "
        "around {time} {tz} local time, none during quiet hours or on Shabbat and Yom Tov. Reply "
        "YES to opt in, or anything else to cancel. Say 'stop reminders' any time.",
        category=Slot.ECHO,
        cap=Slot.INT,
        time=Slot.ECHO,
        tz=Slot.ECHO,
    ),
    _t(
        "feat.need_consent",
        _A,
        "To save that for you I need your OK to store details (private, deletable any time with "
        "'delete my information'). Say 'change preferences' to give it. Until then I can still "
        "answer one-off questions.",
    ),
    _t(
        "feat.location_set",
        _A,
        "Location set to {place} and saved privately. Say 'forget my location' to remove it, or "
        "'my settings' to see what I keep.",
        place=Slot.ECHO,
    ),
    _t(
        "feat.location_set_temp",
        _A,
        "Location set to {place} for this chat only (about 30 minutes); nothing was saved. "
        "Coordinates you type are never saved.",
        place=Slot.ECHO,
    ),
    _t("feat.location_forgotten", _A, "Done. I forgot your location."),
    _t(
        "feat.convention_set",
        _A,
        "Convention set to {name}:\n{lines}\nI will name it in every zmanim reply. Say 'my "
        "settings' to see what I keep.",
        name=Slot.ECHO,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.settings",
        _A,
        "What I hold for you:\n{lines}\nAnything saved is private to you; 'delete my "
        "information' erases all of it.",
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.remind_on_plan",
        _A,
        "Opted in to {category} reminders. A plan for the next {days} days has {n} reminder(s). "
        "This is a plan only: nothing is sent until the operator turns on a verified zero-cost "
        "sending channel. Say 'stop reminders' any time.",
        category=Slot.ECHO,
        days=Slot.INT,
        n=Slot.INT,
    ),
    _t(
        "feat.remind_on_nochannel",
        _A,
        "Opted in to {category} reminders, but no verified zero-cost sending channel is enabled, "
        "so nothing is planned or sent for now. Say 'stop reminders' any time.",
        category=Slot.ECHO,
    ),
    _t("feat.remind_cancelled", _A, "Okay, no reminders were set up."),
    _t("feat.remind_off", _A, "Done. {category} reminders are off.", category=Slot.ECHO),
    _t("feat.remind_off_all", _A, "Done. All reminders are off."),
    _t("feat.remind_none", _A, "You have no reminders on."),
    _t(
        "feat.remind_list",
        _A,
        "Reminders you opted in to:\n{lines}\nSay 'stop reminders' to turn them off.",
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.bookmark_added",
        _A,
        "Saved bookmark {id}: {label}.\nSay 'my bookmarks' to list them or 'remove bookmark {id}'.",
        id=Slot.ECHO,
        label=Slot.ECHO,
    ),
    _t(
        "feat.bookmark_exists",
        _A,
        "That is already saved as {id}: {label}.",
        id=Slot.ECHO,
        label=Slot.ECHO,
    ),
    _t(
        "feat.bookmark_none_to_save",
        _A,
        "There is nothing to bookmark yet. Ask for the parasha, the daf or a source first, then "
        "say 'bookmark this'.",
    ),
    _t(
        "feat.bookmark_full",
        _A,
        "You have the maximum of {n} bookmarks. Remove one first ('remove bookmark <id>').",
        n=Slot.INT,
    ),
    _t("feat.bookmark_list", _A, "Your bookmarks:\n{lines}", lines=Slot.BLOCK),
    _t("feat.bookmark_empty", _A, "You have no bookmarks."),
    _t("feat.bookmark_removed", _A, "Removed bookmark {id}.", id=Slot.ECHO),
    _t(
        "feat.bookmark_missing",
        _A,
        "I have no bookmark with that id. Say 'my bookmarks' to see yours.",
    ),
    _t(
        "feat.plan_ask_kind",
        _A,
        "Which plan: Daf Yomi (one page a day) or the weekly parasha? Say 'start a daf yomi "
        "plan' or 'start a parasha plan'.",
    ),
    _t(
        "feat.plan_started",
        _A,
        "Study plan {id} started: {kind}, from {date}. Say 'plan today' for today's pointer and "
        "'done' when you've learned it. Pointers only - I don't teach or rule.",
        id=Slot.ECHO,
        kind=Slot.ECHO,
        date=Slot.ECHO,
    ),
    _t(
        "feat.plan_exists",
        _A,
        "You already have study plan {id}. Say 'stop plan' first if you want a different one.",
        id=Slot.ECHO,
    ),
    _t(
        "feat.plan_today",
        _A,
        "Plan {id} ({kind}) for {date}: {pointer}. Days marked done so far: {n}.",
        id=Slot.ECHO,
        kind=Slot.ECHO,
        date=Slot.ECHO,
        pointer=Slot.ECHO,
        n=Slot.INT,
    ),
    _t(
        "feat.plan_done",
        _A,
        "Marked {date} as done for plan {id}. Days marked done so far: {n}.",
        date=Slot.ECHO,
        id=Slot.ECHO,
        n=Slot.INT,
    ),
    _t(
        "feat.plan_done_again",
        _A,
        "{date} is already marked for plan {id}. Days marked done: {n}.",
        date=Slot.ECHO,
        id=Slot.ECHO,
        n=Slot.INT,
    ),
    _t(
        "feat.plan_status",
        _A,
        "Plan {id} ({kind}) started {date}. Days marked done: {n}. Last marked: {last}.",
        id=Slot.ECHO,
        kind=Slot.ECHO,
        date=Slot.ECHO,
        n=Slot.INT,
        last=Slot.ECHO,
    ),
    _t(
        "feat.plan_none",
        _A,
        "You have no study plan. Say 'start a daf yomi plan' or 'start a parasha plan'.",
    ),
    _t("feat.plan_stopped", _A, "Done. Plan {id} is deleted.", id=Slot.ECHO),
    _t(
        "feat.bookmarks_added",
        _A,
        "Saved {n} bookmark(s):\n{lines}\nSay 'my bookmarks' to list them.",
        n=Slot.INT,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.multi",
        _A,
        "I found {n} separate questions:\n{lines}\nCalendar pointers only - not teaching and "
        "not a ruling.",
        n=Slot.INT,
        lines=Slot.BLOCK,
    ),
    _t(
        "feat.multi_too_many",
        _C,
        "That is more than {n} questions at once. Please send up to {n} at a time.",
        n=Slot.INT,
    ),
    _t(
        "feat.prep_need_question",
        _A,
        "Send me the question first, then say 'prep my question' and I'll ask only for the "
        "details that are missing.",
    ),
    _t(
        "feat.prep_done",
        _C,
        "Details noted so far:\n{lines}\nI make no ruling on this. Say 'prepare this question "
        "for my rabbi' for a summary you can send.",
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
