"""Weekly Torah portion (parasha) schedule, diaspora and Eretz Yisrael.

Method
------
1. The Torah cycle that *begins* in Hebrew year ``Y`` starts on the first Shabbat **after**
   Simchat Torah (23 Tishrei in the diaspora, 22 Tishrei in Israel) with Bereshit, and runs to
   Ha'azinu in Tishrei of ``Y + 1``.
2. Shabbatot on which a festival / Chol HaMoed reading displaces the parasha
   (:func:`myrabbi.hebcal.holidays.shabbat_has_holiday_reading`) are *holiday Shabbatot*; they
   carry no weekly parasha.  Whether such a Shabbat exists differs between Israel and the diaspora
   (8th day of Pesach, 2nd day of Shavuot, ...).
3. The 53 portions Bereshit..Ha'azinu are laid onto the remaining Shabbatot in order, with the
   traditional "double" portions (``Pair``) combined where the year type requires it.  Which
   pairs are combined depends only on the year's *keviyah*: the weekday of Rosh Hashana and the
   year length (14 possible types).  The table :data:`_COMBINED` records that dependence; it was
   derived from, and cross-checked against, an independent implementation (see
   docs/CALENDAR_ZMANIM.md for the exact verification statement).
4. **Self-check (fail closed):** the number of regular Shabbatot in the cycle must equal the number
   of reading units, and every Shabbat after Ha'azinu must be a holiday Shabbat.  If either fails
   :class:`HebCalError` is raised rather than returning a guess.

Nitzavim-Vayeilech are combined exactly when the *next* Rosh Hashana is on Thursday or Shabbat.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum, IntEnum
from functools import cache

from myrabbi.hebcal.errors import HebCalError
from myrabbi.hebcal.hebdate import HebrewDate, days_in_year, is_shabbat
from myrabbi.hebcal.holidays import shabbat_has_holiday_reading


class Parasha(IntEnum):
    BERESHIT = 0
    NOACH = 1
    LECH_LECHA = 2
    VAYERA = 3
    CHAYEI_SARAH = 4
    TOLDOT = 5
    VAYETZEI = 6
    VAYISHLACH = 7
    VAYESHEV = 8
    MIKETZ = 9
    VAYIGASH = 10
    VAYECHI = 11
    SHEMOT = 12
    VAERA = 13
    BO = 14
    BESHALACH = 15
    YITRO = 16
    MISHPATIM = 17
    TERUMAH = 18
    TETZAVEH = 19
    KI_TISA = 20
    VAYAKHEL = 21
    PEKUDEI = 22
    VAYIKRA = 23
    TZAV = 24
    SHMINI = 25
    TAZRIA = 26
    METZORA = 27
    ACHREI_MOT = 28
    KEDOSHIM = 29
    EMOR = 30
    BEHAR = 31
    BECHUKOTAI = 32
    BAMIDBAR = 33
    NASSO = 34
    BEHAALOTECHA = 35
    SHLACH = 36
    KORACH = 37
    CHUKAT = 38
    BALAK = 39
    PINCHAS = 40
    MATOT = 41
    MASEI = 42
    DEVARIM = 43
    VAETCHANAN = 44
    EIKEV = 45
    REEH = 46
    SHOFTIM = 47
    KI_TEITZEI = 48
    KI_TAVO = 49
    NITZAVIM = 50
    VAYEILECH = 51
    HAAZINU = 52
    VEZOT_HABERAKHAH = 53  # read on Simchat Torah, never as a weekly Shabbat portion

    @property
    def english(self) -> str:
        return _NAMES[self.value]


_NAMES = (
    "Bereshit",
    "Noach",
    "Lech-Lecha",
    "Vayera",
    "Chayei Sara",
    "Toldot",
    "Vayetzei",
    "Vayishlach",
    "Vayeshev",
    "Miketz",
    "Vayigash",
    "Vayechi",
    "Shemot",
    "Vaera",
    "Bo",
    "Beshalach",
    "Yitro",
    "Mishpatim",
    "Terumah",
    "Tetzaveh",
    "Ki Tisa",
    "Vayakhel",
    "Pekudei",
    "Vayikra",
    "Tzav",
    "Shmini",
    "Tazria",
    "Metzora",
    "Achrei Mot",
    "Kedoshim",
    "Emor",
    "Behar",
    "Bechukotai",
    "Bamidbar",
    "Nasso",
    "Beha'alotcha",
    "Sh'lach",
    "Korach",
    "Chukat",
    "Balak",
    "Pinchas",
    "Matot",
    "Masei",
    "Devarim",
    "Vaetchanan",
    "Eikev",
    "Re'eh",
    "Shoftim",
    "Ki Teitzei",
    "Ki Tavo",
    "Nitzavim",
    "Vayeilech",
    "Ha'azinu",
    "Vezot Haberakhah",
)


class Pair(Enum):
    """The seven portions that are sometimes read together."""

    VAYAKHEL_PEKUDEI = (Parasha.VAYAKHEL, Parasha.PEKUDEI)
    TAZRIA_METZORA = (Parasha.TAZRIA, Parasha.METZORA)
    ACHREI_KEDOSHIM = (Parasha.ACHREI_MOT, Parasha.KEDOSHIM)
    BEHAR_BECHUKOTAI = (Parasha.BEHAR, Parasha.BECHUKOTAI)
    CHUKAT_BALAK = (Parasha.CHUKAT, Parasha.BALAK)
    MATOT_MASEI = (Parasha.MATOT, Parasha.MASEI)
    NITZAVIM_VAYEILECH = (Parasha.NITZAVIM, Parasha.VAYEILECH)


_VP = Pair.VAYAKHEL_PEKUDEI
_TM = Pair.TAZRIA_METZORA
_AK = Pair.ACHREI_KEDOSHIM
_BB = Pair.BEHAR_BECHUKOTAI
_CB = Pair.CHUKAT_BALAK
_MM = Pair.MATOT_MASEI

# keviyah = (weekday of Rosh Hashana, Sunday=0; days in the year)  ->  (diaspora, Israel) pairs.
# Nitzavim-Vayeilech is *not* tabulated: it is computed from the next Rosh Hashana's weekday.
_COMBINED: dict[tuple[int, int], tuple[frozenset[Pair], frozenset[Pair]]] = {
    (1, 353): (frozenset({_VP, _TM, _AK, _BB, _MM}), frozenset({_VP, _TM, _AK, _BB, _MM})),
    (1, 355): (frozenset({_VP, _TM, _AK, _BB, _CB, _MM}), frozenset({_VP, _TM, _AK, _BB, _MM})),
    (1, 383): (frozenset({_CB, _MM}), frozenset({_MM})),
    (1, 385): (frozenset({_MM}), frozenset()),
    (2, 354): (frozenset({_VP, _TM, _AK, _BB, _CB, _MM}), frozenset({_VP, _TM, _AK, _BB, _MM})),
    (2, 384): (frozenset({_MM}), frozenset()),
    (4, 354): (frozenset({_VP, _TM, _AK, _BB, _MM}), frozenset({_VP, _TM, _AK, _MM})),
    (4, 355): (frozenset({_TM, _AK, _BB, _MM}), frozenset({_TM, _AK, _BB, _MM})),
    (4, 383): (frozenset(), frozenset()),
    (4, 385): (frozenset(), frozenset()),
    (6, 353): (frozenset({_VP, _TM, _AK, _BB, _MM}), frozenset({_VP, _TM, _AK, _BB, _MM})),
    (6, 355): (frozenset({_VP, _TM, _AK, _BB, _MM}), frozenset({_VP, _TM, _AK, _BB, _MM})),
    (6, 383): (frozenset({_MM}), frozenset({_MM})),
    (6, 385): (frozenset({_CB, _MM}), frozenset({_MM})),
}


@dataclass(frozen=True)
class ShabbatReading:
    """What is read on one Shabbat.

    ``parashot`` has one portion, two (a combined reading) or is empty on a holiday Shabbat.
    """

    shabbat: date
    parashot: tuple[Parasha, ...]
    is_holiday_shabbat: bool

    @property
    def name(self) -> str | None:
        if not self.parashot:
            return None
        return "-".join(p.english for p in self.parashot)

    @property
    def is_combined(self) -> bool:
        return len(self.parashot) == 2


def bereshit_shabbat(hebrew_year: int, *, israel: bool) -> date:
    """The Shabbat on which the cycle beginning in ``hebrew_year`` starts (reads Bereshit)."""
    simchat_torah = HebrewDate(hebrew_year, 7, 22 if israel else 23).to_gregorian()
    return simchat_torah + timedelta(days=(5 - simchat_torah.weekday()) % 7 or 7)


def _units(hebrew_year: int, israel: bool) -> list[tuple[Parasha, ...]]:
    rosh_hashana = HebrewDate(hebrew_year, 7, 1)
    key = (rosh_hashana.weekday_sunday0, days_in_year(hebrew_year))
    if key not in _COMBINED:  # pragma: no cover - the 14 keviyot are exhaustive
        raise HebCalError(f"unknown year type {key}")
    combined = set(_COMBINED[key][1 if israel else 0])
    next_rh_weekday = HebrewDate(hebrew_year + 1, 7, 1).weekday_sunday0
    if next_rh_weekday in (4, 6):
        combined.add(Pair.NITZAVIM_VAYEILECH)
    firsts = {pair.value[0]: pair for pair in combined}
    units: list[tuple[Parasha, ...]] = []
    p = 0
    while p <= Parasha.HAAZINU:
        pair = firsts.get(Parasha(p))
        if pair is not None:
            units.append(pair.value)
            p += 2
        else:
            units.append((Parasha(p),))
            p += 1
    return units


@cache
def _cycle(hebrew_year: int, israel: bool) -> tuple[tuple[date, ShabbatReading], ...]:
    start = bereshit_shabbat(hebrew_year, israel=israel)
    end = bereshit_shabbat(hebrew_year + 1, israel=israel)
    units = _units(hebrew_year, israel)
    out: list[tuple[date, ShabbatReading]] = []
    idx = 0
    d = start
    while d < end:
        if shabbat_has_holiday_reading(d, israel=israel):
            out.append((d, ShabbatReading(d, (), True)))
        elif idx < len(units):
            out.append((d, ShabbatReading(d, units[idx], False)))
            idx += 1
        else:
            raise HebCalError(
                f"parasha schedule inconsistent for year {hebrew_year}: extra Shabbat"
            )
        d += timedelta(days=7)
    if idx != len(units):
        raise HebCalError(
            f"parasha schedule inconsistent for year {hebrew_year}: too few Shabbatot"
        )
    return tuple(out)


def reading_for_shabbat(shabbat: date, *, israel: bool) -> ShabbatReading:
    """Weekly reading for the given Shabbat date (raises if ``shabbat`` is not a Saturday)."""
    if not is_shabbat(shabbat):
        raise HebCalError("not a Shabbat (Saturday)")
    year = HebrewDate.from_gregorian(shabbat).year
    if shabbat < bereshit_shabbat(year, israel=israel):
        year -= 1  # Tishrei Shabbatot before Bereshit belong to the previous cycle
    for d, reading in _cycle(year, israel):
        if d == shabbat:
            return reading
    raise HebCalError("internal error: Shabbat not found in its cycle")  # pragma: no cover


def parasha_of_week(d: date, *, israel: bool) -> ShabbatReading:
    """Reading of the Shabbat on or after ``d`` (the Shabbat that ends ``d``'s week)."""
    shabbat = d + timedelta(days=(5 - d.weekday()) % 7)
    return reading_for_shabbat(shabbat, israel=israel)
