"""Opt-in reminder *planning* (pure; never sends, never touches a transport).

``plan_reminders`` turns a user's explicit opt-ins into a list of
``(utc_time, category, template_id)`` tuples.  It is deterministic and side-effect free; a separate
sender (not part of this module) would render the template and deliver it.

Safety properties (each covered by tests)
-----------------------------------------
* **Opt-in per category.**  No opt-in => nothing is planned.  There is no "all categories" default.
* **Zero-cost gate.**  ``budget`` is a *required* callable ``transport_id -> bool``.  Anything other
  than a literal ``True`` (including an exception) means "do not plan".  The module ships no
  allow-list: :func:`make_budget_hook` builds a hook from an explicit set of transport ids that a
  human has verified as free (CLAUDE.md: $0 budget; whether business-initiated WhatsApp messages
  are free is UNVERIFIED here).
* **Quiet hours** (local wall clock, may wrap midnight): a reminder inside them is moved to the end
  of the quiet window if that is on the same local date, otherwise dropped.
* **Per-user daily cap** (local date), keeping the highest-priority items.
* **Shabbat / Yom Tov** (``observe_shabbat_and_yom_tov``): nothing is planned *on* a Shabbat or Yom
  Tov civil date, and nothing on an erev at/after ``erev_cutoff``.  This is a conservative
  civil-date rule and does not compute sunset.  The only exemption is the candle-lighting reminder
  (category ``ZMANIM``), which is by construction planned before candle lighting.
* **DST:** local wall times are converted with :mod:`zoneinfo`; a wall time that does not exist
  (spring-forward gap) is interpreted with the pre-transition offset (PEP 495 ``fold=0``), an
  ambiguous time (autumn) is the first occurrence.
* **No PII:** the plan holds an opaque ``user_ref`` only; coordinates are excluded from ``repr``.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from myrabbi.hebcal.dafyomi import DAF_YOMI_START
from myrabbi.hebcal.errors import HebCalError
from myrabbi.hebcal.holidays import (
    FastDay,
    Holiday,
    HolidayOccurrence,
    holidays_on,
    is_erev_yom_tov,
    is_yom_tov,
)
from myrabbi.hebcal.zmanim import Convention, Location, ZmanTime, candle_lighting

MAX_DAILY_CAP = 5
MAX_PLAN_DAYS = 400


class ReminderCategory(StrEnum):
    DAF_YOMI = "daf_yomi"
    PARASHA = "parasha"
    ZMANIM = "zmanim"
    HOLIDAY = "holiday"
    FAST_DAY = "fast_day"
    REVIEW = "review"


# Highest priority first: what survives when the daily cap is lower than the candidates.
_PRIORITY = (
    ReminderCategory.FAST_DAY,
    ReminderCategory.ZMANIM,
    ReminderCategory.HOLIDAY,
    ReminderCategory.PARASHA,
    ReminderCategory.DAF_YOMI,
    ReminderCategory.REVIEW,
)
_RANK = {c: i for i, c in enumerate(_PRIORITY)}

DEFAULT_SEND_TIME = time(8, 0)
"""Scheduling default (not a halachic convention): 08:00 local, per category unless overridden."""

# Holidays announced under ReminderCategory.HOLIDAY (first day only; fasts use FAST_DAY).
_HOLIDAY_REMINDERS = frozenset(
    {
        Holiday.ROSH_HASHANA,
        Holiday.SUKKOT,
        Holiday.SHMINI_ATZERET,
        Holiday.SIMCHAT_TORAH,
        Holiday.CHANUKAH,
        Holiday.TU_BISHVAT,
        Holiday.PURIM,
        Holiday.PESACH,
        Holiday.LAG_BAOMER,
        Holiday.SHAVUOT,
        Holiday.ROSH_CHODESH,
    }
)
_FAST_REMINDERS = {
    FastDay.TZOM_GEDALIAH,
    FastDay.YOM_KIPPUR,
    FastDay.ASARA_BTEVET,
    FastDay.TAANIT_ESTHER,
    FastDay.SEVENTEEN_TAMMUZ,
    FastDay.TISHA_BAV,
}


class PlannedReminder(NamedTuple):
    utc_time: datetime
    category: ReminderCategory
    template_id: str


BudgetHook = Callable[[str], bool]


def deny_all_budget(transport_id: str) -> bool:
    """Budget hook that refuses every transport (the safe default for tests and dry runs)."""
    del transport_id
    return False


def make_budget_hook(zero_cost_transport_ids: Collection[str]) -> BudgetHook:
    """Budget hook allowing exactly the given, human-verified zero-cost transport ids."""
    allowed = frozenset(zero_cost_transport_ids)

    def hook(transport_id: str) -> bool:
        return transport_id in allowed

    return hook


class QuietHours(BaseModel):
    """Local wall-clock window ``[start, end)``; wraps midnight when ``start > end``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    start: time
    end: time

    @model_validator(mode="after")
    def _non_degenerate(self) -> QuietHours:
        if self.start == self.end:
            raise ValueError("quiet hours must not be empty or cover the full day")
        return self

    def contains(self, t: time) -> bool:
        if self.start < self.end:
            return self.start <= t < self.end
        return t >= self.start or t < self.end


class ReminderPlan(BaseModel):
    """A user's explicit reminder preferences."""

    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    user_ref: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")
    """Opaque internal id (never a phone number or name)."""
    tzid: str
    israel: bool
    """Calendar for Yom Tov / parasha: ``True`` = Eretz Yisrael, ``False`` = diaspora (required)."""
    transport_id: str = Field(min_length=1, max_length=64)
    opt_in: frozenset[ReminderCategory] = frozenset()
    send_times: dict[ReminderCategory, time] = Field(default_factory=dict)
    quiet_hours: QuietHours | None = None
    daily_cap: int = Field(default=1, ge=0, le=MAX_DAILY_CAP)
    observe_shabbat_and_yom_tov: bool = True
    erev_cutoff: time = time(12, 0)
    parasha_weekday: int = Field(default=6, ge=0, le=6)  # Monday=0 ... Sunday=6
    review_due_dates: frozenset[date] = frozenset()
    location: Location | None = None
    convention: Convention | None = None
    zmanim_lead_minutes: int = Field(default=60, ge=1, le=720)

    @field_validator("tzid")
    @classmethod
    def _tz_exists(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise ValueError("unknown time zone id") from exc
        return v

    @model_validator(mode="after")
    def _zmanim_needs_explicit_convention(self) -> ReminderPlan:
        if ReminderCategory.ZMANIM in self.opt_in:
            c = self.convention
            if (
                self.location is None
                or c is None
                or c.candle_lighting_minutes is None
                or c.horizon is None
            ):
                raise ValueError(
                    "ZMANIM opt-in requires a location and a Convention with an explicit "
                    "candle_lighting_minutes and horizon"
                )
        return self

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.tzid)

    def send_time_for(self, category: ReminderCategory) -> time:
        return self.send_times.get(category, DEFAULT_SEND_TIME)


# -- planning ---------------------------------------------------------------------------


def _budget_allows(budget: BudgetHook, transport_id: str) -> bool:
    try:
        return budget(transport_id) is True
    except Exception:
        return False  # fail closed: a broken budget check means "do not plan"


def _local_to_utc(d: date, t: time, tz: ZoneInfo) -> datetime:
    return datetime.combine(d, t, tzinfo=tz).astimezone(UTC)


def _is_blocked_date(d: date, plan: ReminderPlan) -> bool:
    if not plan.observe_shabbat_and_yom_tov:
        return False
    return d.weekday() == 5 or is_yom_tov(d, israel=plan.israel)


def _is_erev(d: date, plan: ReminderPlan) -> bool:
    return d.weekday() == 4 or is_erev_yom_tov(d, israel=plan.israel)


def _apply_quiet_hours(d: date, t: time, plan: ReminderPlan) -> time | None:
    """Return the (possibly shifted) wall time on ``d`` or ``None`` if it must be dropped."""
    q = plan.quiet_hours
    if q is None or not q.contains(t):
        return t
    if q.start < q.end or t < q.end:
        return q.end  # same local date
    return None  # the quiet window ends on the next date: drop rather than change the day


def _allowed_time(d: date, t: time, plan: ReminderPlan, *, time_critical: bool) -> time | None:
    if _is_blocked_date(d, plan):
        return None
    shifted = _apply_quiet_hours(d, t, plan)
    if shifted is None:
        return None
    if (
        not time_critical
        and plan.observe_shabbat_and_yom_tov
        and _is_erev(d, plan)
        and shifted >= plan.erev_cutoff
    ):
        return None
    return shifted


def _lead_candidate(
    event_day: date, category: ReminderCategory, plan: ReminderPlan, max_lead: int = 3
) -> tuple[date, time] | None:
    """Latest allowed day among event_day-1 .. event_day-``max_lead`` at the category's time."""
    base = plan.send_time_for(category)
    for lead in range(1, max_lead + 1):
        d = event_day - timedelta(days=lead)
        t = _allowed_time(d, base, plan, time_critical=False)
        if t is not None:
            return d, t
    return None


def plan_reminders(
    plan: ReminderPlan,
    *,
    start: date,
    days: int,
    budget: BudgetHook,
    not_before_utc: datetime | None = None,
) -> tuple[PlannedReminder, ...]:
    """Plan reminders for local dates ``start .. start + days - 1`` (pure; never sends).

    ``budget`` is required: with a hook that does not return exactly ``True`` for
    ``plan.transport_id`` the result is empty.
    """
    if isinstance(start, datetime) or not isinstance(start, date):
        raise HebCalError("start must be a plain date")
    if not 1 <= days <= MAX_PLAN_DAYS:
        raise HebCalError(f"days must be in 1..{MAX_PLAN_DAYS}")
    if not plan.opt_in or plan.daily_cap == 0:
        return ()
    if not _budget_allows(budget, plan.transport_id):
        return ()
    if not_before_utc is not None and not_before_utc.tzinfo is None:
        raise HebCalError("not_before_utc must be timezone-aware")

    tz = plan.tz
    window_end = start + timedelta(days=days - 1)
    # candidates keyed by local date -> list[(local time, category, template)]
    by_day: dict[date, list[tuple[time, ReminderCategory, str]]] = {}

    def add(d: date, t: time, category: ReminderCategory, template: str) -> None:
        if start <= d <= window_end:
            by_day.setdefault(d, []).append((t, category, template))

    # Events slightly beyond the window can produce in-window reminders (lead days).
    scan_end = window_end + timedelta(days=4)
    d = start
    while d <= scan_end:
        if ReminderCategory.DAF_YOMI in plan.opt_in and d >= DAF_YOMI_START:
            t = _allowed_time(
                d, plan.send_time_for(ReminderCategory.DAF_YOMI), plan, time_critical=False
            )
            if t is not None:
                add(d, t, ReminderCategory.DAF_YOMI, "daf_yomi.daily.v1")
        if ReminderCategory.PARASHA in plan.opt_in and d.weekday() == plan.parasha_weekday:
            t = _allowed_time(
                d, plan.send_time_for(ReminderCategory.PARASHA), plan, time_critical=False
            )
            if t is not None:
                add(d, t, ReminderCategory.PARASHA, "parasha.weekly.v1")
        if ReminderCategory.REVIEW in plan.opt_in and d in plan.review_due_dates:
            t = _allowed_time(
                d, plan.send_time_for(ReminderCategory.REVIEW), plan, time_critical=False
            )
            if t is not None:
                add(d, t, ReminderCategory.REVIEW, "review.due.v1")
        if ReminderCategory.ZMANIM in plan.opt_in:
            _plan_candle_lighting(plan, d, add)
        if (
            ReminderCategory.HOLIDAY in plan.opt_in or ReminderCategory.FAST_DAY in plan.opt_in
        ) and d > start:
            for occ in holidays_on(d, israel=plan.israel):
                _plan_occurrence(plan, occ, add)
        d += timedelta(days=1)

    planned: list[PlannedReminder] = []
    for local_date, items in by_day.items():
        unique = sorted(set(items), key=lambda it: (_RANK[it[1]], it[0], it[2]))
        for t, category, template in unique[: plan.daily_cap]:
            planned.append(PlannedReminder(_local_to_utc(local_date, t, tz), category, template))
    if not_before_utc is not None:
        planned = [p for p in planned if p.utc_time >= not_before_utc]
    planned.sort(key=lambda p: (p.utc_time, _RANK[p.category], p.template_id))
    return tuple(planned)


def _plan_candle_lighting(
    plan: ReminderPlan,
    d: date,
    add: Callable[[date, time, ReminderCategory, str], None],
) -> None:
    """Candle-lighting reminder on Fridays and the day before Yom Tov (never on Shabbat/Yom Tov)."""
    if plan.location is None or plan.convention is None:
        return  # validated at construction; defensive
    if d.weekday() == 5 or is_yom_tov(d, israel=plan.israel):
        return
    if not (d.weekday() == 4 or is_erev_yom_tov(d, israel=plan.israel)):
        return
    c = plan.convention
    if c.candle_lighting_minutes is None or c.horizon is None:
        return
    lighting = candle_lighting(plan.location, d, c.candle_lighting_minutes, c.horizon)
    if not isinstance(lighting, ZmanTime):
        return  # unavailable (e.g. polar): never guess
    when = (lighting.local - timedelta(minutes=plan.zmanim_lead_minutes)).replace(
        second=0, microsecond=0
    )  # floor to the minute (earlier, so never after candle lighting)
    if when.date() != d:
        return
    t = when.timetz().replace(tzinfo=None)
    shifted = _allowed_time(d, t, plan, time_critical=True)
    if shifted is None:
        return
    # A quiet-hours shift must never push the reminder to/after the candle lighting itself.
    shifted_dt = datetime.combine(d, shifted, tzinfo=plan.tz)
    if shifted_dt >= lighting.local:
        return
    add(d, shifted, ReminderCategory.ZMANIM, "zmanim.candle_lighting.v1")


def _plan_occurrence(
    plan: ReminderPlan,
    occ: HolidayOccurrence,
    add: Callable[[date, time, ReminderCategory, str], None],
) -> None:
    if occ.fast is not None and occ.fast in _FAST_REMINDERS:
        if ReminderCategory.FAST_DAY in plan.opt_in:
            cand = _lead_candidate(occ.day, ReminderCategory.FAST_DAY, plan)
            if cand is not None:
                add(cand[0], cand[1], ReminderCategory.FAST_DAY, f"fast.{occ.fast.value}.v1")
        return
    if (
        ReminderCategory.HOLIDAY in plan.opt_in
        and occ.holiday in _HOLIDAY_REMINDERS
        and occ.day_number in (None, 1)
    ):
        cand = _lead_candidate(occ.day, ReminderCategory.HOLIDAY, plan)
        if cand is not None:
            add(cand[0], cand[1], ReminderCategory.HOLIDAY, f"holiday.{occ.holiday.value}.v1")
