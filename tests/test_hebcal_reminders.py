"""Reminder planning: opt-in, budget gate, quiet hours, daily cap, Shabbat/Yom Tov, DST.

Reference points used (and why):
* Calendar dates (Rosh Hashana 5786 = 2025-09-23, Tzom Gedaliah 2025-09-25, Pesach 2025-04-13,
  Shabbat 2025-04-19, Tisha B'Av 5782 observed 2022-08-07): cross-checked against hebcal.com at dev
  time and against the arithmetic tests in the other test files.
* DST instants: NYC springs forward 2025-03-09 and falls back 2025-11-02; Israel springs forward
  2025-03-28.  UTC offsets are asserted from the IANA database shipped with the system.
Scheduling defaults (08:00 local, 60-minute candle-lighting lead, 12:00 erev cutoff) are product
choices of this module, not halachic claims.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from myrabbi.hebcal import reminders as R
from myrabbi.hebcal import zmanim as Z
from myrabbi.hebcal.errors import HebCalError

C = R.ReminderCategory
SEA = Z.Horizon.SEA_LEVEL
ALLOW = R.make_budget_hook({"free-transport"})
NYC = Z.Location(40.7128, -74.0060, "America/New_York")
JLM = Z.Location(31.7683, 35.2137, "Asia/Jerusalem")
CONV = Z.Convention(horizon=SEA, candle_lighting_minutes=18)


def make_plan(**kw: Any) -> R.ReminderPlan:
    base: dict[str, Any] = {
        "user_ref": "u_test_1",
        "tzid": "America/New_York",
        "israel": False,
        "transport_id": "free-transport",
        "opt_in": frozenset({C.DAF_YOMI}),
        "daily_cap": 5,
    }
    base.update(kw)
    return R.ReminderPlan(**base)


def run(plan: R.ReminderPlan, start: date, days: int, **kw: Any) -> tuple[R.PlannedReminder, ...]:
    return R.plan_reminders(plan, start=start, days=days, budget=kw.pop("budget", ALLOW), **kw)


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


# -- opt-in -------------------------------------------------------------------------------------


def test_no_opt_in_means_nothing_is_planned() -> None:
    plan = make_plan(opt_in=frozenset())
    assert run(plan, date(2025, 3, 3), 30) == ()


def test_only_opted_in_categories_appear() -> None:
    plan = make_plan(opt_in=frozenset({C.PARASHA}), parasha_weekday=0)
    out = run(plan, date(2025, 3, 3), 14)
    assert out and {p.category for p in out} == {C.PARASHA}
    assert {p.template_id for p in out} == {"parasha.weekly.v1"}


def test_review_reminders_only_on_due_dates() -> None:
    plan = make_plan(
        opt_in=frozenset({C.REVIEW}),
        review_due_dates=frozenset({date(2025, 3, 4), date(2025, 3, 20)}),
    )
    out = run(plan, date(2025, 3, 3), 10)
    assert [p.utc_time for p in out] == [utc(2025, 3, 4, 13)]  # 08:00 EST
    assert out[0].template_id == "review.due.v1"


def test_zero_daily_cap_plans_nothing() -> None:
    assert run(make_plan(daily_cap=0), date(2025, 3, 3), 10) == ()


def test_there_is_no_default_opt_in_or_default_cap_above_one() -> None:
    plan = R.ReminderPlan(user_ref="x", tzid="UTC", israel=False, transport_id="t")
    assert plan.opt_in == frozenset()
    assert plan.daily_cap == 1
    assert run_with_budget(plan, lambda _t: True) == ()


def run_with_budget(plan: R.ReminderPlan, budget: R.BudgetHook) -> tuple[R.PlannedReminder, ...]:
    return R.plan_reminders(plan, start=date(2025, 3, 3), days=7, budget=budget)


# -- budget hook (zero cost gate) -----------------------------------------------------------------


def test_budget_denial_blocks_everything() -> None:
    plan = make_plan()
    assert run(plan, date(2025, 3, 3), 7, budget=R.deny_all_budget) == ()
    assert run(plan, date(2025, 3, 3), 7) != ()  # same plan passes with an allowing hook


def test_budget_hook_must_return_literal_true() -> None:
    plan = make_plan()
    for truthy in (1, "yes", object(), [1]):
        assert run(plan, date(2025, 3, 3), 7, budget=lambda _t, v=truthy: v) == ()


def test_budget_hook_exception_fails_closed() -> None:
    def boom(_t: str) -> bool:
        raise RuntimeError("pricing service down")

    assert run(make_plan(), date(2025, 3, 3), 7, budget=boom) == ()


def test_budget_hook_receives_the_plans_transport_id() -> None:
    seen: list[str] = []

    def spy(transport_id: str) -> bool:
        seen.append(transport_id)
        return True

    assert run(make_plan(transport_id="abc"), date(2025, 3, 3), 3, budget=spy)
    assert seen == ["abc"]


def test_make_budget_hook_allows_only_listed_transports_and_defaults_to_none() -> None:
    hook = R.make_budget_hook({"a", "b"})
    assert hook("a") is True and hook("b") is True and hook("c") is False
    assert R.make_budget_hook([])("a") is False
    assert R.deny_all_budget("a") is False
    plan = make_plan(transport_id="paid-sms")
    assert run(plan, date(2025, 3, 3), 7) == ()  # not on the allow-list


# -- ReminderPlan validation / privacy ---------------------------------------------------------------


def test_zmanim_opt_in_requires_location_and_explicit_convention_fields() -> None:
    zm = frozenset({C.ZMANIM})
    with pytest.raises(ValidationError):
        make_plan(opt_in=zm)
    with pytest.raises(ValidationError):
        make_plan(opt_in=zm, location=NYC)
    with pytest.raises(ValidationError):
        make_plan(opt_in=zm, location=NYC, convention=Z.Convention(horizon=SEA))
    with pytest.raises(ValidationError):
        make_plan(opt_in=zm, location=NYC, convention=Z.Convention(candle_lighting_minutes=18))
    with pytest.raises(ValidationError):
        make_plan(opt_in=zm, convention=CONV)
    assert make_plan(opt_in=zm, location=NYC, convention=CONV).opt_in == zm


def test_plan_field_validation() -> None:
    for bad in (
        {"tzid": "Mars/Olympus"},
        {"user_ref": "+1 555 0100"},
        {"user_ref": ""},
        {"daily_cap": R.MAX_DAILY_CAP + 1},
        {"daily_cap": -1},
        {"parasha_weekday": 7},
        {"zmanim_lead_minutes": 0},
        {"extra_field": 1},
    ):
        with pytest.raises(ValidationError):
            make_plan(**bad)


def test_plan_is_frozen_and_israel_flag_is_required() -> None:
    plan = make_plan()
    with pytest.raises(ValidationError):
        plan.daily_cap = 3  # type: ignore[misc]
    with pytest.raises(ValidationError):
        R.ReminderPlan(user_ref="x", tzid="UTC", transport_id="t")  # type: ignore[call-arg]


def test_repr_hides_coordinates() -> None:
    plan = make_plan(opt_in=frozenset({C.ZMANIM}), location=NYC, convention=CONV)
    text = repr(plan)
    assert "40.7128" not in text and "74.006" not in text


def test_quiet_hours_validation_and_membership() -> None:
    with pytest.raises(ValidationError):
        R.QuietHours(start=time(8), end=time(8))
    day = R.QuietHours(start=time(12), end=time(14))
    assert day.contains(time(12)) and day.contains(time(13, 59)) and not day.contains(time(14))
    night = R.QuietHours(start=time(22), end=time(7))
    assert night.contains(time(23)) and night.contains(time(0)) and night.contains(time(6, 59))
    assert not night.contains(time(7)) and not night.contains(time(21, 59))


# -- quiet hours --------------------------------------------------------------------------------------


def test_quiet_hours_shift_to_the_end_of_the_window() -> None:
    plan = make_plan(quiet_hours=R.QuietHours(start=time(7), end=time(9)))
    out = run(plan, date(2025, 3, 3), 1)
    assert [p.utc_time for p in out] == [utc(2025, 3, 3, 14)]  # 09:00 EST


def test_quiet_hours_wrapping_midnight_shift_a_morning_reminder() -> None:
    plan = make_plan(quiet_hours=R.QuietHours(start=time(22), end=time(9)))
    out = run(plan, date(2025, 3, 3), 1)
    assert [p.utc_time for p in out] == [utc(2025, 3, 3, 14)]


def test_quiet_hours_wrapping_midnight_drop_a_late_reminder_instead_of_changing_the_day() -> None:
    plan = make_plan(
        send_times={C.DAF_YOMI: time(23, 0)}, quiet_hours=R.QuietHours(start=time(22), end=time(9))
    )
    assert run(plan, date(2025, 3, 3), 5) == ()


def test_outside_quiet_hours_nothing_moves() -> None:
    plan = make_plan(quiet_hours=R.QuietHours(start=time(22), end=time(7)))
    assert [p.utc_time for p in run(plan, date(2025, 3, 3), 1)] == [utc(2025, 3, 3, 13)]


# -- daily cap and priority ---------------------------------------------------------------------------


def _friday_plan(cap: int) -> R.ReminderPlan:
    return make_plan(
        opt_in=frozenset({C.DAF_YOMI, C.PARASHA, C.ZMANIM}),
        parasha_weekday=4,
        location=NYC,
        convention=CONV,
        daily_cap=cap,
    )


def test_cap_is_respected_per_local_day_and_keeps_highest_priority() -> None:
    fri = date(2025, 3, 7)
    assert [p.category for p in run(_friday_plan(1), fri, 1)] == [C.ZMANIM]
    assert [p.category for p in run(_friday_plan(2), fri, 1)] == [C.PARASHA, C.ZMANIM]  # by time
    assert {p.category for p in run(_friday_plan(3), fri, 1)} == {C.ZMANIM, C.PARASHA, C.DAF_YOMI}


def test_cap_never_exceeded_over_a_long_window() -> None:
    plan = make_plan(
        opt_in=frozenset({C.DAF_YOMI, C.PARASHA, C.HOLIDAY, C.FAST_DAY, C.REVIEW, C.ZMANIM}),
        parasha_weekday=0,
        location=NYC,
        convention=CONV,
        review_due_dates=frozenset(date(2025, 9, 1) + timedelta(days=i) for i in range(0, 120, 2)),
        daily_cap=2,
    )
    out = run(plan, date(2025, 9, 1), 120)
    per_day: dict[date, int] = {}
    for p in out:
        key = p.utc_time.astimezone(plan.tz).date()
        per_day[key] = per_day.get(key, 0) + 1
    assert out and max(per_day.values()) <= 2


def test_fast_day_outranks_holiday_when_the_cap_is_one() -> None:
    # Rosh Hashana 5786 begins Tue 2025-09-23; Tzom Gedaliah is Thu 2025-09-25.  Both are announced on
    # Monday 2025-09-22 (the previous days are Yom Tov).
    optin = frozenset({C.HOLIDAY, C.FAST_DAY})
    one = run(make_plan(opt_in=optin, daily_cap=1), date(2025, 9, 15), 10)
    assert [(p.category, p.template_id) for p in one] == [(C.FAST_DAY, "fast.tzom_gedaliah.v1")]
    two = run(make_plan(opt_in=optin, daily_cap=2), date(2025, 9, 15), 10)
    assert [(p.category, p.template_id) for p in two] == [  # same instant: priority breaks the tie
        (C.FAST_DAY, "fast.tzom_gedaliah.v1"),
        (C.HOLIDAY, "holiday.rosh_hashana.v1"),
    ]
    assert {p.utc_time for p in two} == {utc(2025, 9, 22, 12)}  # 08:00 EDT


# -- Shabbat / Yom Tov ----------------------------------------------------------------------------------


def test_nothing_planned_on_shabbat_when_observing() -> None:
    plan = make_plan()
    out = run(plan, date(2025, 3, 3), 14)  # Mon 3 Mar .. Sun 16 Mar: two Shabbatot (8th, 15th)
    days = {p.utc_time.astimezone(plan.tz).date() for p in out}
    assert len(out) == 12 and date(2025, 3, 8) not in days and date(2025, 3, 15) not in days


def test_shabbat_observance_can_be_turned_off_explicitly() -> None:
    out = run(make_plan(observe_shabbat_and_yom_tov=False), date(2025, 3, 3), 14)
    assert len(out) == 14


def test_yom_tov_diaspora_vs_israel() -> None:
    # Pesach 5785: 15 Nisan = Sun 2025-04-13 ... 21 Nisan = Sat 2025-04-19; diaspora 22 Nisan = Mon 04-20.
    start = date(2025, 4, 13)
    dia = run(make_plan(israel=False), start, 8)
    isr = run(make_plan(israel=True, tzid="Asia/Jerusalem"), start, 8)
    dia_days = {p.utc_time.astimezone(make_plan().tz).date().day for p in dia}
    assert dia_days == {15, 16, 17, 18}
    isr_days = {p.utc_time.astimezone(make_plan(tzid="Asia/Jerusalem").tz).date().day for p in isr}
    assert isr_days == {14, 15, 16, 17, 18, 20}


def test_erev_cutoff_moves_late_reminders_to_the_previous_day() -> None:
    # Pesach (Sun 2025-04-13): the day before is Shabbat; Friday 2025-04-11 is an erev (Shabbat).
    early = make_plan(opt_in=frozenset({C.HOLIDAY}))
    out = run(early, date(2025, 4, 7), 7)
    assert [(p.template_id, p.utc_time) for p in out] == [
        ("holiday.pesach.v1", utc(2025, 4, 11, 12))
    ]
    late = make_plan(opt_in=frozenset({C.HOLIDAY}), send_times={C.HOLIDAY: time(13, 0)})
    out2 = run(late, date(2025, 4, 7), 7)
    assert [(p.template_id, p.utc_time) for p in out2] == [
        ("holiday.pesach.v1", utc(2025, 4, 10, 17))
    ]


def test_postponed_fast_is_announced_before_the_observed_day() -> None:
    # 9 Av 5782 fell on Shabbat 2022-08-06; the fast is observed Sunday 2022-08-07.
    plan = make_plan(opt_in=frozenset({C.FAST_DAY}))
    out = run(plan, date(2022, 7, 31), 10)
    ids = {p.template_id: p.utc_time for p in out}
    assert ids["fast.tisha_bav.v1"] == utc(
        2022, 8, 5, 12
    )  # Friday 08:00 EDT (Shabbat itself is skipped)


def test_candle_lighting_is_not_planned_on_shabbat_or_yom_tov_itself() -> None:
    plan = make_plan(opt_in=frozenset({C.ZMANIM}), location=NYC, convention=CONV)
    out = run(plan, date(2025, 4, 11), 10)  # Pesach 2025-04-13 .. 04-20
    days = sorted({p.utc_time.astimezone(plan.tz).date() for p in out})
    # erev Pesach eve of Shabbat, Fri 11th; eve of Pesach II is Sunday 13th is Yom Tov itself (no
    # reminder on a Yom Tov day), second-day lighting is after nightfall and not planned here.
    assert days[0] == date(2025, 4, 11)
    for day in days:
        assert day.weekday() != 5 and day not in (date(2025, 4, 13), date(2025, 4, 14))


# -- candle lighting ----------------------------------------------------------------------------------------


def test_candle_lighting_reminder_is_before_lighting_by_the_lead_and_minute_floored() -> None:
    plan = make_plan(opt_in=frozenset({C.ZMANIM}), location=NYC, convention=CONV)
    fri = date(2025, 3, 7)
    (rem,) = run(plan, fri, 1)
    lighting = Z.candle_lighting(NYC, fri, 18, SEA)
    assert isinstance(lighting, Z.ZmanTime)
    assert rem.category is C.ZMANIM and rem.template_id == "zmanim.candle_lighting.v1"
    assert rem.utc_time < lighting.utc
    assert timedelta(minutes=60) <= lighting.utc - rem.utc_time < timedelta(minutes=61)
    assert rem.utc_time.second == 0 and rem.utc_time.microsecond == 0


def test_candle_lighting_lead_is_configurable_and_never_after_lighting() -> None:
    fri = date(2025, 3, 7)
    lighting = Z.candle_lighting(NYC, fri, 18, SEA)
    assert isinstance(lighting, Z.ZmanTime)
    for lead in (1, 15, 90, 240):
        plan = make_plan(
            opt_in=frozenset({C.ZMANIM}), location=NYC, convention=CONV, zmanim_lead_minutes=lead
        )
        (rem,) = run(plan, fri, 1)
        assert rem.utc_time <= lighting.utc - timedelta(minutes=lead - 0) + timedelta(seconds=59)
        assert rem.utc_time < lighting.utc


def test_candle_lighting_quiet_hours_cannot_push_it_past_lighting() -> None:
    plan = make_plan(
        opt_in=frozenset({C.ZMANIM}),
        location=NYC,
        convention=CONV,
        quiet_hours=R.QuietHours(start=time(15), end=time(19)),  # covers lighting itself
    )
    assert run(plan, date(2025, 3, 7), 1) == ()  # dropped, never sent late


def test_candle_lighting_unavailable_means_no_reminder() -> None:
    tromso = Z.Location(69.6492, 18.9553, "Europe/Oslo")
    plan = make_plan(
        opt_in=frozenset({C.ZMANIM}), tzid="Europe/Oslo", location=tromso, convention=CONV
    )
    assert run(plan, date(2025, 6, 20), 1) == ()  # Friday in the midnight-sun period


def test_candle_lighting_uses_the_explicit_minutes_of_the_convention() -> None:
    fri = date(2025, 3, 7)
    a = make_plan(opt_in=frozenset({C.ZMANIM}), location=NYC, convention=CONV)
    b = make_plan(
        opt_in=frozenset({C.ZMANIM}),
        location=NYC,
        convention=Z.Convention(horizon=SEA, candle_lighting_minutes=40),
    )
    ta, tb = run(a, fri, 1)[0].utc_time, run(b, fri, 1)[0].utc_time
    assert timedelta(minutes=21) < ta - tb < timedelta(minutes=23)


# -- DST --------------------------------------------------------------------------------------------------


def test_new_york_spring_forward_keeps_local_wall_time() -> None:
    plan = make_plan(observe_shabbat_and_yom_tov=False)
    out = run(plan, date(2025, 3, 8), 3)
    assert [p.utc_time for p in out] == [
        utc(2025, 3, 8, 13),
        utc(2025, 3, 9, 12),
        utc(2025, 3, 10, 12),
    ]


def test_new_york_fall_back_keeps_local_wall_time() -> None:
    plan = make_plan(observe_shabbat_and_yom_tov=False)
    out = run(plan, date(2025, 11, 1), 3)
    assert [p.utc_time for p in out] == [
        utc(2025, 11, 1, 12),
        utc(2025, 11, 2, 13),
        utc(2025, 11, 3, 13),
    ]


def test_jerusalem_spring_forward_friday_2025_03_28() -> None:
    plan = make_plan(tzid="Asia/Jerusalem", israel=True)
    out = run(plan, date(2025, 3, 26), 4)  # Wed 26 .. Sat 29
    assert [p.utc_time for p in out] == [
        utc(2025, 3, 26, 6),
        utc(2025, 3, 27, 6),
        utc(2025, 3, 28, 5),
    ]


def test_nonexistent_and_ambiguous_local_times_follow_fold_zero() -> None:
    gap = make_plan(send_times={C.DAF_YOMI: time(2, 30)}, observe_shabbat_and_yom_tov=False)
    (g,) = run(gap, date(2025, 3, 9), 1)  # 02:30 does not exist; pre-transition offset (-5)
    assert g.utc_time == utc(2025, 3, 9, 7, 30)
    amb = make_plan(send_times={C.DAF_YOMI: time(1, 30)}, observe_shabbat_and_yom_tov=False)
    (a,) = run(amb, date(2025, 11, 2), 1)  # 01:30 occurs twice; the first (EDT, -4)
    assert a.utc_time == utc(2025, 11, 2, 5, 30)


def test_candle_lighting_reminder_on_the_dst_friday_is_in_the_new_offset() -> None:
    plan = make_plan(
        opt_in=frozenset({C.ZMANIM}),
        tzid="Asia/Jerusalem",
        israel=True,
        location=JLM,
        convention=CONV,
    )
    (rem,) = run(plan, date(2025, 3, 28), 1)
    local = rem.utc_time.astimezone(plan.tz)
    assert local.utcoffset() == timedelta(hours=3)
    assert local.date() == date(2025, 3, 28) and 14 <= local.hour <= 17


# -- windows, purity, ordering ----------------------------------------------------------------------------------


def test_window_bounds_and_input_validation() -> None:
    plan = make_plan()
    for days in (0, -1, R.MAX_PLAN_DAYS + 1):
        with pytest.raises(HebCalError):
            run(plan, date(2025, 3, 3), days)
    assert run(plan, date(2025, 3, 3), R.MAX_PLAN_DAYS)
    with pytest.raises(HebCalError):
        run(plan, datetime(2025, 3, 3, 8, 0), 3)
    with pytest.raises(HebCalError):
        run(plan, date(2025, 3, 3), 3, not_before_utc=datetime(2025, 3, 3, 8, 0))


def test_all_reminders_fall_inside_the_requested_local_window() -> None:
    plan = make_plan(opt_in=frozenset({C.DAF_YOMI, C.HOLIDAY, C.FAST_DAY}), daily_cap=3)
    start = date(2025, 9, 15)
    out = run(plan, start, 20)
    for p in out:
        local = p.utc_time.astimezone(plan.tz).date()
        assert start <= local <= start + timedelta(days=19)
        assert p.utc_time.tzinfo is not None and p.utc_time.utcoffset() == timedelta(0)


def test_output_is_sorted_unique_and_deterministic() -> None:
    plan = make_plan(
        opt_in=frozenset({C.DAF_YOMI, C.PARASHA, C.HOLIDAY, C.FAST_DAY}),
        parasha_weekday=0,
        daily_cap=4,
    )
    a = run(plan, date(2025, 9, 1), 60)
    b = run(plan, date(2025, 9, 1), 60)
    assert a == b
    assert list(a) == sorted(a, key=lambda p: (p.utc_time, R._RANK[p.category], p.template_id))
    assert len(set(a)) == len(a)
    assert all(isinstance(p, R.PlannedReminder) and isinstance(p.template_id, str) for p in a)


def test_not_before_utc_filters_earlier_reminders_and_nothing_else() -> None:
    plan = make_plan(observe_shabbat_and_yom_tov=False)
    full = run(plan, date(2025, 3, 3), 7)
    cut = utc(2025, 3, 5, 13)
    later = run(plan, date(2025, 3, 3), 7, not_before_utc=cut)
    assert later == tuple(p for p in full if p.utc_time >= cut)
    assert later[0].utc_time == cut and len(later) == len(full) - 2


def test_planning_does_not_mutate_the_plan_and_template_ids_carry_no_user_data() -> None:
    plan = make_plan(
        opt_in=frozenset({C.DAF_YOMI, C.PARASHA, C.HOLIDAY, C.FAST_DAY, C.REVIEW}),
        review_due_dates=frozenset({date(2025, 9, 10)}),
        parasha_weekday=0,
        daily_cap=5,
    )
    before = plan.model_dump()
    out = run(plan, date(2025, 9, 1), 40)
    assert plan.model_dump() == before
    assert out
    for p in out:
        assert plan.user_ref not in p.template_id and p.template_id.endswith(".v1")


def test_holiday_reminders_are_for_the_first_day_only() -> None:
    plan = make_plan(opt_in=frozenset({C.HOLIDAY}), daily_cap=5)
    out = run(plan, date(2025, 10, 1), 30)  # Sukkot 5786: 15 Tishrei = Tue 2025-10-07
    sukkot = [p for p in out if p.template_id == "holiday.sukkot.v1"]
    assert [p.utc_time for p in sukkot] == [utc(2025, 10, 6, 12)]  # Monday 08:00 EDT
