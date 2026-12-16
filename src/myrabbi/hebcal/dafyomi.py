"""Daf Yomi Bavli (the daily page of Talmud), cycles 1 onward.

Facts used (all checked against an independent implementation; see docs/CALENDAR_ZMANIM.md):

* Cycle 1 began 11 Sep 1923 (Berachot 2).
* Cycles 1-7 had 2702 days (Shekalim was learned as 12 dapim, 2-13).  From cycle 8
  (24 Jun 1975) Shekalim is learned as 21 dapim (2-22) and every cycle has 2711 days.
* Hence cycle 13 began 3 Aug 2012, cycle 14 began 5 Jan 2020, cycle 15 begins 8 Jun 2027.

The page lists below are the standard Daf Yomi division (Vilna pagination); Meilah ends at 22,
Kinnim is 23-25, Tamid 26-33, Midot 34-37, then Niddah 2-73.  The first folio of every other
tractate is 2.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from myrabbi.hebcal.errors import HebCalError

DAF_YOMI_START = date(1923, 9, 11)
SHEKALIM_CHANGE = date(1975, 6, 24)  # start of cycle 8: Shekalim 13 -> 22 dapim
OLD_CYCLE_DAYS = 2702
NEW_CYCLE_DAYS = 2711

# (tractate, first daf, last daf) in cycle order.  Shekalim's last daf is the post-1975 value.
_TRACTATES: tuple[tuple[str, int, int], ...] = (
    ("Berachot", 2, 64),
    ("Shabbat", 2, 157),
    ("Eruvin", 2, 105),
    ("Pesachim", 2, 121),
    ("Shekalim", 2, 22),
    ("Yoma", 2, 88),
    ("Sukkah", 2, 56),
    ("Beitzah", 2, 40),
    ("Rosh Hashana", 2, 35),
    ("Taanit", 2, 31),
    ("Megillah", 2, 32),
    ("Moed Katan", 2, 29),
    ("Chagigah", 2, 27),
    ("Yevamot", 2, 122),
    ("Ketubot", 2, 112),
    ("Nedarim", 2, 91),
    ("Nazir", 2, 66),
    ("Sotah", 2, 49),
    ("Gitin", 2, 90),
    ("Kiddushin", 2, 82),
    ("Baba Kamma", 2, 119),
    ("Baba Metzia", 2, 119),
    ("Baba Batra", 2, 176),
    ("Sanhedrin", 2, 113),
    ("Makkot", 2, 24),
    ("Shevuot", 2, 49),
    ("Avodah Zarah", 2, 76),
    ("Horayot", 2, 14),
    ("Zevachim", 2, 120),
    ("Menachot", 2, 110),
    ("Chullin", 2, 142),
    ("Bechorot", 2, 61),
    ("Arachin", 2, 34),
    ("Temurah", 2, 34),
    ("Keritot", 2, 28),
    ("Meilah", 2, 22),
    ("Kinnim", 23, 25),
    ("Tamid", 26, 33),
    ("Midot", 34, 37),
    ("Niddah", 2, 73),
)
_OLD_SHEKALIM_LAST = 13


@dataclass(frozen=True)
class DafYomi:
    cycle: int
    tractate: str
    daf: int
    day_in_cycle: int  # 1-based

    def __str__(self) -> str:
        return f"{self.tractate} {self.daf}"


def _pages(*, old_shekalim: bool) -> list[tuple[str, int]]:
    pages: list[tuple[str, int]] = []
    for name, first, last in _TRACTATES:
        if old_shekalim and name == "Shekalim":
            last = _OLD_SHEKALIM_LAST
        pages.extend((name, daf) for daf in range(first, last + 1))
    return pages


_NEW_PAGES = _pages(old_shekalim=False)
_OLD_PAGES = _pages(old_shekalim=True)


def cycle_length(cycle: int) -> int:
    if cycle < 1:
        raise HebCalError("cycle must be >= 1")
    return OLD_CYCLE_DAYS if cycle <= 7 else NEW_CYCLE_DAYS


def cycle_start(cycle: int) -> date:
    """Civil date of Berachot 2 for ``cycle``."""
    if cycle < 1:
        raise HebCalError("cycle must be >= 1")
    if cycle <= 8:
        return DAF_YOMI_START + timedelta(days=(cycle - 1) * OLD_CYCLE_DAYS)
    return SHEKALIM_CHANGE + timedelta(days=(cycle - 8) * NEW_CYCLE_DAYS)


def daf_yomi(d: date) -> DafYomi:
    """The Daf Yomi Bavli of civil date ``d`` (``d`` must be on/after 11 Sep 1923).

    Daf Yomi is a purely arithmetic daily cycle; there is no Shabbat/holiday exception
    (Yom Kippur included).
    """
    if d < DAF_YOMI_START:
        raise HebCalError("Daf Yomi began on 1923-09-11")
    if d < SHEKALIM_CHANGE:
        offset = (d - DAF_YOMI_START).days
        cycle = offset // OLD_CYCLE_DAYS + 1
        idx = offset % OLD_CYCLE_DAYS
        name, daf = _OLD_PAGES[idx]
    else:
        offset = (d - SHEKALIM_CHANGE).days
        cycle = 8 + offset // NEW_CYCLE_DAYS
        idx = offset % NEW_CYCLE_DAYS
        name, daf = _NEW_PAGES[idx]
    return DafYomi(cycle=cycle, tractate=name, daf=daf, day_in_cycle=idx + 1)
