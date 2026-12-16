"""Model-free conversation features: daily learning pointers, calendar/zmanim queries, opt-in reminder
plans, bookmarks and study plans, question prep, follow-ups, multi-question handling.

Everything here is deterministic code over :mod:`myrabbi.hebcal`. NO model writes any word the user
sees. Every user-visible reply is a typed :class:`DialogReply` whose template is registered in
``validation/dialog.py`` (D-064: there is no free-text path); the authorizer renders and seals it.

Honesty rules (each has tests):

* The zmanim Convention is MANDATORY. It is never defaulted: if the user has not chosen one the
  router asks, and every zmanim reply names the convention (and spells its parameters) it used. The
  presets in :mod:`feature_data` are engineering drafts named for their parameters, not rulings.
* A location is never guessed. Unknown place -> ask. Coordinates typed by the user are kept in the
  in-memory session only; only catalogued city ids may be persisted, and only with the existing
  ``profile-storage`` consent.
* The date a "today" query uses is the user's LOCAL civil date when a location is known, otherwise
  the UTC date, and the reply says which. Israel vs diaspora differences are shown, not guessed.
* Reminders are opt-in per category, confirmed with an explicit YES, and *planned* through
  ``hebcal.plan_reminders`` with the zero-cost budget hook. This module never sends anything.
* Nothing stored is message text (see ``feature_store``). Everything lives under the existing
  ``UserDataStore`` so "delete my information" / "withdraw consent" erase it.
* A practical question that merely mentions a zman or holiday is NOT answered from a table: the
  parser refuses messages with practical-question markers and they flow to the normal pipeline.
* Any calendar error fails closed to ``feat.unavailable`` ("I won't guess").
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from myrabbi.conversation import clarify, onboarding
from myrabbi.conversation import feature_data as fd
from myrabbi.conversation import feature_parse as fp
from myrabbi.conversation.consent import ConsentLedger
from myrabbi.conversation.feature_parse import Command, Kind, When
from myrabbi.conversation.feature_store import (
    MAX_BOOKMARKS,
    REMIND_CATEGORIES,
    FeatureStore,
    Plan,
    plan_id,
)
from myrabbi.conversation.replies import DialogReply
from myrabbi.conversation.state import Session
from myrabbi.errors import FailClosedError
from myrabbi.hebcal.dafyomi import daf_yomi
from myrabbi.hebcal.errors import HebCalError
from myrabbi.hebcal.hebdate import HebrewDate
from myrabbi.hebcal.holidays import Holiday, HolidayOccurrence, holidays_between, is_erev_yom_tov
from myrabbi.hebcal.parasha import ShabbatReading, parasha_of_week
from myrabbi.hebcal.reminders import (
    BudgetHook,
    QuietHours,
    ReminderCategory,
    ReminderPlan,
    deny_all_budget,
    plan_reminders,
)
from myrabbi.hebcal.zmanim import (
    Location,
    Unavailable,
    UnavailableReason,
    Zman,
    ZmanResult,
    compute_zman,
)
from myrabbi.privacy.ids import UserContext
from myrabbi.privacy.store import UserDataStore
from myrabbi.profiles.model import DeclStatus
from myrabbi.profiles.store import ProfileStore
from myrabbi.validation.dialog import render

Clock = Callable[[], datetime]

UPCOMING_DAYS = 30
HOLIDAY_SEARCH_DAYS = 400
REMINDER_PLAN_DAYS = 14
MAX_PIECES = 4
MAX_QUESTIONS_LISTED = 6
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_CAT_NAMES = {
    "daf_yomi": "Daf Yomi",
    "parasha": "parasha",
    "zmanim": "candle-lighting",
    "holiday": "holiday",
    "fast_day": "fast-day",
}
_UNAVAILABLE_TEXT = {
    UnavailableReason.SUN_ALWAYS_BELOW_ANGLE: "the sun does not reach that angle on this date here",
    UnavailableReason.SUN_ALWAYS_ABOVE_ANGLE: "the sun does not get that low on this date here",
    UnavailableReason.NOT_CONVERGED: "could not be computed reliably",
    UnavailableReason.DEPENDS_ON_UNAVAILABLE: "depends on a time that is unavailable",
}
# (label, zman, rounding): deadlines round DOWN (earlier), start-times round UP (later).
_ZMANIM_LIST: tuple[tuple[str, Zman, str], ...] = (
    ("Alot hashachar (dawn)", Zman.ALOT_HASHACHAR, "up"),
    ("Sunrise", Zman.SUNRISE, "up"),
    ("Latest Shema", Zman.SOF_ZMAN_SHMA, "down"),
    ("Latest Shacharit (tefilla)", Zman.SOF_ZMAN_TEFILLA, "down"),
    ("Solar noon", Zman.SOLAR_NOON, "near"),
    ("Mincha gedola (earliest)", Zman.MINCHA_GEDOLA, "up"),
    ("Plag hamincha", Zman.PLAG_HAMINCHA, "up"),
    ("Sunset", Zman.SUNSET, "down"),
    ("Nightfall (tzeit hakochavim)", Zman.TZEIT_HAKOCHAVIM, "up"),
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class Resubmit:
    """The user picked one of several questions: treat ``text`` as if they had just sent it."""

    text: str


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    latitude: float
    longitude: float
    tzid: str
    israel: bool
    city_id: str | None = None

    def location(self) -> Location:
        return Location(self.latitude, self.longitude, self.tzid)


def _place_of_city(c: fd.City) -> Place:
    return Place(c.name, c.latitude, c.longitude, c.tzid, fd.israel_for(c.tzid), c.city_id)


def _cal_label(israel: bool | None) -> str:
    if israel is None:
        return "calendar for Israel and the diaspora"
    return "Israel calendar" if israel else "diaspora calendar"


def _sentence(label: str) -> str:
    return label[:1].upper() + label[1:] + "."


def _stamp(d: date) -> str:
    return f"{_WEEKDAYS[d.weekday()][:3]} {d.isoformat()}"


_DISCLAIMERS = (
    "A calendar pointer",
    "A pointer to the page",
    "These are pointers only",
    "The Hebrew day begins the evening",
    "The Hebrew day begins at nightfall",
    "Say 'location",
)


def _one_line(reply: DialogReply) -> str:
    """A reply squeezed into one line for a multi-question answer: the facts, without the
    per-answer disclaimers (the ``feat.multi`` template carries one disclaimer for all)."""
    lines = [ln.strip() for ln in render(reply.template, reply.params).split("\n") if ln.strip()]
    keep = [ln for ln in lines if not ln.startswith(_DISCLAIMERS)]
    return " ".join(keep or lines)


class FeatureRouter:
    """Routes natural text to a feature. Owned by :class:`ConversationHandler`."""

    def __init__(
        self,
        *,
        data: UserDataStore,
        consent: ConsentLedger,
        profiles: ProfileStore | None = None,
        clock: Clock = _utc_now,
        budget: BudgetHook = deny_all_budget,
        transport_id: str = "whatsapp-cloud",
    ) -> None:
        self._store = FeatureStore(data, consent)
        self._consent, self._profiles = consent, profiles
        self._clock, self._budget, self._transport_id = clock, budget, transport_id

    # ================================================================================ entry ====

    def try_handle(
        self,
        ctx: UserContext,
        s: Session,
        text: str,
        needs: tuple[clarify.FactNeed, ...] = clarify.DRAFT_NEEDS,
        *,
        multi: bool = True,
    ) -> DialogReply | Resubmit | None:
        """A reply if ``text`` is a feature message, else ``None`` (normal pipeline)."""
        try:
            if multi:
                m = self._multi(ctx, s, text, needs)
                if m is not None:
                    return m
            cmd = fp.parse_command(text)
            if cmd is None:
                return None
            return self._dispatch(ctx, s, cmd, needs)
        except (HebCalError, FailClosedError, ValueError, OverflowError):
            return DialogReply("feat.unavailable")

    def cancel(self, s: Session) -> None:
        """The user said stop/cancel: drop anything we were waiting on or meant to resume."""
        for k in ("resume", "remind_cat", "multi", "tries"):
            s.feat.pop(k, None)

    def forget_topic(self, s: Session) -> None:
        """A normal question replaces the feature context ("and tomorrow?" no longer applies)."""
        for k in ("topic", "day", "ptr"):
            s.feat.pop(k, None)

    # ============================================================================ awaiting ====

    def answer(
        self,
        ctx: UserContext,
        s: Session,
        text: str,
        needs: tuple[clarify.FactNeed, ...] = clarify.DRAFT_NEEDS,
    ) -> DialogReply | Resubmit | None:
        """Handle a reply to one of our questions (``s.awaiting`` starts with ``feat:``).

        ``None`` means "that was not an answer, it is a different message": the wait is cleared and
        the handler carries on normally.
        """
        aw = s.awaiting or ""
        cmd = fp.parse_command(text)
        if cmd is not None and aw != "feat:remind":
            s.awaiting = None
            if cmd.kind not in (Kind.SET_LOCATION, Kind.SET_CONVENTION):
                s.feat.pop("resume", None)
            return None
        try:
            if aw == "feat:loc":
                return self._answer_loc(ctx, s, text, needs)
            if aw == "feat:conv":
                return self._answer_conv(ctx, s, text, needs)
            if aw == "feat:remind":
                return self._answer_remind(ctx, s, text)
            if aw == "feat:multi":
                return self._answer_multi(s, text)
            if aw.startswith("feat:prep:"):
                return self._answer_prep(s, aw.removeprefix("feat:prep:"), text, needs)
        except (HebCalError, FailClosedError, ValueError, OverflowError):
            s.awaiting = None
            return DialogReply("feat.unavailable")
        s.awaiting = None
        return None

    def _await(self, s: Session, key: str) -> None:
        s.awaiting = key
        s.feat["tries"] = 0

    def _retry(self, s: Session, again: DialogReply) -> DialogReply:
        tries = int(str(s.feat.get("tries", 0)))
        if tries < 1:
            s.feat["tries"] = tries + 1
            return again
        s.awaiting = None
        s.feat.pop("resume", None)
        return DialogReply("admin.cancelled")

    def _answer_loc(
        self, ctx: UserContext, s: Session, text: str, needs: tuple[clarify.FactNeed, ...]
    ) -> DialogReply | Resubmit | None:
        if fp.resolve_place(text) is None:
            return self._retry(s, DialogReply("feat.location_unknown", {"cities": fd.city_names()}))
        s.awaiting = None
        return self._set_location(ctx, s, text, needs)

    def _answer_conv(
        self, ctx: UserContext, s: Session, text: str, needs: tuple[clarify.FactNeed, ...]
    ) -> DialogReply | Resubmit | None:
        preset = self._convention_from_answer(text)
        if preset is None:
            return self._retry(
                s, DialogReply("feat.convention_unknown", {"lines": fd.convention_menu()})
            )
        s.awaiting = None
        return self._set_convention(ctx, s, preset.name, needs)

    @staticmethod
    def _convention_from_answer(text: str) -> fd.ConventionPreset | None:
        idx = fp.ordinal(text)
        if idx is not None:
            return fd.CONVENTIONS[idx] if idx < len(fd.CONVENTIONS) else None
        return fd.convention_by_name(fp.lex(text))

    def _answer_remind(self, ctx: UserContext, s: Session, text: str) -> DialogReply:
        cat = str(s.feat.pop("remind_cat", ""))
        s.awaiting = None
        if not onboarding.is_yes(text) or cat not in REMIND_CATEGORIES:
            return DialogReply("feat.remind_cancelled")
        if not self._store.can_store(ctx):
            return DialogReply("feat.need_consent")
        self._store.set_reminders(ctx, self._store.reminders(ctx) | {cat})
        return self._remind_summary(ctx, s, cat)

    def _answer_multi(self, s: Session, text: str) -> DialogReply | Resubmit:
        raw = s.feat.get("multi")
        qs: list[str] = [str(q) for q in raw] if isinstance(raw, list) else []
        idx = fp.ordinal(text)
        if idx is None or idx >= len(qs):
            return self._retry(s, DialogReply("feat.multi_retry", {"n": max(1, len(qs))}))
        s.awaiting = None
        chosen = qs.pop(idx)
        s.feat["multi_rest"] = qs
        s.feat.pop("multi", None)
        return Resubmit(chosen)

    def _answer_prep(
        self, s: Session, key: str, text: str, needs: tuple[clarify.FactNeed, ...]
    ) -> DialogReply:
        if onboarding.is_yes(text):
            s.circumstances[key] = "yes"
        elif onboarding.is_no(text):
            s.circumstances[key] = "no"
        else:
            s.uncertain.append(key)
        s.awaiting = None
        return self._prep_step(s, needs)

    # =========================================================================== dispatch ====

    def _dispatch(
        self,
        ctx: UserContext,
        s: Session,
        cmd: Command,
        needs: tuple[clarify.FactNeed, ...],
    ) -> DialogReply | Resubmit | None:
        if cmd.kind not in (Kind.SET_LOCATION, Kind.SET_CONVENTION):
            s.feat.pop("resume", None)
        k = cmd.kind
        if k is Kind.HELP:
            return DialogReply("admin.help")
        if k in fp.INFO_KINDS:
            return self._info(ctx, s, cmd, needs)
        if k is Kind.FOLLOWUP:
            return self._followup(ctx, s, cmd, needs)
        if k is Kind.SET_LOCATION:
            return self._set_location(ctx, s, cmd.arg or "", needs)
        if k is Kind.FORGET_LOCATION:
            s.feat.pop("loc", None)
            self._store.clear_city(ctx)
            return DialogReply("feat.location_forgotten")
        if k is Kind.SET_CONVENTION:
            preset = fd.convention_by_name(fp.lex(cmd.arg or ""))
            if preset is None:
                self._await(s, "feat:conv")
                return DialogReply("feat.convention_unknown", {"lines": fd.convention_menu()})
            return self._set_convention(ctx, s, preset.name, needs)
        if k is Kind.SETTINGS:
            return self._settings(ctx, s)
        if k is Kind.REMIND_ADD:
            return self._remind_add(ctx, s, cmd)
        if k is Kind.REMIND_STOP:
            return self._remind_stop(ctx, cmd)
        if k is Kind.REMIND_LIST:
            return self._remind_list(ctx)
        if k is Kind.BOOKMARK_ADD:
            return self._bookmark_add(ctx, s)
        if k is Kind.BOOKMARK_LIST:
            return self._bookmark_list(ctx)
        if k is Kind.BOOKMARK_REMOVE:
            return self._bookmark_remove(ctx, cmd)
        if k in (
            Kind.PLAN_START,
            Kind.PLAN_TODAY,
            Kind.PLAN_DONE,
            Kind.PLAN_STATUS,
            Kind.PLAN_STOP,
        ):
            return self._plan(ctx, s, cmd)
        if k is Kind.PREP:
            return self._prep(s, needs)
        if k is Kind.NEXT:
            return self._next(s)
        return None

    # ============================================================================ context ====

    def _place(self, ctx: UserContext, s: Session) -> Place | None:
        p = s.feat.get("loc")
        if isinstance(p, Place):
            return p
        if self._store.can_store(ctx):
            c = self._store.city(ctx)
            if c is not None:
                return _place_of_city(c)
            if self._profiles is not None:
                prof = self._profiles.load(ctx)
                rl = None if prof is None else prof.relevant_location
                if rl is not None and rl.status is DeclStatus.DECLARED:
                    c = fd.city_by_name(rl.value)
                    if c is not None:
                        return _place_of_city(c)
        return None

    def _convention_name(self, ctx: UserContext, s: Session) -> str | None:
        v = s.feat.get("conv")
        if isinstance(v, str) and fd.convention_by_name(v) is not None:
            return v
        if self._store.can_store(ctx):
            return self._store.convention(ctx)
        return None

    def _today(self, ctx: UserContext, s: Session) -> tuple[date, str, bool | None]:
        """(civil date, basis label, israel flag or None when unknown)."""
        now = self._clock()
        if now.tzinfo is None:
            raise HebCalError("clock must be timezone-aware")
        place = self._place(ctx, s)
        if place is not None:
            return (
                now.astimezone(ZoneInfo(place.tzid)).date(),
                f"{place.name} local date",
                place.israel,
            )
        return now.astimezone(UTC).date(), "UTC date - tell me your location for yours", None

    def _day(
        self, ctx: UserContext, s: Session, when: When | None
    ) -> tuple[date, str, bool | None] | None:
        today, basis, israel = self._today(ctx, s)
        if when is None:
            return today, basis, israel
        d = when.resolve(today)
        if d is None:
            return None
        return d, (basis if d == today else "date as asked"), israel

    # ================================================================================ info ====

    def _info(
        self,
        ctx: UserContext,
        s: Session,
        cmd: Command,
        needs: tuple[clarify.FactNeed, ...],
        *,
        remember: bool = True,
    ) -> DialogReply:
        k = cmd.kind
        if k is Kind.HOLIDAY:
            return self._holiday(ctx, s, cmd, remember)
        if k is Kind.UPCOMING:
            return self._upcoming(ctx, s, remember)
        day = self._day(ctx, s, cmd.when)
        if day is None:
            return DialogReply("feat.unavailable")
        d, basis, israel = day
        if k is Kind.ZMANIM:
            return self._zmanim(ctx, s, cmd, d, remember)
        if k is Kind.PARASHA:
            reply, ptr = self._parasha_reply(d, israel)
        elif k is Kind.DAF:
            reply, ptr = self._daf_reply(d)
        elif k is Kind.DATE:
            reply, ptr = self._date_reply(d, basis, israel), []
        else:  # DAILY
            reply, ptr = self._daily_reply(d, basis, israel)
        if remember:
            self._remember(s, k, d, ptr)
        return reply

    @staticmethod
    def _remember(s: Session, k: Kind, d: date, ptr: list[tuple[str, str]]) -> None:
        s.feat["topic"] = k.value if k in fp.DAY_KINDS else ""
        s.feat["day"] = d.isoformat()
        s.feat["ptr"] = list(ptr)

    @staticmethod
    def _reading_label(r: ShabbatReading) -> str | None:
        return None if r.is_holiday_shabbat else r.name

    def _parasha_reply(
        self, d: date, israel: bool | None
    ) -> tuple[DialogReply, list[tuple[str, str]]]:
        if israel is not None:
            r = parasha_of_week(d, israel=israel)
            if r.is_holiday_shabbat or r.name is None:
                return (
                    DialogReply(
                        "feat.parasha_holiday",
                        {"shabbat": r.shabbat.isoformat(), "calendar": _cal_label(israel)},
                    ),
                    [],
                )
            return (
                DialogReply(
                    "feat.parasha",
                    {
                        "shabbat": r.shabbat.isoformat(),
                        "calendar": _cal_label(israel),
                        "name": r.name,
                    },
                ),
                [("parasha", r.name)],
            )
        dia, isr = parasha_of_week(d, israel=False), parasha_of_week(d, israel=True)
        if (
            dia.shabbat == isr.shabbat
            and dia.is_holiday_shabbat == isr.is_holiday_shabbat
            and dia.name == isr.name
        ):
            tpl, params = self._same_calendar(dia)
            return DialogReply(tpl, params), self._same_ptr(dia)
        lines = (
            f"Diaspora: {self._reading_label(dia) or 'festival reading (no weekly portion)'}",
            f"Israel: {self._reading_label(isr) or 'festival reading (no weekly portion)'}",
        )
        return (
            DialogReply("feat.parasha_diff", {"shabbat": dia.shabbat.isoformat(), "lines": lines}),
            [],
        )

    @staticmethod
    def _same_calendar(r: ShabbatReading) -> tuple[str, dict[str, object]]:
        cal = "same in Israel and the diaspora"
        if r.is_holiday_shabbat or r.name is None:
            return "feat.parasha_holiday", {"shabbat": r.shabbat.isoformat(), "calendar": cal}
        return "feat.parasha", {"shabbat": r.shabbat.isoformat(), "calendar": cal, "name": r.name}

    @staticmethod
    def _same_ptr(r: ShabbatReading) -> list[tuple[str, str]]:
        return [] if r.is_holiday_shabbat or r.name is None else [("parasha", r.name)]

    @staticmethod
    def _daf_reply(d: date) -> tuple[DialogReply, list[tuple[str, str]]]:
        try:
            dy = daf_yomi(d)
        except HebCalError:
            return DialogReply("feat.daf_none", {"date": d.isoformat()}), []
        return (
            DialogReply(
                "feat.daf",
                {"date": d.isoformat(), "daf": str(dy), "cycle": dy.cycle, "day": dy.day_in_cycle},
            ),
            [("daf", str(dy))],
        )

    def _date_reply(self, d: date, basis: str, israel: bool | None) -> DialogReply:
        lines = self._day_lines(d, israel) or ["none"]
        return DialogReply(
            "feat.date",
            {
                "weekday": _WEEKDAYS[d.weekday()],
                "gregorian": d.isoformat(),
                "basis": basis,
                "hebrew": str(HebrewDate.from_gregorian(d)),
                "calendar": _cal_label(israel),
                "lines": tuple(lines),
            },
        )

    def _daily_reply(
        self, d: date, basis: str, israel: bool | None
    ) -> tuple[DialogReply, list[tuple[str, str]]]:
        lines = [f"Hebrew date: {HebrewDate.from_gregorian(d)} (civil day)"]
        ptr: list[tuple[str, str]] = []
        pr, pptr = self._parasha_reply(d, israel)
        lines.append("Parasha: " + self._parasha_phrase(pr))
        ptr += pptr
        _dr, dptr = self._daf_reply(d)
        lines.append("Daf Yomi: " + (str(dptr[0][1]) if dptr else "not defined for this date"))
        ptr += dptr
        return (
            DialogReply("feat.daily", {"date": _stamp(d), "basis": basis, "lines": tuple(lines)}),
            ptr,
        )

    @staticmethod
    def _parasha_phrase(r: DialogReply) -> str:
        if r.template == "feat.parasha":
            return f"{r.params['name']} (Shabbat {r.params['shabbat']})"
        if r.template == "feat.parasha_diff":
            return "; ".join(str(x) for x in r.params["lines"])
        return f"festival reading on the Shabbat of {r.params['shabbat']}"

    # -- holidays ---------------------------------------------------------------------------

    @staticmethod
    def _occ_text(o: HolidayOccurrence) -> str:
        name = fd.HOLIDAY_NAMES.get(o.holiday, o.holiday.value)
        if o.day_number is not None and o.holiday in (
            Holiday.CHANUKAH,
            Holiday.PESACH,
            Holiday.SUKKOT,
            Holiday.ROSH_CHODESH,
        ):
            name += f", day {o.day_number}"
        if o.is_yom_tov:
            name += " (Yom Tov)"
        elif o.is_chol_hamoed:
            name += " (Chol HaMoed)"
        return name

    def _day_lines(self, d: date, israel: bool | None) -> list[str]:
        flags = [israel] if israel is not None else [False, True]
        per: dict[bool, list[str]] = {
            f: [self._occ_text(o) for o in holidays_between(d, d, israel=f)] for f in flags
        }
        if len(flags) == 1:
            return per[flags[0]]
        dia, isr = per[False], per[True]
        both = [x for x in dia if x in isr]
        out = list(both)
        out += [f"{x} (diaspora only)" for x in dia if x not in isr]
        out += [f"{x} (Israel only)" for x in isr if x not in dia]
        return out

    def _holiday(self, ctx: UserContext, s: Session, cmd: Command, remember: bool) -> DialogReply:
        if cmd.arg is None:
            names = tuple(sorted(set(fd.HOLIDAY_NAMES.values())))
            chunks = tuple(", ".join(names[i : i + 5]) for i in range(0, len(names), 5))
            return DialogReply("feat.holiday_unknown", {"lines": chunks})
        hol = Holiday(cmd.arg)
        name = fd.HOLIDAY_NAMES.get(hol, hol.value)
        today, _basis, israel = self._today(ctx, s)
        if cmd.when is not None:
            d = cmd.when.resolve(today)
            if d is None:
                return DialogReply("feat.unavailable")
            today = d
        flags = [israel] if israel is not None else [False, True]
        results: dict[bool, tuple[str, date | None, str]] = {}
        for f in flags:
            occs = [
                o
                for o in holidays_between(
                    today - timedelta(days=10),
                    today + timedelta(days=HOLIDAY_SEARCH_DAYS),
                    israel=f,
                )
                if o.holiday is hol
            ]
            ongoing = [o for o in occs if o.day == today]
            if ongoing:
                results[f] = ("today", today, self._occ_text(ongoing[0]))
                continue
            starts = [o for o in occs if o.day >= today and o.day_number in (None, 1)]
            if starts:
                o = starts[0]
                results[f] = ("next", o.day, str(o.hebrew_date))
            else:
                results[f] = ("none", None, "")
        if remember:
            s.feat["topic"] = ""
            s.feat.pop("ptr", None)
        first = results[flags[0]]
        same = all(results[f] == first for f in flags)
        if same:
            return self._holiday_one(name, first, israel, today)
        lines = tuple(
            f"{'Israel' if f else 'Diaspora'}: {self._holiday_phrase(results[f])}" for f in flags
        )
        return DialogReply("feat.holiday_diff", {"name": name, "lines": lines})

    @staticmethod
    def _holiday_phrase(r: tuple[str, date | None, str]) -> str:
        kind, d, extra = r
        if kind == "today":
            return f"today is {extra}"
        if kind == "next" and d is not None:
            return f"begins {_stamp(d)}, {extra}"
        return f"not within the next {HOLIDAY_SEARCH_DAYS} days"

    @staticmethod
    def _holiday_one(
        name: str, r: tuple[str, date | None, str], israel: bool | None, today: date
    ) -> DialogReply:
        kind, d, extra = r
        if kind == "today":
            return DialogReply(
                "feat.holiday_today",
                {"date": today.isoformat(), "name": extra, "calendar": _cal_label(israel)},
            )
        if kind == "next" and d is not None:
            return DialogReply(
                "feat.holiday_next",
                {
                    "name": name,
                    "date": d.isoformat(),
                    "weekday": _WEEKDAYS[d.weekday()],
                    "hebrew": extra,
                    "lines": (_sentence(_cal_label(israel)),),
                },
            )
        return DialogReply("feat.holiday_none", {"days": HOLIDAY_SEARCH_DAYS})

    def _upcoming(self, ctx: UserContext, s: Session, remember: bool) -> DialogReply:
        today, _basis, israel = self._today(ctx, s)
        flags = [israel] if israel is not None else [False, True]
        end = today + timedelta(days=UPCOMING_DAYS)
        rows: dict[tuple[date, str], set[bool]] = {}
        for f in flags:
            for o in holidays_between(today, end, israel=f):
                rows.setdefault((o.day, self._occ_text(o)), set()).add(f)
        lines: list[str] = []
        for (day, txt), fl in sorted(rows.items()):
            tag = ""
            if israel is None and len(fl) == 1:
                tag = " (Israel only)" if True in fl else " (diaspora only)"
            lines.append(f"{_stamp(day)}: {txt}{tag}")
        if remember:
            s.feat["topic"] = ""
            s.feat.pop("ptr", None)
        return DialogReply(
            "feat.upcoming",
            {
                "days": UPCOMING_DAYS,
                "calendar": _cal_label(israel),
                "lines": tuple(lines[:20]) or ("nothing tracked in this window",),
            },
        )

    # -- zmanim -----------------------------------------------------------------------------

    def _zmanim(
        self,
        ctx: UserContext,
        s: Session,
        cmd: Command,
        d: date,
        remember: bool,
    ) -> DialogReply:
        place = self._place(ctx, s)
        conv_name = self._convention_name(ctx, s)
        if place is None:
            s.feat["resume"] = Command(Kind.ZMANIM, when=cmd.when)
            self._await(s, "feat:loc")
            return DialogReply("feat.ask_location", {"cities": fd.city_names()})
        if conv_name is None:
            s.feat["resume"] = Command(Kind.ZMANIM, when=cmd.when)
            self._await(s, "feat:conv")
            return DialogReply("feat.ask_convention", {"lines": fd.convention_menu()})
        preset = fd.convention_by_name(conv_name)
        if preset is None:  # cannot happen (validated above); fail closed anyway
            return DialogReply("feat.zmanim_unavailable")
        loc = place.location()
        lines: list[str] = []
        for label, zman, mode in _ZMANIM_LIST:
            lines.append(
                f"{label}: {self._fmt(compute_zman(zman, loc, d, preset.convention), mode)}"
            )
        if d.weekday() == 4 or is_erev_yom_tov(d, israel=place.israel):
            res = compute_zman(Zman.CANDLE_LIGHTING, loc, d, preset.convention)
            lines.append(f"Candle lighting: {self._fmt(res, 'down')}")
        if all("unavailable (" in ln for ln in lines):
            return DialogReply("feat.zmanim_unavailable")
        if remember:
            self._remember(s, Kind.ZMANIM, d, [])
        return DialogReply(
            "feat.zmanim",
            {
                "place": place.name,
                "date": _stamp(d),
                "convention": preset.name,
                "details": preset.details,
                "lines": tuple(lines),
            },
        )

    @staticmethod
    def _fmt(res: ZmanResult, mode: str) -> str:
        if isinstance(res, Unavailable):
            return f"unavailable ({_UNAVAILABLE_TEXT.get(res.reason, 'not available')})"
        utc = res.utc
        floor = utc.replace(second=0, microsecond=0)
        has_frac = utc != floor
        if mode == "down":
            out = floor
        elif mode == "up":
            out = floor + timedelta(minutes=1) if has_frac else floor
        else:  # near
            out = floor + timedelta(minutes=1) if utc - floor >= timedelta(seconds=30) else floor
        return out.astimezone(res.local.tzinfo).strftime("%H:%M")

    # ============================================================================ follow-up ====

    def _followup(
        self,
        ctx: UserContext,
        s: Session,
        cmd: Command,
        needs: tuple[clarify.FactNeed, ...],
    ) -> DialogReply | Resubmit | None:
        last = s.feat.get("topic")
        topic = cmd.topic
        if topic is None and isinstance(last, str) and last:
            topic = Kind(last)
        if topic is None or topic not in fp.DAY_KINDS:
            return DialogReply("feat.followup_none")
        when = cmd.when
        if when is None:
            stored = s.feat.get("day")
            if isinstance(stored, str):
                when = When(on=date.fromisoformat(stored))
        return self._info(ctx, s, Command(topic, when=when), needs)

    # ============================================================================ location ====

    def _set_location(
        self,
        ctx: UserContext,
        s: Session,
        arg: str,
        needs: tuple[clarify.FactNeed, ...],
    ) -> DialogReply | Resubmit | None:
        spec = fp.resolve_place(arg)
        if spec is None:
            return DialogReply("feat.location_unknown", {"cities": fd.city_names()})
        if spec.city_id is not None:
            city = fd.city_by_id(spec.city_id)
            if city is None:
                return DialogReply("feat.unavailable")
            place = _place_of_city(city)
            if self._store.can_store(ctx):
                self._store.set_city(ctx, city.city_id)
                s.feat.pop("loc", None)
                confirm = DialogReply("feat.location_set", {"place": place.name})
            else:
                s.feat["loc"] = place
                confirm = DialogReply("feat.location_set_temp", {"place": place.name})
        else:
            lat, lon, tz = spec.latitude, spec.longitude, spec.tzid
            if lat is None or lon is None or tz is None:
                return DialogReply("feat.unavailable")
            place = Place(f"{lat:.2f}, {lon:.2f} ({tz})", lat, lon, tz, fd.israel_for(tz))
            place.location()  # validates ranges and the zone; raises HebCalError -> unavailable
            s.feat["loc"] = place
            confirm = DialogReply("feat.location_set_temp", {"place": place.name})
        return self._resume(ctx, s, needs) or confirm

    def _set_convention(
        self,
        ctx: UserContext,
        s: Session,
        name: str,
        needs: tuple[clarify.FactNeed, ...],
    ) -> DialogReply | Resubmit | None:
        preset = fd.convention_by_name(name)
        if preset is None:
            return DialogReply("feat.unavailable")
        if self._store.can_store(ctx):
            self._store.set_convention(ctx, preset.name)
            s.feat.pop("conv", None)
        else:
            s.feat["conv"] = preset.name
        confirm = DialogReply("feat.convention_set", {"name": preset.name, "lines": preset.details})
        return self._resume(ctx, s, needs) or confirm

    def _resume(
        self, ctx: UserContext, s: Session, needs: tuple[clarify.FactNeed, ...]
    ) -> DialogReply | Resubmit | None:
        cmd = s.feat.pop("resume", None)
        if isinstance(cmd, Command):
            return self._dispatch(ctx, s, cmd, needs)
        return None

    def _settings(self, ctx: UserContext, s: Session) -> DialogReply:
        can = self._store.can_store(ctx)
        place = self._place(ctx, s)
        if place is None:
            loc_line = "Location: not set"
        else:
            where = "this chat only" if isinstance(s.feat.get("loc"), Place) else "saved"
            loc_line = f"Location: {place.name} ({where})"
        conv = self._convention_name(ctx, s)
        conv_where = "this chat only" if isinstance(s.feat.get("conv"), str) else "saved"
        conv_line = (
            "Convention: not chosen" if conv is None else f"Convention: {conv} ({conv_where})"
        )
        cats = sorted(self._store.reminders(ctx))
        plan = self._store.plan(ctx)
        lines = (
            loc_line,
            conv_line,
            "Reminders: " + (", ".join(_CAT_NAMES[c] for c in cats) if cats else "none"),
            f"Bookmarks: {len(self._store.bookmarks(ctx))}",
            "Study plan: " + ("none" if plan is None else f"{plan.id} ({plan.kind})"),
            "Storage consent: " + ("given" if can else "not given"),
        )
        return DialogReply("feat.settings", {"lines": lines})

    # ============================================================================ reminders ====

    def _remind_add(self, ctx: UserContext, s: Session, cmd: Command) -> DialogReply:
        cat = cmd.arg
        if cat is None or cat not in REMIND_CATEGORIES:
            return DialogReply("feat.remind_which")
        if not self._store.can_store(ctx):
            return DialogReply("feat.need_consent")
        place = self._place(ctx, s)
        if place is None:
            s.feat["resume"] = cmd
            self._await(s, "feat:loc")
            return DialogReply("feat.ask_location", {"cities": fd.city_names()})
        if cat == "zmanim" and self._convention_name(ctx, s) is None:
            s.feat["resume"] = cmd
            self._await(s, "feat:conv")
            return DialogReply("feat.ask_convention", {"lines": fd.convention_menu()})
        s.feat["remind_cat"] = cat
        s.awaiting = "feat:remind"
        return DialogReply(
            "feat.remind_confirm",
            {
                "category": _CAT_NAMES[cat],
                "cap": 1,
                "time": "08:00",
                "tz": place.tzid,
            },
        )

    def _reminder_plan(
        self, ctx: UserContext, s: Session, cats: frozenset[str]
    ) -> ReminderPlan | None:
        place = self._place(ctx, s)
        if place is None or not cats:
            return None
        conv = self._convention_name(ctx, s)
        preset = None if conv is None else fd.convention_by_name(conv)
        use = {c for c in cats if c != "zmanim" or preset is not None}
        if not use:
            return None
        return ReminderPlan(
            user_ref=ctx.user_id,
            tzid=place.tzid,
            israel=place.israel,
            transport_id=self._transport_id,
            opt_in=frozenset(ReminderCategory(c) for c in use),
            quiet_hours=QuietHours(start=time(22, 0), end=time(7, 0)),
            daily_cap=1,
            location=place.location() if "zmanim" in use else None,
            convention=preset.convention if "zmanim" in use and preset is not None else None,
        )

    def _remind_summary(self, ctx: UserContext, s: Session, cat: str) -> DialogReply:
        name = _CAT_NAMES[cat]
        if self._budget(self._transport_id) is not True:
            return DialogReply("feat.remind_on_nochannel", {"category": name})
        plan = self._reminder_plan(ctx, s, self._store.reminders(ctx))
        today, _basis, _israel = self._today(ctx, s)
        planned = (
            ()
            if plan is None
            else plan_reminders(plan, start=today, days=REMINDER_PLAN_DAYS, budget=self._budget)
        )
        return DialogReply(
            "feat.remind_on_plan",
            {"category": name, "days": REMINDER_PLAN_DAYS, "n": len(planned)},
        )

    def _remind_stop(self, ctx: UserContext, cmd: Command) -> DialogReply:
        cur = self._store.reminders(ctx)
        if cmd.arg is None:
            if not cur:
                return DialogReply("feat.remind_none")
            self._store.set_reminders(ctx, frozenset())
            return DialogReply("feat.remind_off_all")
        if cmd.arg not in cur:
            return DialogReply("feat.remind_none")
        self._store.set_reminders(ctx, cur - {cmd.arg})
        return DialogReply("feat.remind_off", {"category": _CAT_NAMES[cmd.arg]})

    def _remind_list(self, ctx: UserContext) -> DialogReply:
        cur = sorted(self._store.reminders(ctx))
        if not cur:
            return DialogReply("feat.remind_none")
        return DialogReply("feat.remind_list", {"lines": tuple(_CAT_NAMES[c] for c in cur)})

    # ============================================================================ bookmarks ====

    @staticmethod
    def _bm_label(kind: str) -> str:
        return {"daf": "Daf Yomi", "parasha": "Parasha", "ref": "Source"}.get(kind, "Item")

    def _bookmark_add(self, ctx: UserContext, s: Session) -> DialogReply:
        raw = s.feat.get("ptr")
        ptrs: list[tuple[str, str]] = []
        if isinstance(raw, list):
            ptrs = [(str(a), str(b)) for a, b in raw]
        if not ptrs and s.last_refs:
            ptrs = [("ref", s.last_refs[0][0])]
        if not ptrs:
            return DialogReply("feat.bookmark_none_to_save")
        if not self._store.can_store(ctx):
            return DialogReply("feat.need_consent")
        results = []
        for kind, label in ptrs:
            r = self._store.add_bookmark(ctx, kind, label)
            if r is None:
                return DialogReply("feat.bookmark_full", {"n": MAX_BOOKMARKS})
            results.append(r)
        if len(results) == 1:
            b, new = results[0]
            return DialogReply(
                "feat.bookmark_added" if new else "feat.bookmark_exists",
                {"id": b.id, "label": f"{self._bm_label(b.kind)} - {b.label}"},
            )
        lines = tuple(f"{b.id}: {self._bm_label(b.kind)} - {b.label}" for b, _n in results)
        return DialogReply("feat.bookmarks_added", {"n": len(results), "lines": lines})

    def _bookmark_list(self, ctx: UserContext) -> DialogReply:
        bms = self._store.bookmarks(ctx)
        if not bms:
            return DialogReply("feat.bookmark_empty")
        return DialogReply(
            "feat.bookmark_list",
            {"lines": tuple(f"{b.id}: {self._bm_label(b.kind)} - {b.label}" for b in bms)},
        )

    def _bookmark_remove(self, ctx: UserContext, cmd: Command) -> DialogReply:
        bid = cmd.arg or ""
        if not re.fullmatch(r"bk-[0-9a-f]{6}", bid) or not self._store.remove_bookmark(ctx, bid):
            return DialogReply("feat.bookmark_missing")
        return DialogReply("feat.bookmark_removed", {"id": bid})

    # ================================================================================ plans ====

    @staticmethod
    def _plan_kind_name(kind: str) -> str:
        return "Daf Yomi" if kind == "daf" else "weekly parasha"

    def _plan(self, ctx: UserContext, s: Session, cmd: Command) -> DialogReply | None:
        k = cmd.kind
        plan = self._store.plan(ctx)
        today, _basis, israel = self._today(ctx, s)
        if k is Kind.PLAN_START:
            if cmd.arg not in ("daf", "parasha"):
                return DialogReply("feat.plan_ask_kind")
            if not self._store.can_store(ctx):
                return DialogReply("feat.need_consent")
            if plan is not None:
                return DialogReply("feat.plan_exists", {"id": plan.id})
            new = Plan(plan_id(ctx.user_id, cmd.arg, today), cmd.arg, today)
            self._store.save_plan(ctx, new)
            return DialogReply(
                "feat.plan_started",
                {
                    "id": new.id,
                    "kind": self._plan_kind_name(new.kind),
                    "date": today.isoformat(),
                },
            )
        if plan is None:
            if k is Kind.PLAN_DONE and cmd.arg == "bare":
                return None  # a bare "done" with no plan is not ours
            return DialogReply("feat.plan_none")
        if k is Kind.PLAN_STOP:
            self._store.delete_plan(ctx)
            return DialogReply("feat.plan_stopped", {"id": plan.id})
        if k is Kind.PLAN_STATUS:
            return DialogReply(
                "feat.plan_status",
                {
                    "id": plan.id,
                    "kind": self._plan_kind_name(plan.kind),
                    "date": plan.start.isoformat(),
                    "n": len(plan.done),
                    "last": plan.done[-1].isoformat() if plan.done else "none yet",
                },
            )
        if k is Kind.PLAN_TODAY:
            if plan.kind == "daf":
                reply, ptr = self._daf_reply(today)
                pointer = ptr[0][1] if ptr else "no daf for this date"
            else:
                reply, ptr = self._parasha_reply(today, israel)
                pointer = self._parasha_phrase(reply)
            self._remember(s, Kind.DAF if plan.kind == "daf" else Kind.PARASHA, today, ptr)
            return DialogReply(
                "feat.plan_today",
                {
                    "id": plan.id,
                    "kind": self._plan_kind_name(plan.kind),
                    "date": today.isoformat(),
                    "pointer": pointer,
                    "n": len(plan.done),
                },
            )
        # PLAN_DONE
        if today in plan.done:
            return DialogReply(
                "feat.plan_done_again",
                {"date": today.isoformat(), "id": plan.id, "n": len(plan.done)},
            )
        updated = Plan(plan.id, plan.kind, plan.start, (*plan.done, today))
        self._store.save_plan(ctx, updated)
        return DialogReply(
            "feat.plan_done",
            {"date": today.isoformat(), "id": plan.id, "n": len(updated.done)},
        )

    # ================================================================================= prep ====

    def _prep(self, s: Session, needs: tuple[clarify.FactNeed, ...]) -> DialogReply:
        if s.last_question is None:
            return DialogReply("feat.prep_need_question")
        return self._prep_step(s, needs)

    def _prep_step(self, s: Session, needs: tuple[clarify.FactNeed, ...]) -> DialogReply:
        plan = clarify.plan(s.last_topic, s.circumstances, s.asked, s.uncertain, needs=needs)
        if plan.status is clarify.PlanStatus.ASK and plan.need is not None:
            s.asked.append(plan.need.key)
            self._await(s, f"feat:prep:{plan.need.key}")
            return DialogReply("clarify.ask", {"prompt": plan.need.prompt})
        lines = [f"{k}: {v}" for k, v in sorted(s.circumstances.items())]
        lines += [f"{k}: user unsure" for k in s.uncertain]
        if plan.status is clarify.PlanStatus.HAND_TO_RABBI:
            lines.append("Some details are uncertain or need a rabbi's judgment.")
        if not lines:
            lines.append("No specific details were needed for this question.")
        return DialogReply("feat.prep_done", {"lines": tuple(lines)})

    # ========================================================================= multi-question ====

    def _multi(
        self,
        ctx: UserContext,
        s: Session,
        text: str,
        needs: tuple[clarify.FactNeed, ...],
    ) -> DialogReply | None:
        pieces = fp.split_pieces(text)
        if len(pieces) >= 2:
            cmds = [fp.info_command_of(p) for p in pieces]
            if any(c is not None for c in cmds):
                if len(pieces) > MAX_PIECES:
                    return DialogReply("feat.multi_too_many", {"n": MAX_PIECES})
                return self._multi_answer(ctx, s, pieces, cmds, needs)
        qs = fp.question_pieces(text)
        if len(qs) >= 2 and fp.parse_command(text) is None:
            if len(qs) > MAX_QUESTIONS_LISTED:
                return DialogReply("feat.multi_too_many", {"n": MAX_QUESTIONS_LISTED})
            s.feat["multi"] = list(qs)
            self._await(s, "feat:multi")
            lines = tuple(f"{i}) {q}" for i, q in enumerate(qs, 1))
            return DialogReply("feat.multi_which", {"n": len(qs), "lines": lines})
        return None

    def _multi_answer(
        self,
        ctx: UserContext,
        s: Session,
        pieces: list[str],
        cmds: list[Command | None],
        needs: tuple[clarify.FactNeed, ...],
    ) -> DialogReply:
        lines: list[str] = []
        rest: list[str] = []
        for i, (piece, cmd) in enumerate(zip(pieces, cmds, strict=True), 1):
            if cmd is None:
                rest.append(piece)
                lines.append(
                    f"{i}) I can't answer that one here - send it on its own, or say 'next'."
                )
                continue
            if cmd.kind is Kind.ZMANIM:
                lines.append(
                    f"{i}) Zmanim need your location and convention - ask 'zmanim' on its own."
                )
                continue
            try:
                sub = self._info(ctx, s, cmd, needs, remember=False)
                body = _one_line(sub)
            except (HebCalError, FailClosedError, ValueError, OverflowError):
                body = _one_line(DialogReply("feat.unavailable"))
            lines.append(f"{i}) {body}")
        s.feat["multi_rest"] = rest
        for k in ("topic", "day", "ptr"):
            s.feat.pop(k, None)
        return DialogReply("feat.multi", {"n": len(pieces), "lines": tuple(lines)})

    def _next(self, s: Session) -> DialogReply | Resubmit | None:
        raw = s.feat.get("multi_rest")
        rest: list[str] = [str(q) for q in raw] if isinstance(raw, list) else []
        if not rest:
            return None
        if len(rest) == 1:
            s.feat["multi_rest"] = []
            return Resubmit(rest[0])
        s.feat["multi"] = list(rest)
        self._await(s, "feat:multi")
        lines = tuple(f"{i}) {q}" for i, q in enumerate(rest, 1))
        return DialogReply("feat.multi_which", {"n": len(rest), "lines": lines})


__all__ = ["FeatureRouter", "Place", "Resubmit"]
