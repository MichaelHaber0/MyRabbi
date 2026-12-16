"""Natural-text command parsing for the conversation features. Pure, deterministic, no I/O.

Design rules (fail toward the existing safe path):

* A message is a *feature command* only if it matches a narrow lexicon. Anything else returns
  ``None`` and flows on to the normal question pipeline.
* Information commands (parasha, daf, date, zmanim, holidays, daily learning) are accepted only for
  SHORT messages that carry no practical-question marker ("can I", "permitted", "kosher" ...). A
  practical question that merely mentions a zman or a holiday is never answered from a table.
* Transliteration variants are normalised (``parshas``, ``parashat``, ``dafyomi``, ``daf hayomi``,
  ``zemanim`` ...) and the Hebrew spellings are recognised. Hebrew points and apostrophe variants are
  stripped first.
* The parser returns a :class:`Command`; it never stores or echoes the text.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from functools import lru_cache
from zoneinfo import available_timezones

from myrabbi.conversation import feature_data as fd
from myrabbi.hebcal.holidays import Holiday

MAX_INFO_WORDS = 12
MAX_OFFSET_DAYS = 3650
MIN_DATE = date(1923, 9, 11)  # Daf Yomi epoch; earlier dates are refused by the calendar anyway
MAX_DATE = date(2200, 12, 31)


class Kind(StrEnum):
    # information (stateless, deterministic)
    DAILY = "daily"
    PARASHA = "parasha"
    DAF = "daf"
    DATE = "date"
    ZMANIM = "zmanim"
    HOLIDAY = "holiday"
    UPCOMING = "upcoming"
    # settings
    SET_LOCATION = "set-location"
    FORGET_LOCATION = "forget-location"
    SET_CONVENTION = "set-convention"
    SETTINGS = "settings"
    # reminders (opt-in)
    REMIND_ADD = "remind-add"
    REMIND_STOP = "remind-stop"
    REMIND_LIST = "remind-list"
    # bookmarks / plans
    BOOKMARK_ADD = "bookmark-add"
    BOOKMARK_LIST = "bookmark-list"
    BOOKMARK_REMOVE = "bookmark-remove"
    PLAN_START = "plan-start"
    PLAN_TODAY = "plan-today"
    PLAN_DONE = "plan-done"
    PLAN_STATUS = "plan-status"
    PLAN_STOP = "plan-stop"
    # conversation
    PREP = "prep"
    HELP = "help"
    FOLLOWUP = "followup"
    NEXT = "next"


INFO_KINDS = frozenset(
    {Kind.DAILY, Kind.PARASHA, Kind.DAF, Kind.DATE, Kind.ZMANIM, Kind.HOLIDAY, Kind.UPCOMING}
)
# Kinds whose answer can follow "and tomorrow?" (they take a day).
DAY_KINDS = frozenset({Kind.DAILY, Kind.PARASHA, Kind.DAF, Kind.DATE, Kind.ZMANIM})


@dataclass(frozen=True, slots=True)
class When:
    """A day reference. Exactly one of ``offset`` / ``on`` / ``weekday`` is set.

    ``weekday`` (Monday=0 .. Sunday=6): the first such day on or after today, or - with ``strict``
    ("next friday") - strictly after today.
    """

    offset: int | None = None
    on: date | None = None
    weekday: int | None = None
    strict: bool = False

    def resolve(self, today: date) -> date | None:
        """The civil date, or ``None`` if it is out of the supported range."""
        if self.offset is not None:
            if abs(self.offset) > MAX_OFFSET_DAYS:
                return None
            d = today + timedelta(days=self.offset)
        elif self.on is not None:
            d = self.on
        elif self.weekday is not None:
            delta = (self.weekday - today.weekday()) % 7
            d = today + timedelta(days=delta if delta or not self.strict else 7)
        else:
            return None
        return d if MIN_DATE <= d <= MAX_DATE else None


@dataclass(frozen=True, slots=True)
class Command:
    kind: Kind
    arg: str | None = None  # holiday key / reminder category / convention name / id ...
    when: When | None = None
    topic: Kind | None = None  # FOLLOWUP: the information kind named in the follow-up


# ---- normalisation ----------------------------------------------------------------------------

_HEB_POINTS = re.compile("[֑-ׇֽֿׁׂׅׄ]")
_KEEP = re.compile(r"[^\w\s\-:/.,]")


def lex(text: str) -> str:
    """Lower-cased, point-free, apostrophe-free, punctuation-light form used for matching."""
    t = unicodedata.normalize("NFKC", text)
    t = _HEB_POINTS.sub("", t)
    t = t.replace("׳", "'").replace("״", '"').replace("’", "'").replace("`", "'")
    t = t.casefold().replace("'", "")
    t = _KEEP.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip(" .,;:-")
    return t


# ---- lexicon ----------------------------------------------------------------------------------

_PARASHA = re.compile(
    r"\b(?:par(?:a)?sh(?:a|ah|at|as|os)?|sedra|sidra|torah portion|weekly portion|"
    r"weekly reading|weekly torah reading)\b|פרשה|פרשת|הפרשה"
)
_DAF = re.compile(
    r"\bdaf\s*(?:ha)?\s*yomi\b|\bdafyomi\b|\bdaf\b|\bpage of the day\b|דף יומי|דף היומי|הדף היומי"
)
_ZMANIM = re.compile(
    r"\b(?:zmanim|zemanim|zmanei|zmaneh|halachic times|prayer times|davening times|"
    r"candle ?lighting|candles|sof zman|latest shema|shema time|sunrise|sunset|tzeit|tzais|"
    r"nightfall|alot|alos|plag|mincha gedola|(?:shabbat|shabbos) (?:times|starts?|ends?|begins?)|"
    r"when does (?:shabbat|shabbos) (?:start|begin|end))\b|זמנים|זמני|הדלקת נרות|צאת הכוכבים|שקיעה|זריחה"
)
_DATE = re.compile(
    r"\b(?:hebrew|jewish) date\b|\bwhats (?:the |todays )?date\b|\bwhat is (?:the |todays )?date\b|"
    r"\btodays date\b|\bwhat day is (?:it|today)\b|^(?:the )?date(?: today)?$|^(?:whats |what is )?today$|\bis (?:it|today) (?:a )?(?:shabbat|shabbos|"
    r"holiday|yom tov|a fast|fast day)\b|\bdate today\b|תאריך עברי|התאריך|איזה יום"
)
_DAILY = re.compile(
    r"\b(?:todays|daily) learning\b|\bwhat (?:should i|do i|to) learn today\b|"
    r"\blearning (?:for )?today\b|\bmy learning today\b|\bdaily (?:pointers?|study)\b|לימוד יומי"
)
_UPCOMING = re.compile(
    r"\b(?:upcoming|next|coming) (?:jewish )?(?:holidays?|chagim|chag|yom tov|yomim tovim|fasts?)\b|"
    r"\bwhat holidays? (?:are )?(?:coming|upcoming|this month|next)\b|\bjewish calendar\b|"
    r"\bholidays? this month\b|\bcalendar\b|חגים"
)
_PRACTICAL_GUARD = re.compile(
    r"\b(?:permitted|forbidden|allowed|assur|mutar|kosher|treif|can i|may i|should i|must i|"
    r"do i have to|am i allowed|is it ok|is it okay|is it permissible|psak|pasken|ruling|"
    r"what does .{0,30} say|according to|opinion of|source for)\b"
)

_ORDINALS = {
    "1": 0,
    "one": 0,
    "first": 0,
    "1st": 0,
    "2": 1,
    "two": 1,
    "second": 1,
    "2nd": 1,
    "3": 2,
    "three": 2,
    "third": 2,
    "3rd": 2,
    "4": 3,
    "four": 3,
    "fourth": 3,
    "4th": 3,
}


def ordinal(text: str) -> int | None:
    """0-based index named by "2", "second", "number 2", "the first one" ..., else ``None``."""
    m = lex(text)
    m = re.sub(r"^(?:number|no|question|the|option)\s+", "", m)
    m = re.sub(r"\s+(?:one|please|first)$", "", m) if m not in _ORDINALS else m
    return _ORDINALS.get(m.strip())


# ---- when -------------------------------------------------------------------------------------

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_WD = "monday|tuesday|wednesday|thursday|friday|saturday|sunday|shabbat|shabbos|shabbes"
_WHEN_PATTERNS: tuple[tuple[re.Pattern[str], When | str], ...] = (
    (re.compile(r"\bday after tomorrow\b"), When(offset=2)),
    (re.compile(r"\bday before yesterday\b"), When(offset=-2)),
    (re.compile(r"\btomorrow\b|\bמחר\b"), When(offset=1)),
    (re.compile(r"\byesterday\b|\bאתמול\b"), When(offset=-1)),
    (re.compile(r"\btoday\b|\btonight\b|\bהיום\b"), When(offset=0)),
    (re.compile(r"\bnext week\b"), When(offset=7)),
    (re.compile(r"\blast week\b"), When(offset=-7)),
    (re.compile(r"\bnext (?:" + _WD + r")\b"), "strict"),
    (re.compile(r"\b(?:this |coming |upcoming |on )?(?:" + _WD + r")\b"), "plain"),
)
_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "shabbat": 5,
    "shabbos": 5,
    "shabbes": 5,
    "sunday": 6,
}
# Time words the parser does NOT understand. If one is left over after the day reference was
# removed, the message is not treated as a calendar query (it would otherwise be silently answered
# for the wrong day).
_UNPARSED_TIME = re.compile(
    r"\b(?:january|february|march|april|june|july|august|september|october|november|december|"
    r"jan|feb|apr|jun|jul|aug|sep|sept|oct|nov|dec|month|year|weekend|morning|afternoon|"
    r"evening|night|erev|motzei|motzaei|before|after|until|till|monday|tuesday|wednesday|"
    r"thursday|friday|sunday|\d{1,2}(?:st|nd|rd|th)|am|pm|yesterday|tomorrow|today)\b"
)
_IN_DAYS = re.compile(r"\bin (\d{1,4}) days?\b")
_DAYS_AGO = re.compile(r"\b(\d{1,4}) days? ago\b")


def extract_when(m: str) -> tuple[When | None, str]:
    """Find a day reference in lexed text; return it and the text with it removed."""
    iso = _ISO.search(m)
    if iso is not None:
        try:
            d = date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            return When(on=date.max), m  # an impossible date: resolves to None, refused later
        return When(on=d), (m[: iso.start()] + " " + m[iso.end() :]).strip()
    for rx, w in ((_IN_DAYS, 1), (_DAYS_AGO, -1)):
        mm = rx.search(m)
        if mm is not None:
            return When(offset=w * int(mm.group(1))), (m[: mm.start()] + m[mm.end() :]).strip()
    for pat, wv in _WHEN_PATTERNS:
        mm = pat.search(m)
        if mm is None:
            continue
        rest = re.sub(r"\s+", " ", m[: mm.start()] + " " + m[mm.end() :]).strip()
        if isinstance(wv, When):
            return wv, rest
        day = next(w for w in mm.group(0).split() if w in _WEEKDAYS)
        return When(weekday=_WEEKDAYS[day], strict=wv == "strict"), rest
    return None, m


# ---- places and conventions -------------------------------------------------------------------

_COORDS = re.compile(
    r"^(-?\d{1,3}(?:\.\d+)?)\s*[, ]\s*(-?\d{1,3}(?:\.\d+)?)\s+([a-z][a-z_]*(?:/[a-z_\-+0-9]+){1,2})$",
    re.I,
)


@lru_cache(maxsize=1)
def _tz_map() -> dict[str, str]:
    return {z.casefold(): z for z in available_timezones()}


@dataclass(frozen=True, slots=True)
class PlaceSpec:
    """A user-named place: a catalogued city OR explicit coordinates (never persisted)."""

    city_id: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    tzid: str | None = None


def resolve_place(raw: str) -> PlaceSpec | None:
    s = raw.strip().strip(".!?")
    c = fd.city_by_name(lex(s))
    if c is not None:
        return PlaceSpec(city_id=c.city_id)
    m = _COORDS.match(" ".join(s.replace("−", "-").split()))
    if m is None:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    tz = _tz_map().get(m.group(3).casefold())
    if tz is None:
        return None
    return PlaceSpec(latitude=lat, longitude=lon, tzid=tz)


# ---- command patterns -------------------------------------------------------------------------

_HELP_EXACT = frozenset(
    {
        "what can you do",
        "what do you do",
        "how does this work",
        "how do i use this",
        "who are you",
        "what are you",
        "are you a rabbi",
        "can you help me",
        "can you help",
        "what are your commands",
        "עזרה",
        "מי אתה",
    }
)
_LOC_FORGET = re.compile(r"^(?:forget|clear|delete|remove) (?:my )?location$")
_LOC_EXPLICIT = re.compile(
    r"^(?:(?:set|change|update) (?:my )?location(?: to)?|my location(?: is| to)?|location(?: is)?)"
    r"\s*:?\s*(.+)$"
)
_LOC_IN = re.compile(r"^(?:i am in|im in|i live in|im located in|i am located in)\s+(.+)$")
_CONV_SET = re.compile(
    r"^(?:(?:set|use|change|choose|pick) (?:my )?)?convention(?: is| to)?\s*:?\s*([a-z0-9\-. ]+)$|"
    r"^my convention is\s+([a-z0-9\-. ]+)$|^use convention\s+([a-z0-9\-. ]+)$"
)
_SETTINGS = re.compile(
    r"^(?:my |show |show my |view )?(?:saved )?settings$|^what do you have saved$"
)
_REMIND_STOP = re.compile(
    r"^(?:stop|cancel|turn off|disable|end|unsubscribe(?: me)?(?: from)?|no more|remove) "
    r"(?:all |my )?reminders?(?: for| about)?\s*(.*)$|^unsubscribe$|^stop reminding me\s*(.*)$"
)
_REMIND_LIST = re.compile(r"^(?:my |show |show my |list |list my )reminders?$|^reminders? status$")
_REMIND_ADD = re.compile(
    r"^(?:please )?(?:remind me|set (?:up )?(?:a )?reminders?|reminders?|"
    r"i want reminders?|send me reminders?|opt me in to reminders?|subscribe(?: me)?)"
    r"(?: to| about| of| for| on)?\s*(.*)$"
)
_BM_ADD = re.compile(
    r"^(?:please )?(?:bookmark|save|star|pin)(?: this| that| it| the last one)?(?: for later)?$"
)
_BM_LIST = re.compile(r"^(?:my |show |show my |list |list my )?(?:bookmarks?|saved items)$")
_BM_REMOVE = re.compile(
    r"^(?:remove|delete|drop) bookmark(?: id)?\s*(?P<id>[a-z0-9\-]+)?$|^unbookmark\s*(?P<id2>\S+)?$"
)
_PLAN_START = re.compile(
    r"^(?:start|begin|create|set up|make|new|i want)(?: me)?(?: a| an| my)?\s*"
    r"(?P<kind>daf yomi|dafyomi|daf hayomi|daf|parasha|parsha|parshas|parashat|weekly|torah portion)?"
    r"\s*(?:study |learning )?plan$|^(?:study|learning) plan$"
)
_PLAN_TODAY = re.compile(
    r"^(?:plan today|todays plan|my plan today|plan for today|what is on my plan)$"
)
_PLAN_DONE = re.compile(
    r"^(?:done|plan done|mark (?:it |today |today as |today as being )?done|done for today|"
    r"i (?:learned|studied|finished|did) today|i did it|finished today)$"
)
_PLAN_STATUS = re.compile(
    r"^(?:my plan|plan status|show (?:my )?plan|plan progress|how am i doing)$"
)
_PLAN_STOP = re.compile(
    r"^(?:stop|end|cancel|delete|remove|drop) (?:my |the )?(?:study |learning )?plan$"
)
_PREP = re.compile(
    r"^(?:please )?(?:help me )?(?:prep|prepare)(?: for)?(?: my| a| the| one)?\s*question(?! for my rabbi)"
    r"(?: for (?:a|the) rabbi)?$|^question prep$|^prep my question$"
)
_NEXT = re.compile(r"^(?:next|next one|next question|continue|and the next one)$")
_FOLLOW_PREFIX = re.compile(
    r"^(?:and|also|what about|how about|and what about|what of|and how about)\s+(.+)$"
)


def _holiday_in(m: str) -> Holiday | None:
    best: tuple[int, Holiday] | None = None
    for alias, hol in fd.HOLIDAY_ALIASES.items():
        hit = re.search(r"(?<![\w])" + re.escape(alias) + r"(?![\w])", m)
        if hit is not None and (best is None or len(alias) > best[0]):
            best = (len(alias), hol)
    return None if best is None else best[1]


def reminder_category(rest: str) -> str | None:
    """Reminder category value named in ``rest`` (lexed), or ``None``. Exactly one must match."""
    hits: set[str] = set()
    if _DAF.search(rest):
        hits.add("daf_yomi")
    if _PARASHA.search(rest):
        hits.add("parasha")
    if _ZMANIM.search(rest) or re.search(r"\bshabbat times\b|\bcandle", rest):
        hits.add("zmanim")
    if re.search(r"\b(?:holidays?|chag|chagim|yom tov)\b", rest):
        hits.add("holiday")
    if re.search(r"\bfasts?\b|\bfast days?\b", rest):
        hits.add("fast_day")
    return next(iter(hits)) if len(hits) == 1 else None


def _info_kinds(m: str) -> list[Kind]:
    out: list[Kind] = []
    if _ZMANIM.search(m):
        out.append(Kind.ZMANIM)
    if _holiday_in(m) is not None:
        out.append(Kind.HOLIDAY)
    if _PARASHA.search(m):
        out.append(Kind.PARASHA)
    if _DAF.search(m):
        out.append(Kind.DAF)
    if _DATE.search(m):
        out.append(Kind.DATE)
    if _DAILY.search(m):
        out.append(Kind.DAILY)
    if _UPCOMING.search(m):
        out.append(Kind.UPCOMING)
    return out


def _parse_info(m: str) -> Command | None:
    if len(m.split()) > MAX_INFO_WORDS or _PRACTICAL_GUARD.search(_DAILY.sub(" ", m)):
        return None
    when, rest = extract_when(m)
    # Digits left over (a page number, a count ...) mean this is not a plain calendar query.
    # Exception: holiday aliases that contain digits ("17 tammuz", "9 av", "10 tevet").
    if re.search(r"\d", rest) and not _ISO.search(m) and _holiday_in(m) is None:
        return None
    if _UNPARSED_TIME.search(re.sub(r"\bthis weeks?\b", " ", rest)):
        return None  # a time reference we do not understand: never answer it for the wrong day
    kinds = _info_kinds(m)
    if not kinds:
        return None
    if Kind.HOLIDAY in kinds and len(kinds) == 1:
        hol = _holiday_in(m)
        return Command(Kind.HOLIDAY, arg=None if hol is None else hol.value, when=when)
    if Kind.UPCOMING in kinds and len(kinds) == 1:
        return Command(Kind.UPCOMING, when=when)
    ks = set(kinds)
    if Kind.ZMANIM in ks:
        return Command(Kind.ZMANIM, when=when)
    if ks == {Kind.PARASHA, Kind.DAF}:
        return Command(Kind.DAILY, when=when)
    if len(ks) == 1:
        return Command(next(iter(ks)), when=when)
    return None  # ambiguous mix: let the normal path (or the multi-question splitter) decide


def _parse_followup(m: str) -> Command | None:
    mm = _FOLLOW_PREFIX.match(m)
    body = mm.group(1) if mm else m
    when, rest = extract_when(body)
    rest = re.sub(r"^(?:the|for|on|at|in)\s+", "", rest).strip()
    rest = re.sub(r"\s+(?:then|too|as well|please|for|on|at|in)$", "", rest).strip()
    topic: Kind | None = None
    if rest:
        if len(rest.split()) > 4:
            return None
        ks = _info_kinds(rest)
        if len(ks) != 1 or ks[0] in (Kind.HOLIDAY, Kind.UPCOMING):
            return None
        topic = ks[0]
    if topic is None and when is None:
        return None
    # a bare day word ("tomorrow?") is only a follow-up when it is (nearly) the WHOLE message
    if mm is None and topic is None and len(m.split()) > 3:
        return None
    if mm is None and topic is not None:
        return None  # a bare topic is parsed as a normal information command instead
    return Command(Kind.FOLLOWUP, when=when, topic=topic)


def parse_command(text: str) -> Command | None:
    """The feature command in ``text``, or ``None`` (the message is not a feature command)."""
    if len(text) > 400:
        return None
    m = lex(text)
    if not m:
        return None
    if m.startswith("quiz") or m.startswith("prepare this question"):
        return None  # existing commands
    if m in _HELP_EXACT:
        return Command(Kind.HELP)
    if _LOC_FORGET.match(m):
        return Command(Kind.FORGET_LOCATION)
    if _SETTINGS.match(m):
        return Command(Kind.SETTINGS)
    if _NEXT.match(m):
        return Command(Kind.NEXT)
    mm = _LOC_EXPLICIT.match(m)
    if mm is not None:
        arg = mm.group(1).strip()
        return Command(Kind.SET_LOCATION, arg=arg) if len(arg.split()) <= 5 else None
    mm = _LOC_IN.match(m)
    if mm is not None:
        arg = mm.group(1).strip()
        return Command(Kind.SET_LOCATION, arg=arg) if resolve_place(arg) is not None else None
    mm = _CONV_SET.match(m)
    if mm is not None:
        name = next(g for g in mm.groups() if g)
        return Command(Kind.SET_CONVENTION, arg=name.strip())
    mm = _REMIND_STOP.match(m)
    if mm is not None:
        rest = next((g for g in mm.groups() if g), "") or ""
        return Command(Kind.REMIND_STOP, arg=reminder_category(rest) if rest.strip() else None)
    if _REMIND_LIST.match(m):
        return Command(Kind.REMIND_LIST)
    mm = _REMIND_ADD.match(m)
    if mm is not None:
        return Command(Kind.REMIND_ADD, arg=reminder_category(mm.group(1)))
    if _BM_ADD.match(m):
        return Command(Kind.BOOKMARK_ADD)
    if _BM_LIST.match(m):
        return Command(Kind.BOOKMARK_LIST)
    mm = _BM_REMOVE.match(m)
    if mm is not None:
        bid = mm.group("id") or mm.group("id2")
        return Command(Kind.BOOKMARK_REMOVE, arg=bid)
    mm = _PLAN_START.match(m)
    if mm is not None:
        raw = (mm.groupdict().get("kind") or "").strip()
        kind = "daf" if raw.startswith("daf") else ("parasha" if raw else None)
        return Command(Kind.PLAN_START, arg=kind)
    if _PLAN_TODAY.match(m):
        return Command(Kind.PLAN_TODAY)
    if _PLAN_DONE.match(m):
        return Command(Kind.PLAN_DONE, arg="bare" if m == "done" else None)
    if _PLAN_STATUS.match(m):
        return Command(Kind.PLAN_STATUS)
    if _PLAN_STOP.match(m):
        return Command(Kind.PLAN_STOP)
    if _PREP.match(m):
        return Command(Kind.PREP)
    if _FOLLOW_PREFIX.match(m):  # "and the daf?" / "what about tomorrow?" inherit the last day
        fu = _parse_followup(m)
        if fu is not None:
            return fu
    info = _parse_info(m)
    if info is not None:
        return info
    return _parse_followup(m)


# ---- multi-question splitting ---------------------------------------------------------------

_CONJ = re.compile(r"\s*;\s*|\s*,\s*|\s+(?:and then|and also|and|also|plus|&)\s+", re.I)
MAX_PIECES = 4


def info_command_of(piece: str) -> Command | None:
    """An information command for ``piece`` (a "and the daf" topic follow-up counts)."""
    c = parse_command(piece)
    if c is None:
        return None
    if c.kind in INFO_KINDS:
        return c
    if c.kind is Kind.FOLLOWUP and c.topic is not None:
        return Command(c.topic, when=c.when)
    return None


def split_pieces(text: str) -> list[str]:
    """Split a message into sub-questions. ``[text]`` when it is a single question.

    Sentences end at ``?``. Within a sentence, ``and`` / ``,`` / ``;`` split only if at least two of
    the pieces are themselves feature commands, so "milk and meat" is never torn apart.
    """
    t = text.strip()
    sentences = [s.strip() for s in re.findall(r"[^?؟]+[?؟]?", t) if s.strip()]
    out: list[str] = []
    for s in sentences:
        parts = [p.strip() for p in _CONJ.split(s) if p and p.strip()]
        if len(parts) > 1 and sum(info_command_of(p) is not None for p in parts) >= 2:
            out.extend(parts)
        else:
            out.append(s)
    return out


def question_pieces(text: str) -> list[str]:
    """The ``?``-terminated questions in ``text`` (each at least three words)."""
    qs = [q.strip() for q in re.findall(r"[^?؟]+[?؟]", text)]
    qs = [q for q in qs if len(q.split()) >= 3]
    return qs
