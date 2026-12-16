"""Hebrew calendar arithmetic: conversion, year types, molad, and internal consistency.

Reference points used (every value asserted here is one of these two kinds):

A. WELL-KNOWN (confident from widely published calendars, and equal to the independent
   implementation's output at the time of writing):
   * Rosh Hashana 5785 = 2024-10-03 (Thursday); 5784 = 2023-09-16 (Shabbat);
     5783 = 2022-09-26 (Monday); 5786 = 2025-09-23 (Tuesday).
   * Yom Kippur 5785 = 2024-10-12; Pesach 5785 day 1 = 2025-04-13 (the task's own anchors).
   * BaHaRaD: the molad of Tishrei, year 1, is Sunday 23:11:20 civil (day 2, 5h, 204 chalakim).
B. INDEPENDENT-IMPLEMENTATION: the second implementation inside this file (explicit molad +
   dechiyot with integer arithmetic) must agree with the module for every year tested, and
   hebcal.com's API (fetched at dev time, v1.37.0) agreed with ``HebrewDate`` for every civil
   day 1751-2299 (see docs/CALENDAR_ZMANIM.md).  The values hard-coded below from hebcal are marked.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from myrabbi.hebcal.errors import HebCalError
from myrabbi.hebcal.hebdate import (
    CHALAKIM_PER_DAY,
    CHALAKIM_PER_HOUR,
    CHALAKIM_PER_MONTH,
    HEBREW_EPOCH_RD,
    HebrewDate,
    HebrewMonth,
    days_in_month,
    days_in_year,
    elapsed_days,
    is_leap_year,
    is_long_cheshvan,
    is_short_kislev,
    molad_tishrei,
    month_name,
    months_in_order,
    months_in_year,
    new_year_rd,
    rosh_hashana_weekday_from_molad,
    weekday_sunday0,
)

# -- independent second implementation (explicit molad + dechiyot, plain integers) --------------

_WEEK = 7 * CHALAKIM_PER_DAY


def _independent_rosh_hashana_rd(year: int) -> int:
    """RD of 1 Tishrei computed from scratch: BaHaRaD + n lunations, then the four dechiyot."""
    months = (235 * year - 234) // 19  # complete lunations from molad tohu to Tishrei of `year`
    total = 1 * CHALAKIM_PER_DAY + 5 * CHALAKIM_PER_HOUR + 204 + months * CHALAKIM_PER_MONTH
    day_index, in_day = divmod(total, CHALAKIM_PER_DAY)  # day_index 1 == Monday (day 2)
    weekday = day_index % 7  # 0 => Hebrew day 1 (Sunday) ... so Monday == 1
    leap = (7 * year + 1) % 19 < 7
    prev_leap = (7 * (year - 1) + 1) % 19 < 7
    molad_zaken = in_day >= 18 * CHALAKIM_PER_HOUR
    gatarad = weekday == 2 and not leap and in_day >= 9 * CHALAKIM_PER_HOUR + 204
    betutakpat = weekday == 1 and prev_leap and in_day >= 15 * CHALAKIM_PER_HOUR + 589
    postpone = 1 if (molad_zaken or gatarad or betutakpat) else 0
    if (weekday + postpone) % 7 in (0, 3, 5):  # lo ADU rosh: Sunday, Wednesday, Friday
        postpone += 1
    return HEBREW_EPOCH_RD + (day_index - 1) + postpone


# -- known anchors -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("year", "expected"),
    [
        (5785, date(2024, 10, 3)),  # A: task anchor
        (5784, date(2023, 9, 16)),  # A
        (5783, date(2022, 9, 26)),  # A
        (5786, date(2025, 9, 23)),  # A
    ],
)
def test_rosh_hashana_known_dates(year: int, expected: date) -> None:
    assert HebrewDate(year, 7, 1).to_gregorian() == expected


def test_yom_kippur_5785_is_2024_10_12() -> None:
    assert HebrewDate(5785, 7, 10).to_gregorian() == date(2024, 10, 12)  # A: task anchor


def test_pesach_5785_first_day_is_2025_04_13() -> None:
    assert HebrewDate(5785, 1, 15).to_gregorian() == date(2025, 4, 13)  # A: task anchor


def test_gregorian_to_hebrew_known_dates() -> None:
    hd = HebrewDate.from_gregorian(date(2024, 10, 3))
    assert (hd.year, hd.month, hd.day) == (5785, HebrewMonth.TISHREI, 1)
    hd = HebrewDate.from_gregorian(date(2025, 3, 14))  # Purim 5785 (A: 14 Adar)
    assert (hd.year, hd.month, hd.day) == (5785, HebrewMonth.ADAR, 14)


def test_weekdays_of_known_dates() -> None:
    assert weekday_sunday0(date(2024, 10, 3)) == 4  # Thursday
    assert weekday_sunday0(date(2023, 9, 16)) == 6  # Shabbat
    assert HebrewDate(5785, 7, 1).weekday_sunday0 == 4


def test_epoch_is_a_monday() -> None:
    assert HEBREW_EPOCH_RD % 7 == 1  # RD 0 is Sunday, so Monday == 1
    assert new_year_rd(1) == HEBREW_EPOCH_RD


# -- structural invariants ---------------------------------------------------------------------


def test_year_lengths_are_always_one_of_six_values() -> None:
    allowed = {353, 354, 355, 383, 384, 385}
    assert {days_in_year(y) for y in range(1, 6000)} == allowed


def test_leap_years_are_3_6_8_11_14_17_19_of_the_cycle() -> None:
    for cycle_start in (1, 20, 5739):  # all == 1 (mod 19): first year of a 19-year cycle
        leap_positions = [i for i in range(1, 20) if is_leap_year(cycle_start + i - 1)]
        assert leap_positions == [3, 6, 8, 11, 14, 17, 19]


def test_leap_year_length_matches_leap_flag() -> None:
    for y in range(1, 3000):
        assert (days_in_year(y) >= 383) == is_leap_year(y)
        assert months_in_year(y) == (13 if is_leap_year(y) else 12)


def test_nineteen_year_cycle_is_235_lunations_so_rosh_hashana_recurs_after_about_6940_days() -> (
    None
):
    # 235 mean lunations = 6939d 16h 595p; the dechiyot can shift each end by up to two days.
    gaps = {new_year_rd(y + 19) - new_year_rd(y) for y in range(1, 6000)}
    assert min(gaps) >= 6937
    assert max(gaps) <= 6943
    assert {6939, 6940} <= gaps


def test_rosh_hashana_never_on_sunday_wednesday_friday() -> None:
    weekdays = {new_year_rd(y) % 7 for y in range(1, 9000)}
    assert weekdays == {1, 2, 4, 6}  # Monday, Tuesday, Thursday, Shabbat


def test_month_lengths_sum_to_year_length() -> None:
    for y in range(5700, 5900):
        assert sum(days_in_month(y, m) for m in months_in_order(y)) == days_in_year(y)


def test_variable_months_follow_year_kind() -> None:
    for y in range(5700, 5900):
        n = days_in_year(y)
        assert days_in_month(y, 8) == (30 if n in (355, 385) else 29)
        assert days_in_month(y, 9) == (29 if n in (353, 383) else 30)
        assert is_long_cheshvan(y) == (n in (355, 385))
        assert is_short_kislev(y) == (n in (353, 383))


def test_fixed_month_lengths() -> None:
    for y in (5784, 5785):
        assert days_in_month(y, 1) == 30  # Nisan
        assert days_in_month(y, 2) == 29  # Iyyar
        assert days_in_month(y, 7) == 30  # Tishrei
        assert days_in_month(y, 10) == 29  # Tevet
    assert days_in_month(5784, 12) == 30  # Adar I (leap year)
    assert days_in_month(5784, 13) == 29  # Adar II
    assert days_in_month(5785, 12) == 29  # Adar (common year)


def test_month_13_exists_only_in_leap_years() -> None:
    assert is_leap_year(5784) and not is_leap_year(5785)
    HebrewDate(5784, 13, 29)
    with pytest.raises(HebCalError):
        HebrewDate(5785, 13, 1)


def test_month_names_adar_forms() -> None:
    assert month_name(5784, 12) == "Adar I"
    assert month_name(5784, 13) == "Adar II"
    assert month_name(5785, 12) == "Adar"
    assert str(HebrewDate(5785, 7, 1)) == "1 Tishrei 5785"


@pytest.mark.parametrize(
    ("year", "month", "day"),
    [(5785, 0, 1), (5785, 14, 1), (5785, 7, 0), (5785, 7, 31), (0, 7, 1), (5785, 9, 31)],
)
def test_invalid_hebrew_dates_are_rejected(year: int, month: int, day: int) -> None:
    with pytest.raises(HebCalError):
        HebrewDate(year, month, day)


def test_cheshvan_30_only_in_complete_years() -> None:
    # 5785 is a 355-day (complete) year: 30 Cheshvan exists; 5786 (354) has only 29.
    assert days_in_year(5785) == 355
    HebrewDate(5785, 8, 30)
    assert days_in_year(5786) == 354
    with pytest.raises(HebCalError):
        HebrewDate(5786, 8, 30)


# -- round trips -------------------------------------------------------------------------------


def test_round_trip_every_day_1900_to_2100() -> None:
    d = date(1900, 1, 1)
    prev = None
    while d <= date(2100, 12, 31):
        hd = HebrewDate.from_gregorian(d)
        assert hd.to_gregorian() == d
        if prev is not None:
            assert hd > prev  # strictly increasing
        prev = hd
        d += timedelta(days=1)


def test_consecutive_days_advance_by_one_hebrew_day() -> None:
    hd = HebrewDate(5785, 6, 29)  # last day of Elul
    assert hd.add_days(1) == HebrewDate(5786, 7, 1)
    assert HebrewDate(5784, 13, 29).add_days(1) == HebrewDate(5784, 1, 1)


def test_hebrew_date_ordering_is_chronological_not_numeric() -> None:
    # Nisan (month 1) comes *after* Tishrei (month 7) within a Hebrew year.
    assert HebrewDate(5785, 7, 1) < HebrewDate(5785, 1, 1)


def test_dates_before_epoch_or_out_of_range_fail_closed() -> None:
    with pytest.raises(HebCalError):
        HebrewDate.from_rd(-2_000_000)
    with pytest.raises(HebCalError):
        HebrewDate.from_rd(HEBREW_EPOCH_RD - 5)
    with pytest.raises(HebCalError):
        HebrewDate(14001, 7, 1)


# -- molad and dechiyot: independent implementation --------------------------------------------


def test_molad_tohu_is_bahared() -> None:
    m = molad_tishrei(1)
    assert (m.hebrew_weekday, m.hour, m.chalakim) == (2, 5, 204)  # A: BaHaRaD
    assert m.civil_clock() == (23, 11, 20)  # A: Sunday 23:11:20
    assert m.civil_weekday_sunday0() == 0  # Sunday evening


def test_molad_advances_by_the_mean_lunation_times_months_in_year() -> None:
    for y in range(5700, 5800):
        a, b = molad_tishrei(y), molad_tishrei(y + 1)
        ta = (a.hebrew_weekday - 1) * CHALAKIM_PER_DAY + a.hour * CHALAKIM_PER_HOUR + a.chalakim
        tb = (b.hebrew_weekday - 1) * CHALAKIM_PER_DAY + b.hour * CHALAKIM_PER_HOUR + b.chalakim
        assert (tb - ta) % _WEEK == (months_in_year(y) * CHALAKIM_PER_MONTH) % _WEEK


def test_independent_dechiyot_agree_with_closed_form_for_6000_years() -> None:
    for y in range(1, 6001):
        assert new_year_rd(y) == _independent_rosh_hashana_rd(y), y


def test_module_molad_based_weekday_agrees_with_closed_form() -> None:
    for y in range(1, 14000, 3):
        assert rosh_hashana_weekday_from_molad(y) == new_year_rd(y) % 7


def test_elapsed_days_is_monotonic_and_year_gaps_plausible() -> None:
    prev = elapsed_days(1)
    for y in range(2, 3000):
        cur = elapsed_days(y)
        assert 353 <= cur - prev <= 386  # before the 356/382 corrections are applied
        prev = cur


def test_four_dechiyot_each_occur_in_some_year() -> None:
    """Sanity that the postponement rules are exercised (not silently dead code)."""
    saw = {"zaken": False, "gatarad": False, "betutakpat": False, "adu": False}
    for y in range(2, 3000):
        months = (235 * y - 234) // 19
        total = CHALAKIM_PER_DAY + 5 * CHALAKIM_PER_HOUR + 204 + months * CHALAKIM_PER_MONTH
        day_index, in_day = divmod(total, CHALAKIM_PER_DAY)
        wd = day_index % 7
        if in_day >= 18 * CHALAKIM_PER_HOUR:
            saw["zaken"] = True
        if wd == 2 and not is_leap_year(y) and in_day >= 9 * CHALAKIM_PER_HOUR + 204:
            saw["gatarad"] = True
        if wd == 1 and is_leap_year(y - 1) and in_day >= 15 * CHALAKIM_PER_HOUR + 589:
            saw["betutakpat"] = True
        if wd in (0, 3, 5):
            saw["adu"] = True
    assert all(saw.values())


# -- reference from hebcal.com (software cross-check, v1.37.0 fetched at dev time) --------------

_HEBCAL_HDATES = [  # (civil date, day, month number, year) -- from hebcal.com "hdate"
    (date(2025, 1, 1), 1, 10, 5785),  # 1 Tevet 5785
    (date(2025, 3, 14), 14, 12, 5785),  # 14 Adar 5785 (Purim)
    (date(2024, 3, 24), 14, 13, 5784),  # 14 Adar II 5784 (Purim, leap year)
    (date(2024, 2, 10), 1, 12, 5784),  # 1 Adar I 5784
    (date(2026, 9, 12), 1, 7, 5787),  # 1 Tishrei 5787
    (date(2025, 10, 22), 30, 7, 5786),  # 30 Tishrei 5786 (first day of Rosh Chodesh Cheshvan)
    (date(2025, 10, 23), 1, 8, 5786),  # 1 Cheshvan 5786
]


@pytest.mark.parametrize(("d", "day", "month", "year"), _HEBCAL_HDATES)
def test_against_hebcal_reference_dates(d: date, day: int, month: int, year: int) -> None:
    assert HebrewDate.from_gregorian(d) == HebrewDate(year, month, day)
