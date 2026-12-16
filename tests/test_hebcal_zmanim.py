"""Zmanim: reference comparison, independent second implementation, invariants, conventions.

Reference kinds
---------------
B. HEBCAL-FIXTURE: minute-resolution values from hebcal.com's /zmanim API (v1.37.0, fetched at dev
   time) for 13 city/date pairs.  hebcal uses its own port of the NOAA algorithm and *rounds to the
   minute*, so the tolerance is 75 s.  This is a software cross-check; **no NOAA-published table
   was available in the sandbox, so agreement with NOAA's own published values is UNVERIFIED.**
   (Observed worst case over the 16 cities x 10 dates x 17 zmanim dev-time grid: 32 s.)
C. INDEPENDENT-IMPLEMENTATION: a USNO "low precision" solar position (different series from the
   NOAA formulas), Greenwich sidereal time and bisection on altitude -- no equation of time, no hour
   angle closed form -- is written below and compared on a grid of latitudes/longitudes/dates.
D. PHYSICAL INVARIANTS: ordering, equinox day length at the equator (~12 h 07 m with refraction and
   semi-diameter), monotone latitude trends, hemispheric symmetry.
No test asserts that any convention is halachically correct.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest

from myrabbi.hebcal import zmanim as Z
from myrabbi.hebcal.errors import ConventionRequired, HebCalError
from myrabbi.hebcal.holidays import FastDay
from myrabbi.hebcal.solar import elevation_dip_degrees

CITIES = {
    "NYC": (40.7128, -74.0060, "America/New_York"),
    "JLM": (31.7683, 35.2137, "Asia/Jerusalem"),
    "LON": (51.5074, -0.1278, "Europe/London"),
    "LAX": (34.0522, -118.2437, "America/Los_Angeles"),
    "SYD": (-33.8688, 151.2093, "Australia/Sydney"),
    "JNB": (-26.2041, 28.0473, "Africa/Johannesburg"),
    "MOW": (55.7558, 37.6173, "Europe/Moscow"),
    "BUE": (-34.6037, -58.3816, "America/Argentina/Buenos_Aires"),
    "SIN": (1.3521, 103.8198, "Asia/Singapore"),
    "ANC": (61.2181, -149.9003, "America/Anchorage"),
}
SEA = Z.Horizon.SEA_LEVEL
GRA = Z.DayModel.GRA_SUNRISE_SUNSET


def loc(code: str, elevation: float | None = None) -> Z.Location:
    lat, lon, tz = CITIES[code]
    return Z.Location(lat, lon, tz, elevation)


def t(res: Z.ZmanResult) -> Z.ZmanTime:
    assert isinstance(res, Z.ZmanTime), res
    return res


# B: hebcal key -> the explicitly named function of this module that defines the same thing.
HEBCAL_KEYS: dict[str, Callable[[Z.Location, date], Z.ZmanResult]] = {
    "sunrise": lambda L, d: Z.sunrise(L, d, SEA),
    "sunset": lambda L, d: Z.sunset(L, d, SEA),
    "alotHaShachar": Z.alot_hashachar_16_1_degrees,
    "misheyakir": Z.misheyakir_11_5_degrees,
    "sofZmanShma": lambda L, d: Z.sof_zman_shma_gra(L, d, SEA),
    "sofZmanShmaMGA": lambda L, d: Z.sof_zman_shma_mga_72(L, d, SEA),
    "sofZmanShmaMGA16Point1": lambda L, d: Z.sof_zman_shma(L, d, Z.DayModel.MGA_16_1_DEGREES, SEA),
    "sofZmanTfilla": lambda L, d: Z.sof_zman_tefilla_gra(L, d, SEA),
    "sofZmanTfillaMGA": lambda L, d: Z.sof_zman_tefilla_mga_72(L, d, SEA),
    "chatzot": lambda L, d: Z.chatzot_midpoint_sunrise_sunset(L, d, SEA),
    "minchaGedola": lambda L, d: Z.mincha_gedola(L, d, GRA, SEA),
    "minchaKetana": lambda L, d: Z.mincha_ketana(L, d, GRA, SEA),
    "plagHaMincha": lambda L, d: Z.plag_hamincha(L, d, GRA, SEA),
    "tzeit85deg": Z.tzeit_8_5_degrees,
    "tzeit7083deg": Z.tzeit_7_083_degrees,
    "tzeit72min": lambda L, d: Z.tzeit_72_minutes(L, d, SEA),
    "tzeit42min": lambda L, d: Z.tzeit_42_minutes(L, d, SEA),
}

# (city, date, {hebcal key: ISO time with offset, or None where hebcal gives no time})
HEBCAL_CASES = (
    (
        "NYC",
        "2025-03-09",
        {
            "sunrise": "2025-03-09T07:17:00-04:00",
            "sunset": "2025-03-09T18:57:00-04:00",
            "alotHaShachar": "2025-03-09T05:56:00-04:00",
            "misheyakir": "2025-03-09T06:21:00-04:00",
            "sofZmanShma": "2025-03-09T10:12:00-04:00",
            "sofZmanShmaMGA": "2025-03-09T09:36:00-04:00",
            "sofZmanShmaMGA16Point1": "2025-03-09T09:31:00-04:00",
            "sofZmanTfilla": "2025-03-09T11:10:00-04:00",
            "sofZmanTfillaMGA": "2025-03-09T10:46:00-04:00",
            "chatzot": "2025-03-09T13:07:00-04:00",
            "minchaGedola": "2025-03-09T13:36:00-04:00",
            "minchaKetana": "2025-03-09T16:31:00-04:00",
            "plagHaMincha": "2025-03-09T17:44:00-04:00",
            "tzeit85deg": "2025-03-09T19:37:00-04:00",
            "tzeit7083deg": "2025-03-09T19:30:00-04:00",
            "tzeit72min": "2025-03-09T20:09:00-04:00",
            "tzeit42min": "2025-03-09T19:39:00-04:00",
        },
    ),
    (
        "NYC",
        "2025-11-02",
        {
            "sunrise": "2025-11-02T06:28:00-05:00",
            "sunset": "2025-11-02T16:51:00-05:00",
            "alotHaShachar": "2025-11-02T05:05:00-05:00",
            "misheyakir": "2025-11-02T05:30:00-05:00",
            "sofZmanShma": "2025-11-02T09:04:00-05:00",
            "sofZmanShmaMGA": "2025-11-02T08:28:00-05:00",
            "sofZmanShmaMGA16Point1": "2025-11-02T08:22:00-05:00",
            "sofZmanTfilla": "2025-11-02T09:55:00-05:00",
            "sofZmanTfillaMGA": "2025-11-02T09:31:00-05:00",
            "chatzot": "2025-11-02T11:39:00-05:00",
            "minchaGedola": "2025-11-02T12:05:00-05:00",
            "minchaKetana": "2025-11-02T14:41:00-05:00",
            "plagHaMincha": "2025-11-02T15:46:00-05:00",
            "tzeit85deg": "2025-11-02T17:33:00-05:00",
            "tzeit7083deg": "2025-11-02T17:25:00-05:00",
            "tzeit72min": "2025-11-02T18:03:00-05:00",
            "tzeit42min": "2025-11-02T17:33:00-05:00",
        },
    ),
    (
        "JLM",
        "2025-03-28",
        {
            "sunrise": "2025-03-28T06:33:00+03:00",
            "sunset": "2025-03-28T18:56:00+03:00",
            "alotHaShachar": "2025-03-28T05:20:00+03:00",
            "misheyakir": "2025-03-28T05:42:00+03:00",
            "sofZmanShma": "2025-03-28T09:39:00+03:00",
            "sofZmanShmaMGA": "2025-03-28T09:03:00+03:00",
            "sofZmanShmaMGA16Point1": "2025-03-28T09:02:00+03:00",
            "sofZmanTfilla": "2025-03-28T10:40:00+03:00",
            "sofZmanTfillaMGA": "2025-03-28T10:16:00+03:00",
            "chatzot": "2025-03-28T12:44:00+03:00",
            "minchaGedola": "2025-03-28T13:15:00+03:00",
            "minchaKetana": "2025-03-28T16:21:00+03:00",
            "plagHaMincha": "2025-03-28T17:39:00+03:00",
            "tzeit85deg": "2025-03-28T19:32:00+03:00",
            "tzeit7083deg": "2025-03-28T19:26:00+03:00",
            "tzeit72min": "2025-03-28T20:08:00+03:00",
            "tzeit42min": "2025-03-28T19:38:00+03:00",
        },
    ),
    (
        "JLM",
        "2025-10-26",
        {
            "sunrise": "2025-10-26T05:51:00+02:00",
            "sunset": "2025-10-26T16:55:00+02:00",
            "alotHaShachar": "2025-10-26T04:38:00+02:00",
            "misheyakir": "2025-10-26T04:59:00+02:00",
            "sofZmanShma": "2025-10-26T08:37:00+02:00",
            "sofZmanShmaMGA": "2025-10-26T08:01:00+02:00",
            "sofZmanShmaMGA16Point1": "2025-10-26T08:00:00+02:00",
            "sofZmanTfilla": "2025-10-26T09:32:00+02:00",
            "sofZmanTfillaMGA": "2025-10-26T09:08:00+02:00",
            "chatzot": "2025-10-26T11:23:00+02:00",
            "minchaGedola": "2025-10-26T11:51:00+02:00",
            "minchaKetana": "2025-10-26T14:37:00+02:00",
            "plagHaMincha": "2025-10-26T15:46:00+02:00",
            "tzeit85deg": "2025-10-26T17:32:00+02:00",
            "tzeit7083deg": "2025-10-26T17:25:00+02:00",
            "tzeit72min": "2025-10-26T18:07:00+02:00",
            "tzeit42min": "2025-10-26T17:37:00+02:00",
        },
    ),
    (
        "SYD",
        "2025-06-21",
        {
            "sunrise": "2025-06-21T07:00:00+10:00",
            "sunset": "2025-06-21T16:54:00+10:00",
            "alotHaShachar": "2025-06-21T05:40:00+10:00",
            "misheyakir": "2025-06-21T06:04:00+10:00",
            "sofZmanShma": "2025-06-21T09:28:00+10:00",
            "sofZmanShmaMGA": "2025-06-21T08:52:00+10:00",
            "sofZmanShmaMGA16Point1": "2025-06-21T08:49:00+10:00",
            "sofZmanTfilla": "2025-06-21T10:18:00+10:00",
            "sofZmanTfillaMGA": "2025-06-21T09:54:00+10:00",
            "chatzot": "2025-06-21T11:57:00+10:00",
            "minchaGedola": "2025-06-21T12:22:00+10:00",
            "minchaKetana": "2025-06-21T14:50:00+10:00",
            "plagHaMincha": "2025-06-21T15:52:00+10:00",
            "tzeit85deg": "2025-06-21T17:35:00+10:00",
            "tzeit7083deg": "2025-06-21T17:27:00+10:00",
            "tzeit72min": "2025-06-21T18:06:00+10:00",
            "tzeit42min": "2025-06-21T17:36:00+10:00",
        },
    ),
    (
        "SYD",
        "2025-12-21",
        {
            "sunrise": "2025-12-21T05:41:00+11:00",
            "sunset": "2025-12-21T20:06:00+11:00",
            "alotHaShachar": "2025-12-21T04:09:00+11:00",
            "misheyakir": "2025-12-21T04:39:00+11:00",
            "sofZmanShma": "2025-12-21T09:17:00+11:00",
            "sofZmanShmaMGA": "2025-12-21T08:41:00+11:00",
            "sofZmanShmaMGA16Point1": "2025-12-21T08:31:00+11:00",
            "sofZmanTfilla": "2025-12-21T10:29:00+11:00",
            "sofZmanTfillaMGA": "2025-12-21T10:05:00+11:00",
            "chatzot": "2025-12-21T12:53:00+11:00",
            "minchaGedola": "2025-12-21T13:29:00+11:00",
            "minchaKetana": "2025-12-21T17:05:00+11:00",
            "plagHaMincha": "2025-12-21T18:35:00+11:00",
            "tzeit85deg": "2025-12-21T20:49:00+11:00",
            "tzeit7083deg": "2025-12-21T20:41:00+11:00",
            "tzeit72min": "2025-12-21T21:18:00+11:00",
            "tzeit42min": "2025-12-21T20:48:00+11:00",
        },
    ),
    (
        "LAX",
        "2025-12-21",
        {
            "sunrise": "2025-12-21T06:55:00-08:00",
            "sunset": "2025-12-21T16:48:00-08:00",
            "alotHaShachar": "2025-12-21T05:35:00-08:00",
            "misheyakir": "2025-12-21T05:58:00-08:00",
            "sofZmanShma": "2025-12-21T09:23:00-08:00",
            "sofZmanShmaMGA": "2025-12-21T08:47:00-08:00",
            "sofZmanShmaMGA16Point1": "2025-12-21T08:43:00-08:00",
            "sofZmanTfilla": "2025-12-21T10:12:00-08:00",
            "sofZmanTfillaMGA": "2025-12-21T09:48:00-08:00",
            "chatzot": "2025-12-21T11:51:00-08:00",
            "minchaGedola": "2025-12-21T12:16:00-08:00",
            "minchaKetana": "2025-12-21T14:44:00-08:00",
            "plagHaMincha": "2025-12-21T15:46:00-08:00",
            "tzeit85deg": "2025-12-21T17:29:00-08:00",
            "tzeit7083deg": "2025-12-21T17:21:00-08:00",
            "tzeit72min": "2025-12-21T18:00:00-08:00",
            "tzeit42min": "2025-12-21T17:30:00-08:00",
        },
    ),
    (
        "SIN",
        "2026-01-15",
        {
            "sunrise": "2026-01-15T07:12:00+08:00",
            "sunset": "2026-01-15T19:16:00+08:00",
            "alotHaShachar": "2026-01-15T06:07:00+08:00",
            "misheyakir": "2026-01-15T06:27:00+08:00",
            "sofZmanShma": "2026-01-15T10:13:00+08:00",
            "sofZmanShmaMGA": "2026-01-15T09:37:00+08:00",
            "sofZmanShmaMGA16Point1": "2026-01-15T09:40:00+08:00",
            "sofZmanTfilla": "2026-01-15T11:13:00+08:00",
            "sofZmanTfillaMGA": "2026-01-15T10:49:00+08:00",
            "chatzot": "2026-01-15T13:14:00+08:00",
            "minchaGedola": "2026-01-15T13:44:00+08:00",
            "minchaKetana": "2026-01-15T16:45:00+08:00",
            "plagHaMincha": "2026-01-15T18:00:00+08:00",
            "tzeit85deg": "2026-01-15T19:48:00+08:00",
            "tzeit7083deg": "2026-01-15T19:42:00+08:00",
            "tzeit72min": "2026-01-15T20:28:00+08:00",
            "tzeit42min": "2026-01-15T19:58:00+08:00",
        },
    ),
    (
        "LON",
        "2025-06-21",
        {
            "sunrise": "2025-06-21T04:43:00+01:00",
            "sunset": "2025-06-21T21:22:00+01:00",
            "alotHaShachar": None,
            "misheyakir": "2025-06-21T02:49:00+01:00",
            "sofZmanShma": "2025-06-21T08:53:00+01:00",
            "sofZmanShmaMGA": "2025-06-21T08:17:00+01:00",
            "sofZmanShmaMGA16Point1": None,
            "sofZmanTfilla": "2025-06-21T10:16:00+01:00",
            "sofZmanTfillaMGA": "2025-06-21T09:52:00+01:00",
            "chatzot": "2025-06-21T13:02:00+01:00",
            "minchaGedola": "2025-06-21T13:44:00+01:00",
            "minchaKetana": "2025-06-21T17:54:00+01:00",
            "plagHaMincha": "2025-06-21T19:38:00+01:00",
            "tzeit85deg": "2025-06-21T22:37:00+01:00",
            "tzeit7083deg": "2025-06-21T22:21:00+01:00",
            "tzeit72min": "2025-06-21T22:34:00+01:00",
            "tzeit42min": "2025-06-21T22:04:00+01:00",
        },
    ),
    (
        "MOW",
        "2025-06-21",
        {
            "sunrise": "2025-06-21T03:45:00+03:00",
            "sunset": "2025-06-21T21:18:00+03:00",
            "alotHaShachar": None,
            "misheyakir": None,
            "sofZmanShma": "2025-06-21T08:08:00+03:00",
            "sofZmanShmaMGA": "2025-06-21T07:32:00+03:00",
            "sofZmanShmaMGA16Point1": None,
            "sofZmanTfilla": "2025-06-21T09:36:00+03:00",
            "sofZmanTfillaMGA": "2025-06-21T09:12:00+03:00",
            "chatzot": "2025-06-21T12:31:00+03:00",
            "minchaGedola": "2025-06-21T13:15:00+03:00",
            "minchaKetana": "2025-06-21T17:39:00+03:00",
            "plagHaMincha": "2025-06-21T19:28:00+03:00",
            "tzeit85deg": "2025-06-21T23:01:00+03:00",
            "tzeit7083deg": "2025-06-21T22:36:00+03:00",
            "tzeit72min": "2025-06-21T22:30:00+03:00",
            "tzeit42min": "2025-06-21T22:00:00+03:00",
        },
    ),
    (
        "ANC",
        "2025-06-21",
        {
            "sunrise": "2025-06-21T04:20:00-08:00",
            "sunset": "2025-06-21T23:43:00-08:00",
            "alotHaShachar": None,
            "misheyakir": None,
            "sofZmanShma": "2025-06-21T09:11:00-08:00",
            "sofZmanShmaMGA": "2025-06-21T08:35:00-08:00",
            "sofZmanShmaMGA16Point1": None,
            "sofZmanTfilla": "2025-06-21T10:48:00-08:00",
            "sofZmanTfillaMGA": "2025-06-21T10:24:00-08:00",
            "chatzot": "2025-06-21T14:02:00-08:00",
            "minchaGedola": "2025-06-21T14:50:00-08:00",
            "minchaKetana": "2025-06-21T19:41:00-08:00",
            "plagHaMincha": "2025-06-21T21:42:00-08:00",
            "tzeit85deg": None,
            "tzeit7083deg": None,
            "tzeit72min": "2025-06-22T00:55:00-08:00",
            "tzeit42min": "2025-06-22T00:25:00-08:00",
        },
    ),
    (
        "BUE",
        "2025-03-28",
        {
            "sunrise": "2025-03-28T07:03:00-03:00",
            "sunset": "2025-03-28T18:53:00-03:00",
            "alotHaShachar": "2025-03-28T05:49:00-03:00",
            "misheyakir": "2025-03-28T06:11:00-03:00",
            "sofZmanShma": "2025-03-28T10:01:00-03:00",
            "sofZmanShmaMGA": "2025-03-28T09:25:00-03:00",
            "sofZmanShmaMGA16Point1": "2025-03-28T09:23:00-03:00",
            "sofZmanTfilla": "2025-03-28T11:00:00-03:00",
            "sofZmanTfillaMGA": "2025-03-28T10:36:00-03:00",
            "chatzot": "2025-03-28T12:58:00-03:00",
            "minchaGedola": "2025-03-28T13:28:00-03:00",
            "minchaKetana": "2025-03-28T16:25:00-03:00",
            "plagHaMincha": "2025-03-28T17:39:00-03:00",
            "tzeit85deg": "2025-03-28T19:30:00-03:00",
            "tzeit7083deg": "2025-03-28T19:23:00-03:00",
            "tzeit72min": "2025-03-28T20:05:00-03:00",
            "tzeit42min": "2025-03-28T19:35:00-03:00",
        },
    ),
    (
        "JNB",
        "2025-08-03",
        {
            "sunrise": "2025-08-03T06:46:00+02:00",
            "sunset": "2025-08-03T17:43:00+02:00",
            "alotHaShachar": "2025-08-03T05:35:00+02:00",
            "misheyakir": "2025-08-03T05:56:00+02:00",
            "sofZmanShma": "2025-08-03T09:30:00+02:00",
            "sofZmanShmaMGA": "2025-08-03T08:54:00+02:00",
            "sofZmanShmaMGA16Point1": "2025-08-03T08:55:00+02:00",
            "sofZmanTfilla": "2025-08-03T10:25:00+02:00",
            "sofZmanTfillaMGA": "2025-08-03T10:01:00+02:00",
            "chatzot": "2025-08-03T12:14:00+02:00",
            "minchaGedola": "2025-08-03T12:41:00+02:00",
            "minchaKetana": "2025-08-03T15:26:00+02:00",
            "plagHaMincha": "2025-08-03T16:34:00+02:00",
            "tzeit85deg": "2025-08-03T18:18:00+02:00",
            "tzeit7083deg": "2025-08-03T18:12:00+02:00",
            "tzeit72min": "2025-08-03T18:55:00+02:00",
            "tzeit42min": "2025-08-03T18:25:00+02:00",
        },
    ),
)


@pytest.mark.parametrize(
    ("city", "day", "expected"), HEBCAL_CASES, ids=lambda x: x if isinstance(x, str) else ""
)
def test_against_hebcal_fixture(city: str, day: str, expected: dict[str, str | None]) -> None:
    L = loc(city)
    d = date.fromisoformat(day)
    for key, iso in expected.items():
        mine = HEBCAL_KEYS[key](L, d)
        if iso is None:
            assert isinstance(mine, Z.Unavailable), (
                city,
                day,
                key,
            )  # polar/high latitude: no guess
            continue
        got = t(mine)
        want = datetime.fromisoformat(iso)
        assert got.local.utcoffset() == want.utcoffset(), (city, day, key)  # DST offset agrees
        assert abs((got.local - want).total_seconds()) <= 75, (city, day, key)


# -- C: independent second implementation (USNO low-precision sun + GMST + bisection) ------------


def _usno_sun(jd: float) -> tuple[float, float, float]:
    """(right ascension rad, declination rad, GMST deg) -- USNO Astronomical Almanac approx."""
    n = jd - 2451545.0
    mean_long = (280.460 + 0.9856474 * n) % 360.0
    g = math.radians((357.528 + 0.9856003 * n) % 360.0)
    lam = math.radians(mean_long + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 0.0000004 * n)
    ra = math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))
    dec = math.asin(math.sin(eps) * math.sin(lam))
    gmst = (18.697374558 + 24.06570982441908 * n) % 24.0 * 15.0
    return ra, dec, gmst


def _usno_altitude(jd: float, lat: float, lon: float) -> float:
    ra, dec, gmst = _usno_sun(jd)
    hour_angle = math.radians(gmst + lon) - ra
    phi = math.radians(lat)
    return math.degrees(
        math.asin(
            math.sin(phi) * math.sin(dec) + math.cos(phi) * math.cos(dec) * math.cos(hour_angle)
        )
    )


def _usno_transit(jd_guess: float, lat: float, lon: float) -> float:
    jd = jd_guess
    for _ in range(20):
        ra, _, gmst = _usno_sun(jd)
        ha = (gmst + lon - math.degrees(ra) + 180.0) % 360.0 - 180.0
        jd -= ha / 360.98564736629
    return jd


def _usno_crossing(lat: float, lon: float, jd_lo: float, jd_hi: float, altitude: float) -> float:
    lo, hi = jd_lo, jd_hi
    f_lo = _usno_altitude(lo, lat, lon) - altitude
    for _ in range(60):
        mid = (lo + hi) / 2
        f_mid = _usno_altitude(mid, lat, lon) - altitude
        if (f_mid > 0) == (f_lo > 0):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    return (lo + hi) / 2


def _jd_to_utc(jd: float) -> datetime:
    return datetime(2000, 1, 1, 12, tzinfo=UTC) + timedelta(days=jd - 2451545.0)


def _usno_events(
    d: date, lat: float, lon: float, altitude: float
) -> tuple[datetime, datetime, datetime]:
    base = d.toordinal() + 1721424.5  # JD of 00:00 UTC on d
    transit = _usno_transit(base + 0.5 - lon / 360.0, lat, lon)
    rise = _usno_crossing(lat, lon, transit - 0.5, transit, altitude)
    sset = _usno_crossing(lat, lon, transit, transit + 0.5, altitude)
    return _jd_to_utc(rise), _jd_to_utc(transit), _jd_to_utc(sset)


GRID_LATS = (-55.0, -34.0, -1.0, 0.5, 20.0, 32.0, 40.7, 51.5, 59.0)
GRID_LONS = (-120.0, -74.0, 0.0, 35.0, 140.0, 175.0)
GRID_DATES = (
    date(2025, 1, 10), date(2025, 3, 20), date(2025, 4, 28), date(2025, 6, 21),
    date(2025, 8, 15), date(2025, 9, 22), date(2025, 11, 2), date(2025, 12, 21),
)  # fmt: skip


def test_sunrise_noon_sunset_agree_with_independent_implementation_on_a_grid() -> None:
    worst = 0.0
    n = 0
    for lat in GRID_LATS:
        for lon in GRID_LONS:
            place = Z.Location(lat, lon, "UTC")
            for d in GRID_DATES:
                r, noon, s = _usno_events(d, lat, lon, -50.0 / 60.0)
                rise = t(Z.sunrise(place, d, SEA))
                sset = t(Z.sunset(place, d, SEA))
                transit = Z.solar_noon(place, d)
                for mine, ref in ((rise.utc, r), (transit.utc, noon), (sset.utc, s)):
                    worst = max(worst, abs((mine - ref).total_seconds()))
                n += 1
    assert n == len(GRID_LATS) * len(GRID_LONS) * len(GRID_DATES)
    assert worst <= 120.0, worst  # the task's +/-2 minute bound (observed far below)


def test_depression_angle_events_agree_with_independent_implementation() -> None:
    worst = 0.0
    for lat in (-34.0, 20.0, 32.0, 40.7):  # latitudes where every angle is reached all year
        for lon in (-74.0, 35.0, 140.0):
            place = Z.Location(lat, lon, "UTC")
            for d in GRID_DATES:
                for degrees, fn, rising in (
                    (16.1, Z.alot_hashachar_16_1_degrees, True),
                    (11.5, Z.misheyakir_11_5_degrees, True),
                    (8.5, Z.tzeit_8_5_degrees, False),
                    (7.0 + 5.0 / 60.0, Z.tzeit_7_083_degrees, False),
                ):
                    r, _, s = _usno_events(d, lat, lon, -degrees)
                    mine = t(fn(place, d)).utc
                    worst = max(worst, abs((mine - (r if rising else s)).total_seconds()))
    assert worst <= 120.0, worst


# -- D: physical invariants ----------------------------------------------------------------------


def test_equator_equinox_day_length_is_about_12h07m() -> None:
    place = Z.Location(0.0, 103.82, "Asia/Singapore")
    d = date(2025, 3, 20)
    length = t(Z.sunset(place, d, SEA)).utc - t(Z.sunrise(place, d, SEA)).utc
    assert timedelta(hours=12, minutes=5) <= length <= timedelta(hours=12, minutes=9)


def test_daily_sequence_is_ordered() -> None:
    place = loc("NYC")
    d = date(2025, 4, 10)
    seq = [
        t(Z.alot_hashachar_16_1_degrees(place, d)),
        t(Z.misheyakir_11_5_degrees(place, d)),
        t(Z.sunrise(place, d, SEA)),
        t(Z.sof_zman_shma_gra(place, d, SEA)),
        t(Z.sof_zman_tefilla_gra(place, d, SEA)),
        Z.solar_noon(place, d),
        t(Z.mincha_gedola(place, d, GRA, SEA)),
        t(Z.mincha_ketana(place, d, GRA, SEA)),
        t(Z.plag_hamincha(place, d, GRA, SEA)),
        t(Z.candle_lighting(place, d, 18, SEA)),
        t(Z.sunset(place, d, SEA)),
        t(Z.tzeit_7_083_degrees(place, d)),
        t(Z.tzeit_8_5_degrees(place, d)),
    ]
    utcs = [x.utc for x in seq]
    assert utcs == sorted(utcs)
    assert len(set(utcs)) == len(utcs)


def test_sunrise_before_noon_before_sunset_everywhere_on_the_grid() -> None:
    for lat in GRID_LATS:
        for lon in GRID_LONS:
            place = Z.Location(lat, lon, "UTC")
            for d in GRID_DATES:
                a, b, c = (
                    t(Z.sunrise(place, d, SEA)),
                    Z.solar_noon(place, d),
                    t(Z.sunset(place, d, SEA)),
                )
                assert a.utc < b.utc < c.utc
                assert c.utc - a.utc < timedelta(hours=24)


def test_day_length_increases_with_latitude_at_northern_summer_solstice() -> None:
    d = date(2025, 6, 21)
    lengths = []
    for lat in (0.0, 15.0, 30.0, 45.0, 55.0):
        place = Z.Location(lat, 10.0, "UTC")
        lengths.append(t(Z.sunset(place, d, SEA)).utc - t(Z.sunrise(place, d, SEA)).utc)
    assert lengths == sorted(lengths)
    assert lengths[-1] - lengths[0] > timedelta(hours=5)


def test_day_length_decreases_with_latitude_at_northern_winter_solstice() -> None:
    d = date(2025, 12, 21)
    lengths = []
    for lat in (0.0, 15.0, 30.0, 45.0, 55.0):
        place = Z.Location(lat, 10.0, "UTC")
        lengths.append(t(Z.sunset(place, d, SEA)).utc - t(Z.sunrise(place, d, SEA)).utc)
    assert lengths == sorted(lengths, reverse=True)


def test_hemispheric_symmetry_of_day_length() -> None:
    for lat in (20.0, 35.0, 50.0):
        north = Z.Location(lat, 10.0, "UTC")
        south = Z.Location(-lat, 10.0, "UTC")
        a, b = date(2025, 6, 21), date(2025, 12, 21)
        n_len = t(Z.sunset(north, a, SEA)).utc - t(Z.sunrise(north, a, SEA)).utc
        s_len = t(Z.sunset(south, b, SEA)).utc - t(Z.sunrise(south, b, SEA)).utc
        assert abs((n_len - s_len).total_seconds()) < 120


def test_day_length_symmetry_about_solar_noon_at_equinox() -> None:
    place = Z.Location(35.0, 20.0, "UTC")
    d = date(2025, 3, 20)
    rise, sset, noon = (
        t(Z.sunrise(place, d, SEA)),
        t(Z.sunset(place, d, SEA)),
        Z.solar_noon(place, d),
    )
    assert abs(((noon.utc - rise.utc) - (sset.utc - noon.utc)).total_seconds()) < 90


def test_chatzot_definitions_are_distinct_but_within_a_minute_or_two() -> None:
    place = loc("NYC")
    d = date(2025, 3, 9)
    a = Z.chatzot_solar_noon(place, d)
    b = t(Z.chatzot_midpoint_sunrise_sunset(place, d, SEA))
    assert a.name != b.name
    assert a.utc != b.utc
    assert abs((a.utc - b.utc).total_seconds()) < 120
    rise, sset = t(Z.sunrise(place, d, SEA)), t(Z.sunset(place, d, SEA))
    assert b.utc == rise.utc + (sset.utc - rise.utc) / 2


# -- proportional hours: definitions are exact ---------------------------------------------------


def test_gra_proportional_hours_are_exact_fractions_of_the_day() -> None:
    place = loc("JLM")
    d = date(2025, 5, 5)
    rise, sset = t(Z.sunrise(place, d, SEA)), t(Z.sunset(place, d, SEA))
    hour = (sset.utc - rise.utc) / 12
    assert t(Z.sof_zman_shma_gra(place, d, SEA)).utc == rise.utc + 3 * hour
    assert t(Z.sof_zman_tefilla_gra(place, d, SEA)).utc == rise.utc + 4 * hour
    assert t(Z.mincha_gedola(place, d, GRA, SEA)).utc == rise.utc + 6.5 * hour
    assert t(Z.mincha_ketana(place, d, GRA, SEA)).utc == rise.utc + 9.5 * hour
    assert t(Z.plag_hamincha(place, d, GRA, SEA)).utc == rise.utc + 10.75 * hour


def test_mga_72_day_is_144_minutes_longer_so_shma_is_36_minutes_earlier_than_gra() -> None:
    place = loc("NYC")
    d = date(2025, 10, 1)
    gra = t(Z.sof_zman_shma_gra(place, d, SEA))
    mga = t(Z.sof_zman_shma_mga_72(place, d, SEA))
    assert (gra.utc - mga.utc).total_seconds() == pytest.approx(36 * 60, abs=1e-3)
    gra_hour = Z.sha_zmanit_minutes(place, d, GRA, SEA)
    mga_hour = Z.sha_zmanit_minutes(place, d, Z.DayModel.MGA_72_FIXED_MINUTES, SEA)
    assert isinstance(gra_hour, float) and isinstance(mga_hour, float)
    assert mga_hour - gra_hour == pytest.approx(12.0, abs=1e-6)


def test_each_day_model_gives_a_distinct_sof_zman_shma() -> None:
    place = loc("NYC")
    d = date(2025, 3, 9)
    times = {m: t(Z.sof_zman_shma(place, d, m, SEA)).utc for m in Z.DayModel}
    assert len(set(times.values())) == len(Z.DayModel)
    assert times[Z.DayModel.GRA_SUNRISE_SUNSET] > times[Z.DayModel.MGA_72_FIXED_MINUTES]
    assert times[Z.DayModel.MGA_72_FIXED_MINUTES] > times[Z.DayModel.MGA_90_FIXED_MINUTES]


def test_alot_and_tzeit_definitions_are_distinct_functions() -> None:
    place = loc("NYC")
    d = date(2025, 3, 9)
    alots = {t(Z.alot_hashachar(place, d, a, SEA)).utc for a in Z.AlotDefinition}
    assert len(alots) == 3
    tz = {t(Z.tzeit_hakochavim(place, d, x, SEA, 6.5)).utc for x in Z.TzeitDefinition}
    assert len(tz) == len(Z.TzeitDefinition)
    assert t(Z.alot_hashachar_72_minutes(place, d, SEA)).utc == t(
        Z.sunrise(place, d, SEA)
    ).utc - timedelta(minutes=72)
    assert t(Z.alot_hashachar_90_minutes(place, d, SEA)).utc == t(
        Z.sunrise(place, d, SEA)
    ).utc - timedelta(minutes=90)
    assert t(Z.tzeit_72_minutes(place, d, SEA)).utc == t(Z.sunset(place, d, SEA)).utc + timedelta(
        minutes=72
    )
    assert t(Z.tzeit_42_minutes(place, d, SEA)).utc == t(Z.sunset(place, d, SEA)).utc + timedelta(
        minutes=42
    )
    assert t(Z.tzeit_7_083_degrees(place, d)).utc < t(Z.tzeit_8_5_degrees(place, d)).utc
    assert (
        t(Z.alot_hashachar_16_1_degrees(place, d)).utc < t(Z.misheyakir_11_5_degrees(place, d)).utc
    )


def test_three_stars_has_no_builtin_number_and_uses_the_callers_depression() -> None:
    place = loc("NYC")
    d = date(2025, 3, 9)
    with pytest.raises(ConventionRequired):
        Z.tzeit_hakochavim(place, d, Z.TzeitDefinition.THREE_STARS_AT_CALLER_DEGREES, SEA)
    with pytest.raises(ConventionRequired):
        Z.tzeit_three_stars_at_depression(place, d, 0.0)
    custom = t(Z.tzeit_three_stars_at_depression(place, d, 8.5))
    assert custom.utc == t(Z.tzeit_8_5_degrees(place, d)).utc  # same geometry, caller-chosen number


def test_mincha_gedola_variants_are_separate_definitions() -> None:
    place = loc("NYC")
    d = date(2025, 3, 9)
    a = t(Z.mincha_gedola(place, d, GRA, SEA))
    b = t(Z.mincha_gedola_30_minutes_after_solar_noon(place, d))
    assert a.name != b.name
    assert b.utc == Z.solar_noon(place, d).utc + timedelta(minutes=30)


# -- candle lighting: offset is mandatory ---------------------------------------------------------


def test_candle_lighting_offset_is_exact_and_required() -> None:
    place = loc("NYC")
    d = date(2025, 3, 7)
    sunset = t(Z.sunset(place, d, SEA))
    for minutes in (18, 20, 40):
        assert t(Z.candle_lighting(place, d, minutes, SEA)).utc == sunset.utc - timedelta(
            minutes=minutes
        )
    assert (
        t(Z.candle_lighting(place, d, 18, SEA)).utc != t(Z.candle_lighting(place, d, 40, SEA)).utc
    )
    for bad in (None, True, -5, 500, 18.5):
        with pytest.raises(ConventionRequired):
            Z.candle_lighting(place, d, bad, SEA)  # type: ignore[arg-type]


def test_candle_lighting_via_convention_requires_minutes_and_horizon() -> None:
    place = loc("NYC")
    d = date(2025, 3, 7)
    with pytest.raises(ConventionRequired):
        Z.compute_zman(Z.Zman.CANDLE_LIGHTING, place, d, Z.Convention(horizon=SEA))
    with pytest.raises(ConventionRequired):
        Z.compute_zman(Z.Zman.CANDLE_LIGHTING, place, d, Z.Convention(candle_lighting_minutes=18))
    ok = Z.compute_zman(
        Z.Zman.CANDLE_LIGHTING, place, d, Z.Convention(horizon=SEA, candle_lighting_minutes=40)
    )
    assert t(ok).name.startswith("candle_lighting_40_minutes")


# -- ConventionRequired ---------------------------------------------------------------------------


@pytest.mark.parametrize("zman", list(Z.Zman))
def test_no_convention_object_means_no_zman(zman: Z.Zman) -> None:
    with pytest.raises(ConventionRequired):
        Z.compute_zman(zman, loc("NYC"), date(2025, 3, 9), None)


@pytest.mark.parametrize(
    "zman",
    [
        Z.Zman.SUNRISE, Z.Zman.SUNSET, Z.Zman.CHATZOT_MIDPOINT_SUNRISE_SUNSET, Z.Zman.ALOT_HASHACHAR,
        Z.Zman.SOF_ZMAN_SHMA, Z.Zman.SOF_ZMAN_TEFILLA, Z.Zman.MINCHA_GEDOLA, Z.Zman.MINCHA_KETANA,
        Z.Zman.PLAG_HAMINCHA, Z.Zman.CANDLE_LIGHTING, Z.Zman.TZEIT_HAKOCHAVIM,
    ],
)  # fmt: skip
def test_empty_convention_is_rejected_for_every_disputed_zman(zman: Z.Zman) -> None:
    with pytest.raises(ConventionRequired):
        Z.compute_zman(zman, loc("NYC"), date(2025, 3, 9), Z.Convention())


def test_conventions_that_need_no_choice_are_computable_with_an_empty_convention() -> None:
    for zman in (
        Z.Zman.SOLAR_NOON, Z.Zman.CHATZOT_SOLAR_NOON, Z.Zman.MISHEYAKIR_11_5_DEGREES,
        Z.Zman.MINCHA_GEDOLA_30_MINUTES_AFTER_SOLAR_NOON,
    ):  # fmt: skip
        assert isinstance(
            Z.compute_zman(zman, loc("NYC"), date(2025, 3, 9), Z.Convention()), Z.ZmanTime
        )


def test_each_field_is_checked_independently() -> None:
    place, d = loc("NYC"), date(2025, 3, 9)
    only_horizon = Z.Convention(horizon=SEA)
    with pytest.raises(ConventionRequired):
        Z.compute_zman(Z.Zman.SOF_ZMAN_SHMA, place, d, only_horizon)  # no day model
    only_day = Z.Convention(day_model=GRA)
    with pytest.raises(ConventionRequired):
        Z.compute_zman(Z.Zman.SOF_ZMAN_SHMA, place, d, only_day)  # GRA needs a horizon
    with pytest.raises(ConventionRequired):
        Z.compute_zman(Z.Zman.TZEIT_HAKOCHAVIM, place, d, only_horizon)  # no tzeit definition
    with pytest.raises(ConventionRequired):
        Z.compute_zman(
            Z.Zman.TZEIT_HAKOCHAVIM,
            place,
            d,
            Z.Convention(tzeit=Z.TzeitDefinition.FIXED_72_MINUTES),
        )  # fixed minutes are measured from a sunset that needs a horizon
    # degree-based definitions need no horizon:
    assert isinstance(
        Z.compute_zman(
            Z.Zman.TZEIT_HAKOCHAVIM, place, d, Z.Convention(tzeit=Z.TzeitDefinition.DEGREES_8_5)
        ),
        Z.ZmanTime,
    )
    assert isinstance(
        Z.compute_zman(
            Z.Zman.SOF_ZMAN_SHMA, place, d, Z.Convention(day_model=Z.DayModel.MGA_16_1_DEGREES)
        ),
        Z.ZmanTime,
    )


def test_direct_functions_reject_a_missing_horizon_or_definition() -> None:
    place, d = loc("NYC"), date(2025, 3, 9)
    with pytest.raises(ConventionRequired):
        Z.sunrise(place, d, None)  # type: ignore[arg-type]
    with pytest.raises(ConventionRequired):
        Z.sof_zman_shma(place, d, None, SEA)  # type: ignore[arg-type]
    with pytest.raises(ConventionRequired):
        Z.alot_hashachar(place, d, None, SEA)  # type: ignore[arg-type]
    with pytest.raises(ConventionRequired):
        Z.tzeit_hakochavim(place, d, None, SEA)  # type: ignore[arg-type]


def test_convention_validation_and_no_defaults() -> None:
    c = Z.Convention()
    assert (c.horizon, c.day_model, c.alot, c.tzeit, c.candle_lighting_minutes) == (None,) * 5
    with pytest.raises(HebCalError):
        Z.Convention(candle_lighting_minutes=-1)
    with pytest.raises(HebCalError):
        Z.Convention(candle_lighting_minutes=True)
    with pytest.raises(HebCalError):
        Z.Convention(horizon="sea_level")  # type: ignore[arg-type]
    with pytest.raises(HebCalError):
        Z.Convention(three_stars_depression_degrees=45.0)


def test_compute_zmanim_returns_a_result_per_requested_zman() -> None:
    conv = Z.Convention(horizon=SEA, day_model=GRA)
    out = Z.compute_zmanim(
        loc("NYC"), date(2025, 3, 9), conv, [Z.Zman.SUNRISE, Z.Zman.SOF_ZMAN_SHMA]
    )
    assert set(out) == {Z.Zman.SUNRISE, Z.Zman.SOF_ZMAN_SHMA}
    with pytest.raises(ConventionRequired):
        Z.compute_zmanim(
            loc("NYC"), date(2025, 3, 9), conv, [Z.Zman.SUNRISE, Z.Zman.ALOT_HASHACHAR]
        )


# -- elevation -----------------------------------------------------------------------------------


def test_elevation_dip_formula() -> None:
    assert elevation_dip_degrees(0.0) == 0.0
    assert elevation_dip_degrees(-400.0) == 0.0  # below sea level: no negative dip is applied
    r = 6371008.8
    for h in (100.0, 500.0, 1000.0, 2500.0):
        assert elevation_dip_degrees(h) == pytest.approx(
            math.degrees(math.acos(r / (r + h))), rel=1e-12
        )
        assert elevation_dip_degrees(h) == pytest.approx(
            math.degrees(math.sqrt(2 * h / r)), rel=0.01
        )


def test_elevation_adjusted_sunrise_is_earlier_and_sunset_later_than_sea_level() -> None:
    place = loc("NYC", elevation=500.0)
    d = date(2025, 3, 20)
    sea_rise, el_rise = t(Z.sunrise_sea_level(place, d)), t(Z.sunrise_elevation_adjusted(place, d))
    sea_set, el_set = t(Z.sunset_sea_level(place, d)), t(Z.sunset_elevation_adjusted(place, d))
    gain_rise = (sea_rise.utc - el_rise.utc).total_seconds() / 60
    gain_set = (el_set.utc - sea_set.utc).total_seconds() / 60
    assert 2.0 < gain_rise < 6.0  # ~0.7 deg of dip at ~11 deg/hour of altitude change
    assert 2.0 < gain_set < 6.0


def test_elevation_zero_equals_sea_level_and_missing_elevation_is_refused() -> None:
    d = date(2025, 3, 20)
    flat = loc("NYC", elevation=0.0)
    assert t(Z.sunrise_elevation_adjusted(flat, d)).utc == t(Z.sunrise_sea_level(flat, d)).utc
    with pytest.raises(ConventionRequired):
        Z.sunrise_elevation_adjusted(loc("NYC"), d)  # no elevation supplied: never assumed


def test_sea_level_ignores_elevation() -> None:
    d = date(2025, 3, 20)
    assert (
        t(Z.sunrise_sea_level(loc("NYC", 3000.0), d)).utc
        == t(Z.sunrise_sea_level(loc("NYC"), d)).utc
    )


def test_degree_based_zmanim_ignore_elevation() -> None:
    d = date(2025, 3, 20)
    assert (
        t(Z.tzeit_8_5_degrees(loc("NYC", 3000.0), d)).utc
        == t(Z.tzeit_8_5_degrees(loc("NYC"), d)).utc
    )


# -- time zones and DST ---------------------------------------------------------------------------


def _hours(td: timedelta | None) -> float:
    assert td is not None
    return td.total_seconds() / 3600


def test_new_york_spring_forward_2025_03_09() -> None:
    place = loc("NYC")
    before = t(Z.sunrise(place, date(2025, 3, 8), SEA))
    after = t(Z.sunrise(place, date(2025, 3, 9), SEA))
    assert _hours(before.local.utcoffset()) == -5 and _hours(after.local.utcoffset()) == -4
    # wall clock jumps by ~1 hour, but the *instants* are ~24 h apart (sunrise gets ~1.5 min earlier)
    assert timedelta(hours=23, minutes=55) < after.utc - before.utc < timedelta(hours=24)
    assert (
        timedelta(minutes=55)
        < (
            datetime.combine(date.min, after.local.time())
            - datetime.combine(date.min, before.local.time())
        )
        < timedelta(minutes=62)
    )
    # the whole day is in EDT, including the evening events
    for fn in (Z.sunset_sea_level, Z.tzeit_8_5_degrees, Z.solar_noon):
        res = fn(place, date(2025, 3, 9))
        assert _hours(t(res).local.utcoffset()) == -4


def test_new_york_fall_back_2025_11_02() -> None:
    place = loc("NYC")
    before = t(Z.sunrise(place, date(2025, 11, 1), SEA))
    after = t(Z.sunrise(place, date(2025, 11, 2), SEA))
    assert _hours(before.local.utcoffset()) == -4 and _hours(after.local.utcoffset()) == -5
    assert timedelta(hours=23, minutes=55) < after.utc - before.utc < timedelta(hours=24, minutes=5)
    sunset = t(Z.sunset(place, date(2025, 11, 2), SEA))
    assert _hours(sunset.local.utcoffset()) == -5
    assert sunset.local.hour == 16 and 40 <= sunset.local.minute <= 59  # ~16:48 EST


def test_jerusalem_dst_transitions_2025() -> None:
    place = loc("JLM")
    # Israel springs forward on Friday 2025-03-28 (02:00) and falls back on Sunday 2025-10-26.
    assert _hours(t(Z.sunrise(place, date(2025, 3, 27), SEA)).local.utcoffset()) == 2
    assert _hours(t(Z.sunrise(place, date(2025, 3, 28), SEA)).local.utcoffset()) == 3
    assert _hours(t(Z.sunset(place, date(2025, 3, 28), SEA)).local.utcoffset()) == 3
    assert _hours(t(Z.sunrise(place, date(2025, 10, 25), SEA)).local.utcoffset()) == 3
    assert _hours(t(Z.sunrise(place, date(2025, 10, 26), SEA)).local.utcoffset()) == 2
    # candle lighting in Jerusalem on the spring-forward Friday is in IDT
    cl = t(Z.candle_lighting(place, date(2025, 3, 28), 40, SEA))
    assert _hours(cl.local.utcoffset()) == 3 and cl.local.hour in (17, 18)


def test_utc_instants_are_independent_of_dst_labelling() -> None:
    place = loc("NYC")
    a = t(Z.sunset(place, date(2025, 3, 8), SEA))
    b = t(Z.sunset(place, date(2025, 3, 9), SEA))
    assert a.utc.tzinfo is UTC or a.utc.utcoffset() == timedelta(0)
    assert timedelta(hours=23, minutes=55) < b.utc - a.utc < timedelta(hours=24, minutes=5)


def test_far_east_and_date_line_zones_place_solar_noon_on_the_requested_civil_date() -> None:
    for tz, lat, lon in (
        ("Pacific/Apia", -13.83, -171.76),
        ("Pacific/Kiritimati", 1.87, -157.4),
        ("Pacific/Auckland", -36.85, 174.76),
    ):
        place = Z.Location(lat, lon, tz)
        d = date(2025, 6, 21)
        noon, rise, sset = (
            Z.solar_noon(place, d),
            t(Z.sunrise(place, d, SEA)),
            t(Z.sunset(place, d, SEA)),
        )
        assert noon.local.date() == d
        assert rise.utc < noon.utc < sset.utc
        assert rise.local.date() == d and sset.local.date() == d


def test_results_carry_the_location_time_zone() -> None:
    res = t(Z.sunrise(loc("SYD"), date(2025, 6, 21), SEA))
    assert str(res.local.tzinfo) == "Australia/Sydney"
    assert res.local.utcoffset() == timedelta(hours=10)  # AEST in June
    assert res.utc.utcoffset() == timedelta(0)


# -- polar / high latitude: Unavailable, never a guess ----------------------------------------------


def test_polar_night_and_midnight_sun_are_unavailable_not_guessed() -> None:
    tromso = Z.Location(69.6492, 18.9553, "Europe/Oslo")
    summer = Z.sunrise(tromso, date(2025, 6, 21), SEA)
    winter = Z.sunrise(tromso, date(2025, 12, 21), SEA)
    assert (
        isinstance(summer, Z.Unavailable)
        and summer.reason is Z.UnavailableReason.SUN_ALWAYS_ABOVE_ANGLE
    )
    assert (
        isinstance(winter, Z.Unavailable)
        and winter.reason is Z.UnavailableReason.SUN_ALWAYS_BELOW_ANGLE
    )
    assert isinstance(Z.sunset(tromso, date(2025, 6, 21), SEA), Z.Unavailable)
    # solar noon (the transit) exists regardless
    assert isinstance(Z.solar_noon(tromso, date(2025, 6, 21)), Z.ZmanTime)


def test_everything_derived_from_an_unavailable_sunrise_is_unavailable() -> None:
    tromso = Z.Location(69.6492, 18.9553, "Europe/Oslo")
    d = date(2025, 6, 21)
    for res in (
        Z.sof_zman_shma_gra(tromso, d, SEA),
        Z.sof_zman_tefilla_mga_72(tromso, d, SEA),
        Z.mincha_ketana(tromso, d, GRA, SEA),
        Z.plag_hamincha(tromso, d, GRA, SEA),
        Z.chatzot_midpoint_sunrise_sunset(tromso, d, SEA),
        Z.candle_lighting(tromso, d, 18, SEA),
        Z.tzeit_72_minutes(tromso, d, SEA),
        Z.alot_hashachar_72_minutes(tromso, d, SEA),
    ):
        assert isinstance(res, Z.Unavailable)
        assert res.reason in (
            Z.UnavailableReason.DEPENDS_ON_UNAVAILABLE,
            Z.UnavailableReason.SUN_ALWAYS_ABOVE_ANGLE,
        )
    sha = Z.sha_zmanit_minutes(tromso, d, GRA, SEA)
    assert isinstance(sha, Z.Unavailable)


def test_depression_angles_not_reached_at_mid_high_latitude_in_summer() -> None:
    # London at the June solstice: sunrise exists, 16.1 / 11.5-degree dawn does not (hebcal: null too).
    london = loc("LON")
    d = date(2025, 6, 21)
    assert isinstance(Z.sunrise(london, d, SEA), Z.ZmanTime)
    a = Z.alot_hashachar_16_1_degrees(london, d)
    assert isinstance(a, Z.Unavailable) and a.reason is Z.UnavailableReason.SUN_ALWAYS_ABOVE_ANGLE
    assert isinstance(Z.sof_zman_shma(london, d, Z.DayModel.MGA_16_1_DEGREES, SEA), Z.Unavailable)
    assert isinstance(
        Z.sof_zman_shma_mga_72(london, d, SEA), Z.ZmanTime
    )  # fixed minutes still work
    # ... but the same angle exists in winter
    assert isinstance(Z.alot_hashachar_16_1_degrees(london, date(2025, 12, 21)), Z.ZmanTime)


def test_compute_zman_returns_unavailable_for_polar_cases_instead_of_raising() -> None:
    res = Z.compute_zman(
        Z.Zman.SUNRISE,
        Z.Location(78.22, 15.65, "Arctic/Longyearbyen"),
        date(2025, 6, 21),
        Z.Convention(horizon=SEA),
    )
    assert isinstance(res, Z.Unavailable)


def test_exact_poles_do_not_crash_or_guess() -> None:
    pole = Z.Location(90.0, 0.0, "UTC")
    assert isinstance(Z.sunrise(pole, date(2025, 3, 20), SEA), Z.Unavailable)
    assert isinstance(
        Z.sunrise(Z.Location(-90.0, 0.0, "UTC"), date(2025, 6, 21), SEA), Z.Unavailable
    )


def test_sun_that_sets_after_local_midnight_is_still_ordered() -> None:
    reykjavik = Z.Location(64.1466, -21.9426, "Atlantic/Reykjavik")
    d = date(2025, 6, 21)
    rise, noon, sset = (
        t(Z.sunrise(reykjavik, d, SEA)),
        Z.solar_noon(reykjavik, d),
        t(Z.sunset(reykjavik, d, SEA)),
    )
    assert rise.utc < noon.utc < sset.utc
    assert timedelta(hours=20) < sset.utc - rise.utc < timedelta(hours=22)
    assert rise.local.date() == d


# -- locations ------------------------------------------------------------------------------------


def test_location_validation_and_privacy() -> None:
    for kwargs in (
        {"latitude": 91.0, "longitude": 0.0, "tzid": "UTC"},
        {"latitude": 0.0, "longitude": 181.0, "tzid": "UTC"},
        {"latitude": float("nan"), "longitude": 0.0, "tzid": "UTC"},
        {"latitude": 0.0, "longitude": 0.0, "tzid": "Not/AZone"},
    ):
        with pytest.raises(HebCalError):
            Z.Location(**kwargs)  # type: ignore[arg-type]
    place = Z.Location(40.7128, -74.0060, "America/New_York", 12.5)
    text = repr(place)
    assert "40.7128" not in text and "74.006" not in text and "12.5" not in text


def test_plain_date_required() -> None:
    with pytest.raises(HebCalError):
        Z.sunrise(loc("NYC"), datetime(2025, 3, 9, 12, 0), SEA)


# -- fast days: convention-explicit begin/end ---------------------------------------------------------


FULL = Z.Convention(
    horizon=SEA,
    alot=Z.AlotDefinition.DEGREES_16_1,
    tzeit=Z.TzeitDefinition.DEGREES_8_5,
    candle_lighting_minutes=18,
)


def test_yom_kippur_begins_at_the_preceding_sunset_and_ends_at_the_named_tzeit() -> None:
    place = loc("NYC")
    ft = Z.fast_times(FastDay.YOM_KIPPUR, 5785, place, FULL)
    assert ft.observed_on == date(2024, 10, 12)  # A: YK 5785 anchor
    assert t(ft.begins).utc == t(Z.sunset(place, date(2024, 10, 11), SEA)).utc
    assert t(ft.ends).utc == t(Z.tzeit_8_5_degrees(place, date(2024, 10, 12))).utc
    length = t(ft.ends).utc - t(ft.begins).utc
    assert timedelta(hours=24) < length < timedelta(hours=26)
    assert "sunset" in ft.begins_description and "8_5" in ft.ends_description


def test_tisha_bav_postponed_year_begins_at_sunset_of_the_shabbat_before_the_observed_day() -> None:
    place = loc("NYC")
    ft = Z.fast_times(FastDay.TISHA_BAV, 5782, place, FULL)
    assert ft.observed_on == date(2022, 8, 7)  # 9 Av was Shabbat 2022-08-06 (B: hebcal "observed")
    assert t(ft.begins).utc == t(Z.sunset(place, date(2022, 8, 6), SEA)).utc
    assert t(ft.begins).local.date() == date(2022, 8, 6)


def test_major_fasts_do_not_need_an_alot_definition_but_do_need_horizon_and_tzeit() -> None:
    place = loc("NYC")
    no_alot = Z.Convention(horizon=SEA, tzeit=Z.TzeitDefinition.DEGREES_8_5)
    assert isinstance(Z.fast_times(FastDay.TISHA_BAV, 5785, place, no_alot).begins, Z.ZmanTime)
    with pytest.raises(ConventionRequired):
        Z.fast_times(
            FastDay.TISHA_BAV, 5785, place, Z.Convention(tzeit=Z.TzeitDefinition.DEGREES_8_5)
        )
    with pytest.raises(ConventionRequired):
        Z.fast_times(FastDay.YOM_KIPPUR, 5785, place, Z.Convention(horizon=SEA))


def test_minor_fast_begins_at_the_named_alot_and_ends_at_the_named_tzeit() -> None:
    place = loc("NYC")
    ft = Z.fast_times(FastDay.TZOM_GEDALIAH, 5786, place, FULL)
    assert ft.observed_on == date(2025, 9, 25)
    assert t(ft.begins).utc == t(Z.alot_hashachar_16_1_degrees(place, date(2025, 9, 25))).utc
    assert t(ft.begins).utc < t(Z.sunrise(place, date(2025, 9, 25), SEA)).utc
    assert t(ft.ends).utc == t(Z.tzeit_8_5_degrees(place, date(2025, 9, 25))).utc
    seventy_two = Z.Convention(
        horizon=SEA,
        alot=Z.AlotDefinition.FIXED_72_MINUTES,
        tzeit=Z.TzeitDefinition.FIXED_72_MINUTES,
    )
    ft2 = Z.fast_times(FastDay.TZOM_GEDALIAH, 5786, place, seventy_two)
    assert t(ft2.begins).utc != t(ft.begins).utc and t(ft2.ends).utc != t(ft.ends).utc


def test_fast_times_require_explicit_conventions() -> None:
    place = loc("NYC")
    with pytest.raises(ConventionRequired):
        Z.fast_times(FastDay.ASARA_BTEVET, 5785, place, None)
    with pytest.raises(ConventionRequired):
        Z.fast_times(
            FastDay.ASARA_BTEVET, 5785, place, Z.Convention(tzeit=Z.TzeitDefinition.DEGREES_8_5)
        )  # no alot
    with pytest.raises(ConventionRequired):
        Z.fast_times(
            FastDay.ASARA_BTEVET, 5785, place, Z.Convention(alot=Z.AlotDefinition.DEGREES_16_1)
        )  # no tzeit
    with pytest.raises(ConventionRequired):
        Z.fast_times(
            FastDay.ASARA_BTEVET,
            5785,
            place,
            Z.Convention(
                alot=Z.AlotDefinition.FIXED_72_MINUTES, tzeit=Z.TzeitDefinition.DEGREES_8_5
            ),
        )  # fixed-minute alot needs a horizon
    with pytest.raises(HebCalError):
        Z.fast_times("yom_kippur", 5785, place, FULL)  # type: ignore[arg-type]


def test_every_fast_in_a_year_has_begin_before_end() -> None:
    place = loc("JLM")
    for fast in FastDay:
        ft = Z.fast_times(fast, 5786, place, FULL)
        assert t(ft.begins).utc < t(ft.ends).utc
        assert ft.observed_on.weekday() != 5 or fast is FastDay.YOM_KIPPUR


def test_fast_times_polar_is_unavailable_not_guessed() -> None:
    tromso = Z.Location(69.6492, 18.9553, "Europe/Oslo")
    ft = Z.fast_times(FastDay.YOM_KIPPUR, 5785, tromso, FULL)
    assert isinstance(ft.begins, (Z.ZmanTime, Z.Unavailable))
    # 17 Tammuz falls in the midnight-sun period at this latitude: dawn/nightfall angles unreachable
    ft2 = Z.fast_times(FastDay.SEVENTEEN_TAMMUZ, 5785, tromso, FULL)
    assert isinstance(ft2.begins, Z.Unavailable) and isinstance(ft2.ends, Z.Unavailable)
