"""Holidays, fast days, Rosh Chodesh, Omer count and the special Shabbatot.

Everything here is *date arithmetic on the fixed Hebrew calendar*; no clock times (those live in
:mod:`myrabbi.hebcal.zmanim`).  Each occurrence is attached to the **civil date of the Hebrew
day** (the Hebrew day itself begins at nightfall of the previous civil day).  So
"Pesach I on 2025-04-13" means the Hebrew day 15 Nisan, whose eve (the seder / candle lighting)
is the evening of 2025-04-12.

``israel`` selects the Eretz Yisrael calendar (one day of Yom Tov) versus the diaspora calendar
(two days).  There is no default: the caller must say which they mean.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from myrabbi.hebcal.hebdate import HebrewDate, HebrewMonth, days_in_month, is_leap_year, is_shabbat

M = HebrewMonth


class Holiday(StrEnum):
    ROSH_HASHANA = "rosh_hashana"
    TZOM_GEDALIAH = "tzom_gedaliah"
    YOM_KIPPUR = "yom_kippur"
    SUKKOT = "sukkot"
    SHMINI_ATZERET = "shmini_atzeret"
    SIMCHAT_TORAH = "simchat_torah"
    CHANUKAH = "chanukah"
    ASARA_BTEVET = "asara_btevet"
    TU_BISHVAT = "tu_bishvat"
    PURIM_KATAN = "purim_katan"
    SHUSHAN_PURIM_KATAN = "shushan_purim_katan"
    TAANIT_ESTHER = "taanit_esther"
    PURIM = "purim"
    SHUSHAN_PURIM = "shushan_purim"
    TAANIT_BECHOROT = "taanit_bechorot"
    PESACH = "pesach"
    PESACH_SHENI = "pesach_sheni"
    LAG_BAOMER = "lag_baomer"
    SHAVUOT = "shavuot"
    SEVENTEEN_TAMMUZ = "seventeen_tammuz"
    TISHA_BAV = "tisha_bav"
    TU_BAV = "tu_bav"
    ROSH_CHODESH = "rosh_chodesh"


class FastDay(StrEnum):
    """The fasts for which :mod:`myrabbi.hebcal.zmanim` can compute begin/end times."""

    TZOM_GEDALIAH = "tzom_gedaliah"
    YOM_KIPPUR = "yom_kippur"
    ASARA_BTEVET = "asara_btevet"
    TAANIT_ESTHER = "taanit_esther"
    SEVENTEEN_TAMMUZ = "seventeen_tammuz"
    TISHA_BAV = "tisha_bav"


MAJOR_FASTS = frozenset({FastDay.YOM_KIPPUR, FastDay.TISHA_BAV})
"""Fasts that begin at the preceding sunset (the rest begin at alot hashachar)."""


class SpecialShabbat(StrEnum):
    SHEKALIM = "shabbat_shekalim"
    ZACHOR = "shabbat_zachor"
    PARAH = "shabbat_parah"
    HACHODESH = "shabbat_hachodesh"
    HAGADOL = "shabbat_hagadol"
    SHUVA = "shabbat_shuva"
    CHAZON = "shabbat_chazon"
    NACHAMU = "shabbat_nachamu"


@dataclass(frozen=True)
class HolidayOccurrence:
    holiday: Holiday
    day: date  # civil date of the Hebrew day
    hebrew_date: HebrewDate
    day_number: int | None = None  # e.g. Chanukah day 1..8, Pesach day 1..8, RC day 1..2
    is_yom_tov: bool = False  # full festival day (melacha-prohibited per the chosen calendar)
    is_chol_hamoed: bool = False
    fast: FastDay | None = None

    @property
    def key(self) -> str:
        """Stable template/test key, e.g. ``chanukah:3`` or ``yom_kippur``."""
        if self.day_number is None:
            return str(self.holiday)
        return f"{self.holiday}:{self.day_number}"


# -- low-level helpers ------------------------------------------------------------------


def adar_month(year: int) -> int:
    """The Adar in which Purim falls: Adar II (13) in leap years, Adar (12) otherwise."""
    return int(M.ADAR_II) if is_leap_year(year) else int(M.ADAR)


def _g(year: int, month: int, day: int) -> date:
    return HebrewDate(year, month, day).to_gregorian()


def _shift_if_shabbat(d: date, *, forward: bool) -> date:
    if not is_shabbat(d):
        return d
    return d + timedelta(days=1 if forward else -2)


def fast_date(fast: FastDay, hebrew_year: int) -> date:
    """Civil date on which ``fast`` is *observed* in ``hebrew_year`` (after Shabbat shifts).

    * Tzom Gedaliah 3 Tishrei, 17 Tammuz 9 Av: moved to Sunday if the date is Shabbat.
    * Ta'anit Esther 13 Adar (Adar II in leap years): moved *back* to Thursday if Shabbat.
    * Asara B'Tevet 10 Tevet and Yom Kippur 10 Tishrei are never moved.
    """
    y = hebrew_year
    if fast is FastDay.TZOM_GEDALIAH:
        return _shift_if_shabbat(_g(y, 7, 3), forward=True)
    if fast is FastDay.YOM_KIPPUR:
        return _g(y, 7, 10)
    if fast is FastDay.ASARA_BTEVET:
        return _g(y, 10, 10)
    if fast is FastDay.TAANIT_ESTHER:
        return _shift_if_shabbat(_g(y, adar_month(y), 13), forward=False)
    if fast is FastDay.SEVENTEEN_TAMMUZ:
        return _shift_if_shabbat(_g(y, 4, 17), forward=True)
    return _shift_if_shabbat(_g(y, 5, 9), forward=True)  # TISHA_BAV


def fast_day_on(d: date) -> FastDay | None:
    """The fast observed on civil date ``d`` (same in Israel and the diaspora), or ``None``."""
    year = HebrewDate.from_gregorian(d).year  # every fast falls in the Hebrew year of its date
    for fast in FastDay:
        if fast_date(fast, year) == d:
            return fast
    return None


def yom_tov_hebrew_days(*, israel: bool) -> frozenset[tuple[int, int]]:
    """``(month, day)`` pairs of full Yom Tov days (not Chol HaMoed) for the chosen calendar."""
    days: set[tuple[int, int]] = {
        (7, 1),
        (7, 2),
        (7, 10),
        (7, 15),
        (7, 22),
        (1, 15),
        (1, 21),
        (3, 6),
    }
    if not israel:
        days |= {(7, 16), (7, 23), (1, 16), (1, 22), (3, 7)}
    return frozenset(days)


def chol_hamoed_hebrew_days(*, israel: bool) -> frozenset[tuple[int, int]]:
    days = {(7, n) for n in range(17, 22)} | {(1, n) for n in range(17, 21)}
    if israel:
        days |= {(7, 16), (1, 16)}
    return frozenset(days)


def is_yom_tov(d: date, *, israel: bool) -> bool:
    hd = HebrewDate.from_gregorian(d)
    return (hd.month, hd.day) in yom_tov_hebrew_days(israel=israel)


def is_chol_hamoed(d: date, *, israel: bool) -> bool:
    hd = HebrewDate.from_gregorian(d)
    return (hd.month, hd.day) in chol_hamoed_hebrew_days(israel=israel)


def is_erev_yom_tov(d: date, *, israel: bool) -> bool:
    """True if the next civil day is Yom Tov (the evening of ``d`` begins a festival day)."""
    return is_yom_tov(d + timedelta(days=1), israel=israel)


def shabbat_has_holiday_reading(d: date, *, israel: bool) -> bool:
    """True if Shabbat ``d`` is a festival/Chol HaMoed day, displacing the weekly parasha."""
    if not is_shabbat(d):
        return False
    return is_yom_tov(d, israel=israel) or is_chol_hamoed(d, israel=israel)


# -- occurrences for a date -------------------------------------------------------------


def holidays_on(d: date, *, israel: bool) -> tuple[HolidayOccurrence, ...]:
    """All holidays / fasts / Rosh Chodesh observed on civil date ``d`` (deterministic order)."""
    hd = HebrewDate.from_gregorian(d)
    y, m, day = hd.year, hd.month, hd.day
    out: list[HolidayOccurrence] = []

    def add(
        h: Holiday,
        n: int | None = None,
        *,
        yt: bool = False,
        chm: bool = False,
        fast: FastDay | None = None,
    ) -> None:
        out.append(HolidayOccurrence(h, d, hd, n, yt, chm, fast))

    # Rosh Chodesh (not Tishrei: that is Rosh Hashana)
    if day == 1 and m != M.TISHREI:
        add(Holiday.ROSH_CHODESH, 2 if _prev_month_has_30(hd) else 1)
    if day == 30:
        # 30th of a month is always RC day 1 for the *next* month (Elul has 29 days: no RC Tishrei)
        add(Holiday.ROSH_CHODESH, 1)

    if m == M.TISHREI:
        if day in (1, 2):
            add(Holiday.ROSH_HASHANA, day, yt=True)
        if day == 10:
            add(Holiday.YOM_KIPPUR, yt=True, fast=FastDay.YOM_KIPPUR)
        if 15 <= day <= 21:
            n = day - 14
            yt = n == 1 or (n == 2 and not israel)
            add(Holiday.SUKKOT, n, yt=yt, chm=not yt)
        if day == 22:
            add(Holiday.SHMINI_ATZERET, yt=True)
            if israel:
                add(Holiday.SIMCHAT_TORAH, yt=True)
        if day == 23 and not israel:
            add(Holiday.SIMCHAT_TORAH, yt=True)
    if m == M.TISHREI and fast_date(FastDay.TZOM_GEDALIAH, y) == d:
        add(Holiday.TZOM_GEDALIAH, fast=FastDay.TZOM_GEDALIAH)

    # Chanukah: 25 Kislev + 7 days (crosses into Tevet; Kislev may have 29 or 30 days)
    if m in (M.KISLEV, M.TEVET):
        start = _g(y, 9, 25)
        if 0 <= (d - start).days <= 7:
            add(Holiday.CHANUKAH, (d - start).days + 1)

    if m == M.TEVET and fast_date(FastDay.ASARA_BTEVET, y) == d:
        add(Holiday.ASARA_BTEVET, fast=FastDay.ASARA_BTEVET)
    if m == M.SHEVAT and day == 15:
        add(Holiday.TU_BISHVAT)

    if is_leap_year(y) and m == M.ADAR:
        if day == 14:
            add(Holiday.PURIM_KATAN)
        if day == 15:
            add(Holiday.SHUSHAN_PURIM_KATAN)
    if m == adar_month(y):
        if day == 14:
            add(Holiday.PURIM)
        if day == 15:
            add(Holiday.SHUSHAN_PURIM)
    if m in (M.SHEVAT, M.ADAR, M.ADAR_II) and fast_date(FastDay.TAANIT_ESTHER, y) == d:
        add(Holiday.TAANIT_ESTHER, fast=FastDay.TAANIT_ESTHER)

    if m == M.NISAN:
        if _shift_if_shabbat(_g(y, 1, 14), forward=False) == d:
            add(Holiday.TAANIT_BECHOROT, fast=None)
        last = 21 if israel else 22
        if 15 <= day <= last:
            n = day - 14
            yt = n in (1, 7) or (not israel and n in (2, 8))
            add(Holiday.PESACH, n, yt=yt, chm=not yt)
    if m == M.IYYAR and day == 14:
        add(Holiday.PESACH_SHENI)
    if m == M.IYYAR and day == 18:
        add(Holiday.LAG_BAOMER)
    if m == M.SIVAN:
        if day == 6:
            add(Holiday.SHAVUOT, 1, yt=True)
        if day == 7 and not israel:
            add(Holiday.SHAVUOT, 2, yt=True)
    if m == M.TAMMUZ and fast_date(FastDay.SEVENTEEN_TAMMUZ, y) == d:
        add(Holiday.SEVENTEEN_TAMMUZ, fast=FastDay.SEVENTEEN_TAMMUZ)
    if m == M.AV and fast_date(FastDay.TISHA_BAV, y) == d:
        add(Holiday.TISHA_BAV, fast=FastDay.TISHA_BAV)
    if m == M.AV and day == 15:
        add(Holiday.TU_BAV)
    return tuple(out)


def _prev_month_has_30(hd: HebrewDate) -> bool:
    """For day 1 of a month: did the previous month have 30 days (so 2 RC days)?"""
    prev = hd.add_days(-1)
    return days_in_month(prev.year, prev.month) == 30


def holidays_between(start: date, end: date, *, israel: bool) -> list[HolidayOccurrence]:
    """Occurrences for every civil date in ``[start, end]`` inclusive."""
    out: list[HolidayOccurrence] = []
    d = start
    while d <= end:
        out.extend(holidays_on(d, israel=israel))
        d += timedelta(days=1)
    return out


# -- Omer -------------------------------------------------------------------------------


def omer_day_of_hebrew_date(hd: HebrewDate) -> int | None:
    """Omer day (1..49) *belonging to* Hebrew date ``hd``: 16 Nisan = 1 ... 5 Sivan = 49.

    The count is recited at the **beginning** of that Hebrew day, i.e. at nightfall of the
    previous civil day.  Returns ``None`` outside the Omer period.
    """
    if hd.month == M.NISAN and hd.day >= 16:
        return hd.day - 15
    if hd.month == M.IYYAR:
        return 15 + hd.day
    if hd.month == M.SIVAN and hd.day <= 5:
        return 44 + hd.day
    return None


def omer_count_for_hebrew_day(d: date) -> int | None:
    """Omer day whose Hebrew date is the one *of civil date* ``d`` (hebcal's dating)."""
    return omer_day_of_hebrew_date(HebrewDate.from_gregorian(d))


def omer_count_for_evening_after(d: date) -> int | None:
    """Omer count recited on the evening (after nightfall) that follows civil day ``d``.

    That night begins the Hebrew date of ``d + 1``.  Whether it is already night is the
    caller's responsibility (use a tzeit zman with an explicit convention).
    """
    return omer_count_for_hebrew_day(d + timedelta(days=1))


# -- special Shabbatot ------------------------------------------------------------------


def _saturday_on_or_before(d: date) -> date:
    return d - timedelta(days=(d.weekday() - 5) % 7)


def special_shabbat(d: date, *, israel: bool) -> SpecialShabbat | None:
    """Special Shabbat label for civil date ``d`` (``None`` if ``d`` is not a special Shabbat).

    Definitions (all computed from the Hebrew date of ``d``):

    * Shekalim: the Shabbat on or before 1 Adar (Adar II in a leap year).
    * Zachor: the Shabbat before Purim (the Shabbat on or before 13 Adar).
    * Parah: the Shabbat before Shabbat HaChodesh.
    * HaChodesh: the Shabbat on or before 1 Nisan.
    * HaGadol: the Shabbat immediately before 15 Nisan.
    * Shuva: the Shabbat between Rosh Hashana and Yom Kippur (3..9 Tishrei).
    * Chazon: the Shabbat on or before 9 Av (before Tisha B'Av).
    * Nachamu: the Shabbat after 9 Av.
    """
    del israel  # none of these differ between Israel and the diaspora
    if not is_shabbat(d):
        return None
    hd = HebrewDate.from_gregorian(d)
    y = hd.year
    adar = adar_month(y)
    shekalim = _saturday_on_or_before(_g(y, adar, 1))
    zachor = _saturday_on_or_before(_g(y, adar, 13))
    hachodesh = _saturday_on_or_before(_g(y, 1, 1))
    parah = hachodesh - timedelta(days=7)
    hagadol = _saturday_on_or_before(_g(y, 1, 14))
    chazon = _saturday_on_or_before(_g(y, 5, 9))
    nachamu = chazon + timedelta(days=7)
    if d == shekalim:
        return SpecialShabbat.SHEKALIM
    if d == zachor:
        return SpecialShabbat.ZACHOR
    if d == parah:
        return SpecialShabbat.PARAH
    if d == hachodesh:
        return SpecialShabbat.HACHODESH
    if d == hagadol:
        return SpecialShabbat.HAGADOL
    if d == chazon:
        return SpecialShabbat.CHAZON
    if d == nachamu:
        return SpecialShabbat.NACHAMU
    rh = _g(y, 7, 1)
    yk = _g(y, 7, 10)
    if rh < d < yk:
        return SpecialShabbat.SHUVA
    return None
