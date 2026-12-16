"""Hebrew calendar arithmetic (pure, deterministic, no AI, no I/O).

Algorithm: the arithmetical (fixed) Hebrew calendar as formalised in Dershowitz & Reingold,
*Calendrical Calculations* (molad of Tishrei computed from the mean lunation 29d 12h 793p, with
the four postponements ``dechiyot``: molad zaken, lo ADU rosh, GaTaRaD, BeTUTaKPaT, folded
into the well-known ``elapsed_days`` closed form).  The module-level ``molad_tishrei`` and the
tests re-derive the postponements *explicitly* from the molad as an independent second
implementation, so the closed form is cross-checked rather than trusted.

Conventions
-----------
* Months are numbered from Nisan = 1 (so Tishrei = 7), the standard "Biblical" numbering.
  In a leap year month 12 is Adar I and month 13 is Adar II; in a common year month 12 is
  Adar (and month 13 does not exist).
* Gregorian ordinals (``datetime.date.toordinal``) equal Rata Die (RD): RD 1 = 1 Jan 1 CE.
* ``weekday_sunday0``: Sunday = 0 ... Saturday (Shabbat) = 6.
* A Hebrew "day" begins at nightfall of the previous Gregorian day.  :class:`HebrewDate` is a
  *calendar date* label for the Gregorian civil day; it carries no clock time.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import IntEnum
from functools import cache, total_ordering

from myrabbi.hebcal.errors import HebCalError

HEBREW_EPOCH_RD = -1373427  # 1 Tishrei AM 1 (Monday), proleptic Julian 7 Oct 3761 BCE
"""Rata Die of 1 Tishrei, year 1 (reference: Dershowitz & Reingold)."""

CHALAKIM_PER_HOUR = 1080
CHALAKIM_PER_DAY = 24 * CHALAKIM_PER_HOUR  # 25920
CHALAKIM_PER_MONTH = 29 * CHALAKIM_PER_DAY + 12 * CHALAKIM_PER_HOUR + 793  # 765433

_MIN_YEAR = 1
_MAX_YEAR = 14000  # Gregorian year 9999 falls in Hebrew 13760; conversions beyond raise


class HebrewMonth(IntEnum):
    """Month number, Nisan = 1.  ``ADAR`` (12) is Adar I in leap years; ``ADAR_II`` is 13."""

    NISAN = 1
    IYYAR = 2
    SIVAN = 3
    TAMMUZ = 4
    AV = 5
    ELUL = 6
    TISHREI = 7
    CHESHVAN = 8
    KISLEV = 9
    TEVET = 10
    SHEVAT = 11
    ADAR = 12
    ADAR_II = 13


_MONTH_NAMES = {
    HebrewMonth.NISAN: "Nisan",
    HebrewMonth.IYYAR: "Iyyar",
    HebrewMonth.SIVAN: "Sivan",
    HebrewMonth.TAMMUZ: "Tammuz",
    HebrewMonth.AV: "Av",
    HebrewMonth.ELUL: "Elul",
    HebrewMonth.TISHREI: "Tishrei",
    HebrewMonth.CHESHVAN: "Cheshvan",
    HebrewMonth.KISLEV: "Kislev",
    HebrewMonth.TEVET: "Tevet",
    HebrewMonth.SHEVAT: "Shevat",
    HebrewMonth.ADAR: "Adar",
    HebrewMonth.ADAR_II: "Adar II",
}


def _check_year(year: int) -> None:
    if not isinstance(year, int) or isinstance(year, bool):
        raise HebCalError("Hebrew year must be an int")
    if not _MIN_YEAR <= year <= _MAX_YEAR:
        raise HebCalError(f"Hebrew year out of supported range: {year}")


def is_leap_year(year: int) -> bool:
    """Leap years are 3, 6, 8, 11, 14, 17, 19 of the 19-year cycle: ``(7y + 1) mod 19 < 7``."""
    _check_year(year)
    return (7 * year + 1) % 19 < 7


def months_in_year(year: int) -> int:
    return 13 if is_leap_year(year) else 12


@cache
def elapsed_days(year: int) -> int:
    """Days from the epoch to the *molad-based* new year, after the dechiyot (closed form).

    ``months = floor((235 y - 234) / 19)``; ``parts = 12084 + 13753 months``;
    ``days = 29 months + floor(parts / 25920)``; add one if ``(3 (days + 1)) mod 7 < 3``.
    The last step folds lo-ADU-rosh, GaTaRaD and BeTUTaKPaT into one test.
    """
    _check_year(year)
    months_elapsed = (235 * year - 234) // 19
    parts_elapsed = 12084 + 13753 * months_elapsed
    days = 29 * months_elapsed + parts_elapsed // CHALAKIM_PER_DAY
    if (3 * (days + 1)) % 7 < 3:
        days += 1
    return days


@cache
def _year_length_correction(year: int) -> int:
    ny1 = elapsed_days(year)
    ny2 = elapsed_days(year + 1)
    if ny2 - ny1 == 356:
        return 2
    if year > _MIN_YEAR and ny1 - elapsed_days(year - 1) == 382:
        return 1
    return 0


@cache
def new_year_rd(year: int) -> int:
    """Rata Die of 1 Tishrei of ``year`` (Rosh Hashana, day 1)."""
    _check_year(year)
    return HEBREW_EPOCH_RD + elapsed_days(year) + _year_length_correction(year)


def days_in_year(year: int) -> int:
    """One of 353, 354, 355 (common) or 383, 384, 385 (leap)."""
    _check_year(year)
    return new_year_rd(year + 1) - new_year_rd(year)


def is_long_cheshvan(year: int) -> bool:
    """Cheshvan has 30 days in 'complete' years (355 / 385 days)."""
    return days_in_year(year) in (355, 385)


def is_short_kislev(year: int) -> bool:
    """Kislev has 29 days in 'deficient' years (353 / 383 days)."""
    return days_in_year(year) in (353, 383)


def days_in_month(year: int, month: int) -> int:
    _check_year(year)
    if month < 1 or month > months_in_year(year):
        raise HebCalError(f"invalid month {month} for Hebrew year {year}")
    leap = is_leap_year(year)
    if month in (2, 4, 6, 10, 13):
        return 29
    if month == 12 and not leap:
        return 29
    if month == 8 and not is_long_cheshvan(year):
        return 29
    if month == 9 and is_short_kislev(year):
        return 29
    return 30


def months_in_order(year: int) -> tuple[int, ...]:
    """Month numbers in calendar order starting from Tishrei."""
    _check_year(year)
    last = months_in_year(year)
    return (*range(7, last + 1), *range(1, 7))


def month_name(year: int, month: int) -> str:
    """Transliterated month name; Adar I / Adar II in leap years, Adar otherwise."""
    _check_year(year)
    if month < 1 or month > months_in_year(year):
        raise HebCalError(f"invalid month {month} for Hebrew year {year}")
    if month == 12 and is_leap_year(year):
        return "Adar I"
    return _MONTH_NAMES[HebrewMonth(month)]


def weekday_sunday0(d: date) -> int:
    """Sunday = 0 ... Saturday = 6 (RD 0 is a Sunday)."""
    return d.toordinal() % 7


def is_shabbat(d: date) -> bool:
    return d.weekday() == 5


@total_ordering
@dataclass(frozen=True)
class HebrewDate:
    """A validated Hebrew calendar date (civil day label; see module docstring)."""

    year: int
    month: int
    day: int

    def __post_init__(self) -> None:
        _check_year(self.year)
        if not isinstance(self.month, int) or not isinstance(self.day, int):
            raise HebCalError("month and day must be ints")
        if self.month < 1 or self.month > months_in_year(self.year):
            raise HebCalError(f"invalid month {self.month} for Hebrew year {self.year}")
        if self.day < 1 or self.day > days_in_month(self.year, self.month):
            raise HebCalError(f"invalid day {self.day} for {self.year}/{self.month}")

    # -- conversion -------------------------------------------------------------------
    def to_rd(self) -> int:
        rd = new_year_rd(self.year) + self.day - 1
        if self.month < 7:
            # months Tishrei..last of the year, then Nisan.. month-1
            for m in range(7, months_in_year(self.year) + 1):
                rd += days_in_month(self.year, m)
            for m in range(1, self.month):
                rd += days_in_month(self.year, m)
        else:
            for m in range(7, self.month):
                rd += days_in_month(self.year, m)
        return rd

    def to_gregorian(self) -> date:
        rd = self.to_rd()
        try:
            return date.fromordinal(rd)
        except (ValueError, OverflowError) as exc:
            raise HebCalError("date outside supported Gregorian range") from exc

    @classmethod
    def from_rd(cls, rd: int) -> HebrewDate:
        approx = ((rd - HEBREW_EPOCH_RD) * 98496) // 35975351 + 1
        year = max(approx - 1, _MIN_YEAR)
        # The approximation is within +/-1 year; settle exactly.
        while year > _MIN_YEAR and new_year_rd(year) > rd:
            year -= 1
        while new_year_rd(year + 1) <= rd:
            year += 1
        if new_year_rd(year) > rd:
            raise HebCalError("date precedes the Hebrew epoch")
        remaining = rd - new_year_rd(year)
        for month in months_in_order(year):
            length = days_in_month(year, month)
            if remaining < length:
                return cls(year, month, remaining + 1)
            remaining -= length
        raise HebCalError("internal error: day not located in year")  # pragma: no cover

    @classmethod
    def from_gregorian(cls, d: date) -> HebrewDate:
        return cls.from_rd(d.toordinal())

    # -- helpers ----------------------------------------------------------------------
    @property
    def weekday_sunday0(self) -> int:
        return self.to_rd() % 7

    @property
    def is_leap(self) -> bool:
        return is_leap_year(self.year)

    @property
    def month_name(self) -> str:
        return month_name(self.year, self.month)

    def add_days(self, n: int) -> HebrewDate:
        return HebrewDate.from_rd(self.to_rd() + n)

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, HebrewDate):
            return NotImplemented
        return self.to_rd() < other.to_rd()

    def __str__(self) -> str:
        return f"{self.day} {self.month_name} {self.year}"


# -- molad (explicit second formulation of the dechiyot) --------------------------------


@dataclass(frozen=True)
class Molad:
    """The mean new moon (molad) in the traditional Hebrew-day notation.

    ``hebrew_weekday``: 1 = Sunday (yom rishon) ... 7 = Shabbat; the Hebrew day begins at the
    preceding 18:00 (mean Jerusalem time), so ``hour`` counts from 18:00 (hour 0 = 18:00).
    ``chalakim``: 0..1079 (a chelek is 1/1080 hour = 3 1/3 seconds).
    """

    hebrew_weekday: int
    hour: int
    chalakim: int

    def civil_weekday_sunday0(self) -> int:
        """Civil weekday (Sunday=0) on which the clock time of the molad falls."""
        day = self.hebrew_weekday - 1  # Sunday-based, Sunday=0
        return day if self.hour >= 6 else (day - 1) % 7

    def civil_clock(self) -> tuple[int, int, int]:
        """Civil (hour, minute, second) of the molad, truncating fractional seconds."""
        # 1 chelek = 10/3 seconds; the Hebrew day's hour 0 is 18:00 civil.
        total_seconds = (self.hour * 3600) + (self.chalakim * 10) // 3
        civil = (18 * 3600 + total_seconds) % 86400
        return civil // 3600, (civil % 3600) // 60, civil % 60


def molad_tishrei(year: int) -> Molad:
    """Molad of Tishrei of ``year`` (before any dechiyot), from BaHaRaD (molad tohu).

    Molad tohu (year 1) is the traditional "day 2, hour 5, 204 chalakim" (BaHaRaD),
    i.e. Sunday 23:11:20 civil.
    """
    _check_year(year)
    months_elapsed = (235 * year - 234) // 19  # months from molad tohu (Tishrei year 1)
    total = (1 * CHALAKIM_PER_DAY + 5 * CHALAKIM_PER_HOUR + 204) + months_elapsed * (
        CHALAKIM_PER_MONTH
    )
    days, rem = divmod(total, CHALAKIM_PER_DAY)
    hour, chalakim = divmod(rem, CHALAKIM_PER_HOUR)
    return Molad(hebrew_weekday=days % 7 + 1, hour=hour, chalakim=chalakim)


def rosh_hashana_weekday_from_molad(year: int) -> int:
    """Weekday (Sunday=0) of 1 Tishrei computed from the molad by applying the dechiyot
    *explicitly* (independent of :func:`elapsed_days`)."""
    _check_year(year)
    m = molad_tishrei(year)
    day = m.hebrew_weekday  # 1..7
    time_in_day = m.hour * CHALAKIM_PER_HOUR + m.chalakim
    leap = is_leap_year(year)
    prev_leap = is_leap_year(year - 1) if year > 1 else False
    gatarad = not leap and day == 3 and time_in_day >= 9 * CHALAKIM_PER_HOUR + 204
    betutakpat = prev_leap and day == 2 and time_in_day >= 15 * CHALAKIM_PER_HOUR + 589
    molad_zaken = time_in_day >= 18 * CHALAKIM_PER_HOUR  # molad at/after civil noon
    if gatarad or betutakpat or molad_zaken:
        day += 1
    day = (day - 1) % 7 + 1
    # Lo ADU rosh: not Sunday (1), Wednesday (4) or Friday (6)
    if day in (1, 4, 6):
        day = day % 7 + 1
    return (day - 1) % 7  # Hebrew weekday 1..7 -> Sunday=0..Saturday=6


def hebrew_to_gregorian(year: int, month: int, day: int) -> date:
    return HebrewDate(year, month, day).to_gregorian()


def gregorian_to_hebrew(d: date) -> HebrewDate:
    return HebrewDate.from_gregorian(d)
