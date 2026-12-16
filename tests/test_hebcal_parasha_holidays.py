"""Parasha schedule, holidays, fast days, Rosh Chodesh, Omer, special Shabbatot.

Reference kinds
---------------
A. WELL-KNOWN anchors asserted from memory of widely published calendars (RH 5785, Pesach 5785,
   Tisha B'Av 5785 = Sunday 2025-08-03, ...), each also equal to the independent software below.
   (An earlier draft wrongly assumed Tisha B'Av 5785 was a postponed fast; the tests caught it.
   9 Av 5785 is itself a Sunday.  The postponed case used below is 9 Av 5782 = Shabbat 2022-08-06.)
B. HEBCAL-FIXTURE: values copied from hebcal.com's API (v1.37.0, fetched at dev time) for the years
   listed.  hebcal is an *independent software implementation*, not a halachic authority; the
   fixtures show that this module reproduces a widely used calendar, nothing more.
C. INVARIANTS that need no external data: the Torah cycle must contain each of the 53 portions once
   in order, Devarim on Shabbat Chazon, Nitzavim immediately before Rosh Hashana, etc.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from myrabbi.hebcal import holidays as H
from myrabbi.hebcal.errors import HebCalError
from myrabbi.hebcal.hebdate import HebrewDate, days_in_year
from myrabbi.hebcal.parasha import (
    _COMBINED,
    Pair,
    Parasha,
    _cycle,
    bereshit_shabbat,
    parasha_of_week,
    reading_for_shabbat,
)

# B: one full Torah cycle per (Hebrew year, israel) -- Bereshit Shabbat and the weekly names
# ("" = holiday Shabbat with no weekly parasha).
CYCLES: dict[tuple[int, bool], tuple[str, str]] = {
    (5780, False): (
        "2019-10-26",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel-Pekudei|Vayikra|Tzav||Shmini|Tazria-Metzora|Achrei Mot-Kedoshim|Emor|Behar-Bechukotai|Bamidbar||Nasso|Beha'alotcha|Sh'lach|Korach|Chukat-Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim-Vayeilech||Ha'azinu||",
    ),
    (5780, True): (
        "2019-10-26",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel-Pekudei|Vayikra|Tzav||Shmini|Tazria-Metzora|Achrei Mot-Kedoshim|Emor|Behar-Bechukotai|Bamidbar|Nasso|Beha'alotcha|Sh'lach|Korach|Chukat|Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim-Vayeilech||Ha'azinu||",
    ),
    (5782, False): (
        "2021-10-02",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel|Pekudei|Vayikra|Tzav|Shmini|Tazria|Metzora|||Achrei Mot|Kedoshim|Emor|Behar|Bechukotai|Bamidbar|Nasso|Beha'alotcha|Sh'lach|Korach|Chukat|Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim|Vayeilech|Ha'azinu|",
    ),
    (5782, True): (
        "2021-10-02",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel|Pekudei|Vayikra|Tzav|Shmini|Tazria|Metzora||Achrei Mot|Kedoshim|Emor|Behar|Bechukotai|Bamidbar|Nasso|Beha'alotcha|Sh'lach|Korach|Chukat|Balak|Pinchas|Matot|Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim|Vayeilech|Ha'azinu|",
    ),
    (5783, False): (
        "2022-10-22",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel-Pekudei|Vayikra|Tzav||Shmini|Tazria-Metzora|Achrei Mot-Kedoshim|Emor|Behar-Bechukotai|Bamidbar||Nasso|Beha'alotcha|Sh'lach|Korach|Chukat-Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim-Vayeilech||Ha'azinu||",
    ),
    (5783, True): (
        "2022-10-22",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel-Pekudei|Vayikra|Tzav||Shmini|Tazria-Metzora|Achrei Mot-Kedoshim|Emor|Behar-Bechukotai|Bamidbar|Nasso|Beha'alotcha|Sh'lach|Korach|Chukat|Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim-Vayeilech||Ha'azinu||",
    ),
    (5784, False): (
        "2023-10-14",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel|Pekudei|Vayikra|Tzav|Shmini|Tazria|Metzora||Achrei Mot|Kedoshim|Emor|Behar|Bechukotai|Bamidbar|Nasso|Beha'alotcha|Sh'lach|Korach|Chukat|Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim-Vayeilech|Ha'azinu||",
    ),
    (5784, True): (
        "2023-10-14",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel|Pekudei|Vayikra|Tzav|Shmini|Tazria|Metzora||Achrei Mot|Kedoshim|Emor|Behar|Bechukotai|Bamidbar|Nasso|Beha'alotcha|Sh'lach|Korach|Chukat|Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim-Vayeilech|Ha'azinu||",
    ),
    (5785, False): (
        "2024-10-26",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel|Pekudei|Vayikra|Tzav||Shmini|Tazria-Metzora|Achrei Mot-Kedoshim|Emor|Behar-Bechukotai|Bamidbar|Nasso|Beha'alotcha|Sh'lach|Korach|Chukat|Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim|Vayeilech|Ha'azinu|",
    ),
    (5785, True): (
        "2024-10-26",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel|Pekudei|Vayikra|Tzav||Shmini|Tazria-Metzora|Achrei Mot-Kedoshim|Emor|Behar-Bechukotai|Bamidbar|Nasso|Beha'alotcha|Sh'lach|Korach|Chukat|Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim|Vayeilech|Ha'azinu|",
    ),
    (5786, False): (
        "2025-10-18",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel-Pekudei|Vayikra|Tzav||Shmini|Tazria-Metzora|Achrei Mot-Kedoshim|Emor|Behar-Bechukotai|Bamidbar||Nasso|Beha'alotcha|Sh'lach|Korach|Chukat-Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim-Vayeilech||Ha'azinu||",
    ),
    (5786, True): (
        "2025-10-18",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel-Pekudei|Vayikra|Tzav||Shmini|Tazria-Metzora|Achrei Mot-Kedoshim|Emor|Behar-Bechukotai|Bamidbar|Nasso|Beha'alotcha|Sh'lach|Korach|Chukat|Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim-Vayeilech||Ha'azinu||",
    ),
    (5787, False): (
        "2026-10-10",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel|Pekudei|Vayikra|Tzav|Shmini|Tazria|Metzora||Achrei Mot|Kedoshim|Emor|Behar|Bechukotai|Bamidbar||Nasso|Beha'alotcha|Sh'lach|Korach|Chukat-Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim-Vayeilech||Ha'azinu||",
    ),
    (5787, True): (
        "2026-10-10",
        "Bereshit|Noach|Lech-Lecha|Vayera|Chayei Sara|Toldot|Vayetzei|Vayishlach|Vayeshev|Miketz|Vayigash|Vayechi|Shemot|Vaera|Bo|Beshalach|Yitro|Mishpatim|Terumah|Tetzaveh|Ki Tisa|Vayakhel|Pekudei|Vayikra|Tzav|Shmini|Tazria|Metzora||Achrei Mot|Kedoshim|Emor|Behar|Bechukotai|Bamidbar|Nasso|Beha'alotcha|Sh'lach|Korach|Chukat|Balak|Pinchas|Matot-Masei|Devarim|Vaetchanan|Eikev|Re'eh|Shoftim|Ki Teitzei|Ki Tavo|Nitzavim-Vayeilech||Ha'azinu||",
    ),
}

DIA: tuple[tuple[str, str], ...] = (
    ("2025-01-01", "chanukah:7"),
    ("2025-01-02", "chanukah:8"),
    ("2025-01-10", "asara_btevet"),
    ("2025-02-13", "tu_bishvat"),
    ("2025-03-13", "taanit_esther"),
    ("2025-03-14", "purim"),
    ("2025-03-15", "shushan_purim"),
    ("2025-04-10", "taanit_bechorot"),
    ("2025-04-13", "pesach:1"),
    ("2025-04-14", "pesach:2"),
    ("2025-04-15", "pesach:3"),
    ("2025-04-16", "pesach:4"),
    ("2025-04-17", "pesach:5"),
    ("2025-04-18", "pesach:6"),
    ("2025-04-19", "pesach:7"),
    ("2025-04-20", "pesach:8"),
    ("2025-05-12", "pesach_sheni"),
    ("2025-05-16", "lag_baomer"),
    ("2025-06-02", "shavuot:1"),
    ("2025-06-03", "shavuot:2"),
    ("2025-07-13", "seventeen_tammuz"),
    ("2025-08-03", "tisha_bav"),
    ("2025-08-09", "tu_bav"),
    ("2025-09-23", "rosh_hashana:1"),
    ("2025-09-24", "rosh_hashana:2"),
    ("2025-09-25", "tzom_gedaliah"),
    ("2025-10-02", "yom_kippur"),
    ("2025-10-07", "sukkot:1"),
    ("2025-10-08", "sukkot:2"),
    ("2025-10-09", "sukkot:3"),
    ("2025-10-10", "sukkot:4"),
    ("2025-10-11", "sukkot:5"),
    ("2025-10-12", "sukkot:6"),
    ("2025-10-13", "sukkot:7"),
    ("2025-10-14", "shmini_atzeret"),
    ("2025-10-15", "simchat_torah"),
    ("2025-12-15", "chanukah:1"),
    ("2025-12-16", "chanukah:2"),
    ("2025-12-17", "chanukah:3"),
    ("2025-12-18", "chanukah:4"),
    ("2025-12-19", "chanukah:5"),
    ("2025-12-20", "chanukah:6"),
    ("2025-12-21", "chanukah:7"),
    ("2025-12-22", "chanukah:8"),
    ("2025-12-30", "asara_btevet"),
)

DIA_ONLY: tuple[tuple[str, str], ...] = (
    ("2025-04-20", "pesach:8"),
    ("2025-06-03", "shavuot:2"),
    ("2025-10-15", "simchat_torah"),
)


# -- parasha: fixtures -------------------------------------------------------------------------


@pytest.mark.parametrize(("year", "israel"), sorted(CYCLES))
def test_full_cycle_matches_reference(year: int, israel: bool) -> None:
    start, joined = CYCLES[(year, israel)]
    names = joined.split("|")
    d = date.fromisoformat(start)
    assert bereshit_shabbat(year, israel=israel) == d
    for expected in names:
        reading = reading_for_shabbat(d, israel=israel)
        assert (reading.name or "") == expected, (d, israel)
        assert reading.is_holiday_shabbat == (expected == "")
        d += timedelta(days=7)
    assert bereshit_shabbat(year + 1, israel=israel) == d  # the cycle ends exactly at next Bereshit


def test_israel_and_diaspora_diverge_after_pesach_on_shabbat_5782() -> None:
    # 22 Nisan 5782 = Shabbat 2022-04-23: 8th day of Pesach in the diaspora, ordinary in Israel.
    assert reading_for_shabbat(date(2022, 4, 23), israel=False).is_holiday_shabbat
    assert reading_for_shabbat(date(2022, 4, 23), israel=True).name == "Achrei Mot"  # B
    # The diaspora catches up by combining Matot-Masei; Israel reads them separately.
    assert reading_for_shabbat(date(2022, 7, 30), israel=False).name == "Matot-Masei"  # B
    assert reading_for_shabbat(date(2022, 7, 23), israel=True).name == "Matot"  # B
    assert reading_for_shabbat(date(2022, 7, 30), israel=True).name == "Masei"  # B


def test_known_readings_5785() -> None:
    assert reading_for_shabbat(date(2024, 10, 26), israel=False).name == "Bereshit"  # B
    assert (
        reading_for_shabbat(date(2025, 4, 12), israel=False).name == "Tzav"
    )  # B (Shabbat HaGadol)
    assert reading_for_shabbat(date(2025, 4, 19), israel=False).name is None  # Pesach VII
    assert reading_for_shabbat(date(2025, 5, 31), israel=False).name == "Bamidbar"  # B
    assert (
        reading_for_shabbat(date(2025, 8, 2), israel=False).name == "Devarim"
    )  # Shabbat Chazon (8 Av)


def test_parasha_of_week_uses_the_shabbat_on_or_after() -> None:
    assert (
        parasha_of_week(date(2025, 1, 5), israel=False).name == "Vayechi"
    )  # Sunday -> Shabbat 1/11
    assert parasha_of_week(date(2025, 1, 4), israel=False).name == "Vayigash"  # Shabbat itself
    assert parasha_of_week(date(2025, 1, 10), israel=False).name == "Vayechi"  # Friday


def test_combined_readings_expose_both_portions() -> None:
    r = reading_for_shabbat(date(2025, 5, 3), israel=False)  # Tazria-Metzora (B)
    assert r.is_combined
    assert r.parashot == (Parasha.TAZRIA, Parasha.METZORA)
    assert r.name == "Tazria-Metzora"


def test_non_saturday_is_rejected() -> None:
    with pytest.raises(HebCalError):
        reading_for_shabbat(date(2025, 1, 3), israel=False)


# -- parasha: invariants that do not depend on any external data (kind C) ----------------------


@pytest.mark.parametrize("israel", [False, True])
def test_every_cycle_5600_to_6000_is_consistent(israel: bool) -> None:
    for year in range(5600, 6000):
        _cycle(year, israel)  # raises HebCalError if slots != readings


@pytest.mark.parametrize("israel", [False, True])
def test_each_portion_read_once_in_order(israel: bool) -> None:
    for year in range(5700, 5900, 3):
        seq = [p for _, r in _cycle(year, israel) for p in r.parashot]
        assert seq == list(Parasha)[: Parasha.HAAZINU + 1]


@pytest.mark.parametrize("israel", [False, True])
def test_devarim_is_shabbat_chazon_and_nitzavim_precedes_rosh_hashana(israel: bool) -> None:
    for year in range(5700, 5900):
        by_date = dict(_cycle(year, israel))
        tisha_bav = HebrewDate(year, 5, 9).to_gregorian()
        shabbat_chazon = tisha_bav - timedelta(days=(tisha_bav.weekday() - 5) % 7)
        assert by_date[shabbat_chazon].parashot == (Parasha.DEVARIM,)
        rosh_hashana = HebrewDate(year + 1, 7, 1).to_gregorian()
        erev_shabbat = rosh_hashana - timedelta(days=(rosh_hashana.weekday() - 5) % 7 or 7)
        assert Parasha.NITZAVIM in by_date[erev_shabbat].parashot


@pytest.mark.parametrize("israel", [False, True])
def test_bamidbar_is_always_read_before_shavuot(israel: bool) -> None:
    for year in range(5700, 5900):
        shavuot = HebrewDate(year, 3, 6).to_gregorian()
        shabbat_before = shavuot - timedelta(days=(shavuot.weekday() - 5) % 7 or 7)
        bamidbar = next(d for d, r in _cycle(year, israel) if Parasha.BAMIDBAR in r.parashot)
        assert bamidbar < shavuot
        # Bamidbar is on the Shabbat before Shavuot or the one before that (then Nasso follows it).
        assert bamidbar in (shabbat_before, shabbat_before - timedelta(days=7))
        if bamidbar == shabbat_before - timedelta(days=7):
            assert Parasha.NASSO in reading_for_shabbat(shabbat_before, israel=israel).parashot


def test_diaspora_reads_nasso_only_after_bamidbar_and_never_on_shavuot_itself() -> None:
    for year in range(5700, 5900):
        cycle = _cycle(year, False)
        nasso = next(d for d, r in cycle if Parasha.NASSO in r.parashot)
        assert not H.shabbat_has_holiday_reading(nasso, israel=False)


def test_israel_never_reads_a_later_portion_than_the_diaspora_and_resyncs() -> None:
    for year in range(5700, 5900):
        dia = {d: r for d, r in _cycle(year, False)}
        isr = {d: r for d, r in _cycle(year, True)}
        for d in dia:
            if dia[d].parashot and isr[d].parashot:
                assert isr[d].parashot[0] >= dia[d].parashot[0]  # Israel is ahead or level
        # the last weeks (from Devarim on) are identical everywhere
        devarim = next(d for d, r in dia.items() if Parasha.DEVARIM in r.parashot)
        for d in dia:
            if d >= devarim:
                assert dia[d].parashot == isr[d].parashot


def test_only_the_seven_traditional_pairs_are_ever_combined() -> None:
    allowed = {p.value for p in Pair}
    for year in range(5700, 5900):
        for israel in (False, True):
            for _, r in _cycle(year, israel):
                if r.is_combined:
                    assert r.parashot in allowed


def test_nitzavim_vayeilech_combined_iff_next_rosh_hashana_thursday_or_shabbat() -> None:
    for year in range(5700, 5900):
        next_rh_weekday = HebrewDate(year + 1, 7, 1).weekday_sunday0
        combined = any(
            r.parashot == (Parasha.NITZAVIM, Parasha.VAYEILECH) for _, r in _cycle(year, False)
        )
        assert combined == (next_rh_weekday in (4, 6))


def test_leap_years_never_combine_the_pre_shavuot_pairs_in_israel_except_none() -> None:
    # In leap years the spring portions (Vayakhel..Bechukotai) are never combined.
    for year in range(5700, 5900):
        if days_in_year(year) < 383:
            continue
        for israel in (False, True):
            for _, r in _cycle(year, israel):
                if r.is_combined:
                    assert r.parashot[0] >= Parasha.CHUKAT or r.parashot[0] == Parasha.NITZAVIM


def test_year_type_table_covers_the_fourteen_keviyot() -> None:
    seen = set()
    for year in range(5600, 6000):
        seen.add((HebrewDate(year, 7, 1).weekday_sunday0, days_in_year(year)))
    assert seen == set(_COMBINED)
    assert len(_COMBINED) == 14


def test_all_53_weekly_portions_have_names_and_vezot_haberakhah_is_not_a_weekly_reading() -> None:
    assert len({p.english for p in Parasha}) == 54
    all_weekly = {
        p for year in range(5780, 5790) for _, r in _cycle(year, False) for p in r.parashot
    }
    assert Parasha.VEZOT_HABERAKHAH not in all_weekly


# -- holidays ----------------------------------------------------------------------------------


def _occurrences_2025(israel: bool) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    d = date(2025, 1, 1)
    while d.year == 2025:
        for occ in H.holidays_on(d, israel=israel):
            if occ.holiday is not H.Holiday.ROSH_CHODESH:
                out.add((d.isoformat(), occ.key))
        d += timedelta(days=1)
    return out


def test_diaspora_holidays_2025_match_reference() -> None:
    assert _occurrences_2025(israel=False) == set(DIA)


def test_israel_holidays_2025_differ_only_by_second_days() -> None:
    il = _occurrences_2025(israel=True)
    dia = set(DIA)
    assert dia - il == set(DIA_ONLY) | {
        ("2025-10-15", "simchat_torah")
    }  # IL: SA + ST on 22 Tishrei
    assert il - dia == {("2025-10-14", "simchat_torah")}
    assert not any(k in ("pesach:8", "shavuot:2") for _, k in il)


def test_anchor_dates_5785_5786() -> None:
    def on(d: date, israel: bool = False) -> set[str]:
        return {o.key for o in H.holidays_on(d, israel=israel)}

    assert "rosh_hashana:1" in on(date(2024, 10, 3))  # A
    assert "yom_kippur" in on(date(2024, 10, 12))  # A
    assert "sukkot:1" in on(date(2024, 10, 17))  # A (15 Tishrei)
    assert "shmini_atzeret" in on(date(2024, 10, 24))  # A (22 Tishrei)
    assert "pesach:1" in on(date(2025, 4, 13))  # A
    assert "shavuot:1" in on(date(2025, 6, 2))  # A
    assert "purim" in on(date(2025, 3, 14))  # A
    assert "tisha_bav" in on(date(2025, 8, 3))  # A: 9 Av 5785 is Sunday; Shabbat 2025-08-02 is 8 Av
    assert "chanukah:1" in on(date(2024, 12, 26))  # A: 25 Kislev 5785 (candles from evening 12/25)


def test_fast_days_move_off_shabbat() -> None:
    # 9 Av 5782 = Shabbat 2022-08-06 -> observed Sunday 2022-08-07 (B: hebcal "(observed)")
    assert HebrewDate(5782, 5, 9).to_gregorian() == date(2022, 8, 6)
    assert H.fast_date(H.FastDay.TISHA_BAV, 5782) == date(2022, 8, 7)
    # 9 Av 5785 is itself a Sunday (2025-08-03): no shift
    assert H.fast_date(H.FastDay.TISHA_BAV, 5785) == date(2025, 8, 3)
    assert HebrewDate(5785, 5, 9).to_gregorian() == date(2025, 8, 3)
    # 17 Tammuz 5782 = Shabbat 2022-07-16 -> Sunday (B)
    assert H.fast_date(H.FastDay.SEVENTEEN_TAMMUZ, 5782) == date(2022, 7, 17)
    # 3 Tishrei 5785 = Shabbat 2024-10-05 -> Sunday
    assert H.fast_date(H.FastDay.TZOM_GEDALIAH, 5785) == date(2024, 10, 6)
    # 13 Adar II 5784 = Shabbat 2024-03-23 -> Thursday 2024-03-21 (Purim is Sunday)
    assert H.fast_date(H.FastDay.TAANIT_ESTHER, 5784) == date(2024, 3, 21)
    # 17 Tammuz 5785 = Sunday 2025-07-13 stays
    assert H.fast_date(H.FastDay.SEVENTEEN_TAMMUZ, 5785) == date(2025, 7, 13)


def test_yom_kippur_and_asara_btevet_never_move() -> None:
    assert HebrewDate(5785, 7, 10).to_gregorian().weekday() == 5  # YK on Shabbat stays
    assert H.fast_date(H.FastDay.YOM_KIPPUR, 5785) == date(2024, 10, 12)
    for y in range(5700, 5800):
        assert H.fast_date(H.FastDay.ASARA_BTEVET, y) == HebrewDate(y, 10, 10).to_gregorian()


def test_fast_day_on_roundtrip() -> None:
    assert H.fast_day_on(date(2025, 8, 3)) is H.FastDay.TISHA_BAV
    assert H.fast_day_on(date(2022, 8, 7)) is H.FastDay.TISHA_BAV
    assert H.fast_day_on(date(2022, 8, 6)) is None  # Shabbat 9 Av: the fast is deferred a day
    assert H.fast_day_on(date(2025, 3, 13)) is H.FastDay.TAANIT_ESTHER


def test_no_fast_day_ever_falls_on_shabbat_except_yom_kippur() -> None:
    for y in range(5700, 5900):
        for fast in H.FastDay:
            d = H.fast_date(fast, y)
            if fast is not H.FastDay.YOM_KIPPUR:
                assert d.weekday() != 5


def test_taanit_esther_never_on_friday_or_shabbat() -> None:
    for y in range(5700, 5900):
        assert H.fast_date(H.FastDay.TAANIT_ESTHER, y).weekday() not in (4, 5)


def test_chanukah_spans_eight_days_and_crosses_into_tevet() -> None:
    for y in (5784, 5785, 5786):
        start = HebrewDate(y, 9, 25).to_gregorian()
        for n in range(1, 9):
            keys = {o.key for o in H.holidays_on(start + timedelta(days=n - 1), israel=False)}
            assert f"chanukah:{n}" in keys
        assert not any(
            o.holiday is H.Holiday.CHANUKAH
            for o in H.holidays_on(start + timedelta(days=8), israel=False)
        )
    # last day is 2 Tevet in a 30-day Kislev year, 3 Tevet when Kislev has 29 days
    assert (
        HebrewDate.from_gregorian(HebrewDate(5785, 9, 25).to_gregorian() + timedelta(days=7)).day
        == 2
    )
    assert (
        HebrewDate.from_gregorian(HebrewDate(5784, 9, 25).to_gregorian() + timedelta(days=7)).day
        == 3
    )


def test_purim_is_adar_ii_in_leap_years_and_purim_katan_in_adar_i() -> None:
    assert H.adar_month(5784) == 13 and H.adar_month(5785) == 12
    assert HebrewDate(5784, 13, 14).to_gregorian() == date(2024, 3, 24)  # B
    keys = {o.key for o in H.holidays_on(HebrewDate(5784, 12, 14).to_gregorian(), israel=False)}
    assert keys == {"purim_katan"}
    keys = {o.key for o in H.holidays_on(HebrewDate(5785, 12, 14).to_gregorian(), israel=False)}
    assert keys == {"purim"}


def test_yom_tov_and_chol_hamoed_sets_differ_by_region() -> None:
    d2 = HebrewDate(5786, 7, 16).to_gregorian()  # 2nd day of Sukkot
    assert H.is_yom_tov(d2, israel=False) and not H.is_yom_tov(d2, israel=True)
    assert H.is_chol_hamoed(d2, israel=True) and not H.is_chol_hamoed(d2, israel=False)
    pesach8 = HebrewDate(5785, 1, 22).to_gregorian()
    assert H.is_yom_tov(pesach8, israel=False) and not H.is_yom_tov(pesach8, israel=True)
    assert H.is_erev_yom_tov(date(2025, 4, 12), israel=False)  # eve of Pesach
    assert H.is_erev_yom_tov(date(2025, 4, 18), israel=False)  # eve of the 7th day
    assert not H.is_erev_yom_tov(date(2025, 4, 14), israel=True)  # Chol HaMoed follows (Israel)


def test_shabbat_chol_hamoed_displaces_the_parasha() -> None:
    assert H.shabbat_has_holiday_reading(date(2022, 4, 16), israel=False)  # Pesach day 1 on Shabbat
    assert not H.shabbat_has_holiday_reading(date(2022, 4, 23), israel=True)
    assert H.shabbat_has_holiday_reading(date(2022, 4, 23), israel=False)
    assert not H.shabbat_has_holiday_reading(date(2025, 4, 12), israel=False)  # Shabbat HaGadol
    assert not H.shabbat_has_holiday_reading(date(2025, 4, 13), israel=False)  # not a Saturday


def test_rosh_chodesh_one_and_two_day_months() -> None:
    def rc(d: date) -> list[int | None]:
        return [
            o.day_number
            for o in H.holidays_on(d, israel=False)
            if o.holiday is H.Holiday.ROSH_CHODESH
        ]

    assert rc(date(2025, 10, 22)) == [1] and rc(date(2025, 10, 23)) == [
        2
    ]  # B: Cheshvan (Tishrei=30)
    assert rc(date(2025, 4, 28)) == [1] and rc(date(2025, 4, 29)) == [2]  # B: Iyyar
    assert rc(date(2025, 1, 30)) == [1] or rc(date(2025, 1, 30)) == [
        2
    ]  # Sh'vat 5785 begins 2025-01-30
    assert rc(date(2025, 9, 23)) == []  # 1 Tishrei is Rosh Hashana, not Rosh Chodesh
    assert rc(date(2025, 9, 22)) == []  # Elul has 29 days; no RC on its last day


def test_rosh_chodesh_dates_2025_match_reference() -> None:
    expected = {  # B: hebcal "Rosh Chodesh" items, 2025
        date(2025, 1, 30), date(2025, 2, 28), date(2025, 3, 1), date(2025, 3, 30),
        date(2025, 4, 28), date(2025, 4, 29), date(2025, 5, 28), date(2025, 6, 26),
        date(2025, 6, 27), date(2025, 7, 26), date(2025, 8, 24), date(2025, 8, 25),
        date(2025, 10, 22), date(2025, 10, 23), date(2025, 11, 21), date(2025, 12, 20),
        date(2025, 12, 21), date(2025, 1, 1),
    }  # fmt: skip
    got = set()
    d = date(2025, 1, 1)
    while d.year == 2025:
        if any(o.holiday is H.Holiday.ROSH_CHODESH for o in H.holidays_on(d, israel=False)):
            got.add(d)
        d += timedelta(days=1)
    assert got == expected


# -- omer --------------------------------------------------------------------------------------


def test_omer_boundaries_2025() -> None:
    assert H.omer_count_for_hebrew_day(date(2025, 4, 13)) is None  # 15 Nisan
    assert (
        H.omer_count_for_hebrew_day(date(2025, 4, 14)) == 1
    )  # 16 Nisan (B: hebcal dates day 1 here)
    assert H.omer_count_for_hebrew_day(date(2025, 6, 1)) == 49  # 5 Sivan
    assert H.omer_count_for_hebrew_day(date(2025, 6, 2)) is None  # Shavuot


def test_omer_evening_count_is_the_night_before_the_hebrew_day() -> None:
    assert (
        H.omer_count_for_evening_after(date(2025, 4, 13)) == 1
    )  # first count: evening of Pesach day 1
    assert H.omer_count_for_evening_after(date(2025, 5, 31)) == 49
    assert H.omer_count_for_evening_after(date(2025, 6, 1)) is None
    assert H.omer_count_for_evening_after(date(2025, 4, 12)) is None  # erev Pesach: not yet


def test_omer_has_exactly_49_days_every_year() -> None:
    for year in range(5780, 5800):
        days = [
            H.omer_day_of_hebrew_date(
                HebrewDate.from_gregorian(HebrewDate(year, 1, 1).to_gregorian() + timedelta(days=i))
            )
            for i in range(0, 80)
        ]
        counts = [x for x in days if x is not None]
        assert counts == list(range(1, 50))


# -- special Shabbatot -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("d", "expected"),
    [
        (date(2025, 3, 1), H.SpecialShabbat.SHEKALIM),  # B
        (date(2025, 3, 8), H.SpecialShabbat.ZACHOR),  # B
        (date(2025, 3, 22), H.SpecialShabbat.PARAH),  # B
        (date(2025, 3, 29), H.SpecialShabbat.HACHODESH),  # B
        (date(2025, 4, 12), H.SpecialShabbat.HAGADOL),  # B
        (date(2025, 8, 2), H.SpecialShabbat.CHAZON),  # B
        (date(2022, 8, 6), H.SpecialShabbat.CHAZON),  # B: 9 Av itself is Shabbat
        (date(2025, 8, 9), H.SpecialShabbat.NACHAMU),  # B
        (date(2025, 9, 27), H.SpecialShabbat.SHUVA),  # B
        (
            date(2023, 9, 23),
            H.SpecialShabbat.SHUVA,
        ),  # B: RH 5784 was Shabbat; Shuva is the next one
    ],
)
def test_special_shabbatot(d: date, expected: H.SpecialShabbat) -> None:
    assert H.special_shabbat(d, israel=False) is expected


def test_special_shabbat_none_for_ordinary_or_non_shabbat() -> None:
    assert H.special_shabbat(date(2025, 1, 4), israel=False) is None
    assert H.special_shabbat(date(2025, 3, 2), israel=False) is None  # Sunday
    assert H.special_shabbat(date(2023, 9, 16), israel=False) is None  # RH itself on Shabbat


def test_four_parshiyot_order_each_year() -> None:
    for y in range(5700, 5900):
        found = {}
        d = HebrewDate(y, 11, 1).to_gregorian()
        end = HebrewDate(y, 1, 15).to_gregorian()
        while d < end:
            s = H.special_shabbat(d, israel=False)
            if s in (
                H.SpecialShabbat.SHEKALIM,
                H.SpecialShabbat.ZACHOR,
                H.SpecialShabbat.PARAH,
                H.SpecialShabbat.HACHODESH,
            ):
                found[s] = d
            d += timedelta(days=1)
        assert len(found) == 4
        assert (
            found[H.SpecialShabbat.SHEKALIM]
            < found[H.SpecialShabbat.ZACHOR]
            < found[H.SpecialShabbat.PARAH]
            < found[H.SpecialShabbat.HACHODESH]
        )
