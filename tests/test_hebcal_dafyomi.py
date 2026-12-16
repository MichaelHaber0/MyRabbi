"""Daf Yomi Bavli.

Reference kinds
---------------
A. Task anchors: cycle 14 began 2020-01-05 (Berachot 2).
B. hebcal.com API fixtures (v1.37.0, dev-time fetch): daily dapim 1923-09-11 .. 2100-12-31 agreed
   with this module for all 64,761 days; the dated pairs below are a sample of that comparison,
   chosen at every tractate boundary that is irregular (Shekalim, Meilah/Kinnim/Tamid/Midot,
   Niddah) and at the cycle seams, including the 1975 Shekalim change.
C. Arithmetic invariants of the 2711-day cycle and the 2702-day pre-1975 cycle.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from myrabbi.hebcal.dafyomi import (
    _NEW_PAGES,
    _OLD_PAGES,
    DAF_YOMI_START,
    NEW_CYCLE_DAYS,
    OLD_CYCLE_DAYS,
    SHEKALIM_CHANGE,
    cycle_length,
    cycle_start,
    daf_yomi,
)
from myrabbi.hebcal.errors import HebCalError


@pytest.mark.parametrize(
    ("d", "expected"),
    [
        (date(2020, 1, 5), "Berachot 2"),  # A: cycle 14 start
        (date(2020, 1, 4), "Niddah 73"),  # B: last day of cycle 13
        (date(2012, 8, 3), "Berachot 2"),  # B: cycle 13 start
        (date(2012, 8, 2), "Niddah 73"),  # B
        (date(2025, 1, 1), "Sanhedrin 15"),  # B
        (date(2025, 1, 2), "Sanhedrin 16"),  # B
        (date(2021, 3, 22), "Pesachim 121"),  # B
        (date(2021, 3, 23), "Shekalim 2"),  # B
        (date(2027, 2, 19), "Keritot 28"),  # B
        (date(2027, 2, 20), "Meilah 2"),  # B
        (date(2027, 3, 12), "Meilah 22"),  # B
        (date(2027, 3, 13), "Kinnim 23"),  # B
        (date(2027, 3, 15), "Kinnim 25"),  # B
        (date(2027, 3, 16), "Tamid 26"),  # B
        (date(2027, 3, 23), "Tamid 33"),  # B
        (date(2027, 3, 24), "Midot 34"),  # B
        (date(2027, 3, 27), "Midot 37"),  # B
        (date(2027, 3, 28), "Niddah 2"),  # B
        (date(2027, 6, 7), "Niddah 73"),  # B
        (date(2027, 6, 8), "Berachot 2"),  # B: cycle 15 start
    ],
)
def test_reference_dapim(d: date, expected: str) -> None:
    assert str(daf_yomi(d)) == expected


def test_cycle_14_started_2020_01_05_and_cycle_numbers() -> None:
    assert cycle_start(14) == date(2020, 1, 5)  # A
    assert daf_yomi(date(2020, 1, 5)).cycle == 14
    assert daf_yomi(date(2020, 1, 4)).cycle == 13
    assert daf_yomi(date(2012, 8, 3)).cycle == 13
    assert daf_yomi(date(2027, 6, 8)).cycle == 15
    assert cycle_start(13) == date(2012, 8, 3)
    assert cycle_start(15) == date(2027, 6, 8)


def test_cycle_one_starts_1923_09_11_and_cycle_8_on_the_shekalim_change() -> None:
    assert cycle_start(1) == DAF_YOMI_START == date(1923, 9, 11)
    assert cycle_start(8) == SHEKALIM_CHANGE == date(1975, 6, 24)  # B: hebcal Berachot 2
    assert str(daf_yomi(date(1923, 9, 11))) == "Berachot 2"  # B
    assert str(daf_yomi(date(1975, 6, 23))) == "Niddah 73"  # B
    assert str(daf_yomi(date(1975, 6, 24))) == "Berachot 2"  # B


def test_shekalim_was_13_dapim_before_cycle_8_and_22_after() -> None:
    # B: cycle 1 -> Shekalim 2 on 1924-11-27 ... Shekalim 13 on 1924-12-08, then Yoma 2.
    assert str(daf_yomi(date(1924, 11, 27))) == "Shekalim 2"
    assert str(daf_yomi(date(1924, 12, 8))) == "Shekalim 13"
    assert str(daf_yomi(date(1924, 12, 9))) == "Yoma 2"
    # B: cycle 9 -> Shekalim 22 on 1976-09-29, Yoma 2 the next day.
    assert str(daf_yomi(date(1976, 9, 29))) == "Shekalim 22"
    assert str(daf_yomi(date(1976, 9, 30))) == "Yoma 2"


def test_cycle_lengths_and_page_counts_agree() -> None:
    assert len(_NEW_PAGES) == NEW_CYCLE_DAYS == 2711
    assert len(_OLD_PAGES) == OLD_CYCLE_DAYS == 2702
    assert NEW_CYCLE_DAYS - OLD_CYCLE_DAYS == 9  # Shekalim 2..22 (21 days) vs 2..13 (12 days)
    assert all(cycle_length(c) == OLD_CYCLE_DAYS for c in range(1, 8))
    assert all(cycle_length(c) == NEW_CYCLE_DAYS for c in range(8, 20))


def test_cycle_starts_are_consistent_with_the_lengths() -> None:
    for c in range(1, 20):
        assert cycle_start(c + 1) - cycle_start(c) == timedelta(days=cycle_length(c))
    assert cycle_start(8) == DAF_YOMI_START + timedelta(days=7 * OLD_CYCLE_DAYS)


def test_every_day_has_exactly_one_daf_and_the_cycle_is_a_bijection() -> None:
    seen = set()
    for i in range(NEW_CYCLE_DAYS):
        r = daf_yomi(cycle_start(14) + timedelta(days=i))
        assert r.day_in_cycle == i + 1
        seen.add((r.tractate, r.daf))
    assert len(seen) == NEW_CYCLE_DAYS


def test_consecutive_days_advance_one_daf_or_start_next_tractate() -> None:
    prev = daf_yomi(date(2024, 1, 1))
    d = date(2024, 1, 2)
    for _ in range(3000):  # crosses a cycle seam
        cur = daf_yomi(d)
        if cur.tractate == prev.tractate:
            assert cur.daf == prev.daf + 1
        else:
            assert cur.daf in (2, 23, 26, 34)  # first daf of a tractate (incl. Kinnim/Tamid/Midot)
        prev = cur
        d += timedelta(days=1)


def test_yom_kippur_and_shabbat_have_a_daf_like_any_other_day() -> None:
    # Daf Yomi has no holiday exception: 2024-10-12 (Yom Kippur, Shabbat) continues the cycle.
    a, b, c = (daf_yomi(date(2024, 10, n)) for n in (11, 12, 13))
    assert (a.day_in_cycle + 1, b.day_in_cycle + 1) == (b.day_in_cycle, c.day_in_cycle)


def test_before_1923_is_rejected_and_bad_cycles_fail_closed() -> None:
    with pytest.raises(HebCalError):
        daf_yomi(date(1923, 9, 10))
    with pytest.raises(HebCalError):
        cycle_start(0)
    with pytest.raises(HebCalError):
        cycle_length(0)


def test_tractate_totals() -> None:
    names = [n for n, _ in _NEW_PAGES]
    assert len(set(names)) == 40  # tractates as divided by the Daf Yomi cycle (names as in hebcal)
    assert names.count("Berachot") == 63  # dapim 2..64
    assert names.count("Baba Batra") == 175  # dapim 2..176
    assert names.count("Shekalim") == 21 and [n for n, _ in _OLD_PAGES].count("Shekalim") == 12
