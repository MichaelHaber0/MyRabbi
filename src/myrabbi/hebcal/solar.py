"""Solar position and rise/transit/set from first principles (NOAA algorithm, pure Python).

This is the algorithm published by NOAA's Global Monitoring Laboratory (the spreadsheet / web
calculator; itself a simplification of Meeus, *Astronomical Algorithms*, ch. 25 "low accuracy" sun,
ch. 28 equation of time).  It is accurate to roughly one minute for latitudes below ~72 degrees.

Nothing here knows about Jewish law or conventions: it answers "when does the centre of the sun
cross zenith distance Z" for a given place and day.  All times are returned as *minutes since
00:00 UTC of a base UTC date*; callers convert to datetimes.

Sign conventions: latitude north positive, longitude **east positive**, angles in degrees at the
public boundary.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum

ZENITH_SUNRISE_SUNSET = 90.0 + 50.0 / 60.0
"""Standard rise/set zenith: 90 deg + 34' atmospheric refraction + 16' solar semi-diameter."""

EARTH_MEAN_RADIUS_KM = 6371.0088
_JD_UNIX_ORDINAL_OFFSET = 1721424.5  # JD of 00:00 UTC on ordinal day n is n + 1721424.5


class Unreachable(StrEnum):
    """Why an event was not produced (never guessed)."""

    SUN_ALWAYS_BELOW_ANGLE = "sun_always_below_angle"
    """The sun never rises to the required altitude on this date (e.g. polar night)."""
    SUN_ALWAYS_ABOVE_ANGLE = "sun_always_above_angle"
    """The sun never descends to the required altitude (e.g. midnight sun)."""
    NOT_CONVERGED = "not_converged"
    """The iteration did not settle (near the polar-day boundary); refused, not guessed."""


@dataclass(frozen=True)
class SunParams:
    declination_deg: float
    equation_of_time_min: float


def julian_day(base: date, minutes_utc: float = 0.0) -> float:
    """Julian Day for ``base`` (a UTC calendar date) plus ``minutes_utc`` minutes."""
    return base.toordinal() + _JD_UNIX_ORDINAL_OFFSET + minutes_utc / 1440.0


def sun_params(jd: float) -> SunParams:
    """Declination and equation of time at Julian Day ``jd`` (NOAA formulas)."""
    t = (jd - 2451545.0) / 36525.0
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360.0
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    mr = math.radians(m)
    c = (
        math.sin(mr) * (1.914602 - t * (0.004817 + 0.000014 * t))
        + math.sin(2 * mr) * (0.019993 - 0.000101 * t)
        + math.sin(3 * mr) * 0.000289
    )
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    apparent_long = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    seconds = 21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))
    mean_obliq = 23.0 + (26.0 + seconds / 60.0) / 60.0
    obliq = mean_obliq + 0.00256 * math.cos(math.radians(omega))
    decl = math.degrees(
        math.asin(math.sin(math.radians(obliq)) * math.sin(math.radians(apparent_long)))
    )
    y = math.tan(math.radians(obliq) / 2.0) ** 2
    l0r = math.radians(l0)
    eqt = 4.0 * math.degrees(
        y * math.sin(2 * l0r)
        - 2.0 * e * math.sin(mr)
        + 4.0 * e * y * math.sin(mr) * math.cos(2 * l0r)
        - 0.5 * y * y * math.sin(4 * l0r)
        - 1.25 * e * e * math.sin(2 * mr)
    )
    return SunParams(decl, eqt)


def transit_minutes(base: date, longitude_deg: float) -> float:
    """Minutes after 00:00 UTC of ``base`` at which the sun transits (solar noon).

    Iterates because the equation of time is evaluated at the transit instant itself.
    """
    t = 720.0 - 4.0 * longitude_deg
    for _ in range(6):
        params = sun_params(julian_day(base, t))
        new_t = 720.0 - 4.0 * longitude_deg - params.equation_of_time_min
        if abs(new_t - t) < 1e-7:
            return new_t
        t = new_t
    return t


def event_minutes(
    base: date,
    latitude_deg: float,
    longitude_deg: float,
    zenith_deg: float,
    *,
    rising: bool,
    noon_minutes: float,
) -> float | Unreachable:
    """Minutes after 00:00 UTC of ``base`` at which the sun's centre is at ``zenith_deg``.

    ``rising`` selects the morning (sun ascending) or evening crossing around the transit
    ``noon_minutes``.  Returns an :class:`Unreachable` value when the sun does not cross that
    zenith distance on this solar day.
    """
    lat = math.radians(latitude_deg)
    cos_z = math.cos(math.radians(zenith_deg))
    guess = noon_minutes - 360.0 if rising else noon_minutes + 360.0
    for _ in range(30):
        params = sun_params(julian_day(base, guess))
        dec = math.radians(params.declination_deg)
        denom = math.cos(lat) * math.cos(dec)
        if denom == 0.0:
            return Unreachable.NOT_CONVERGED
        cos_h = (cos_z - math.sin(lat) * math.sin(dec)) / denom
        if cos_h > 1.0:
            return Unreachable.SUN_ALWAYS_BELOW_ANGLE
        if cos_h < -1.0:
            return Unreachable.SUN_ALWAYS_ABOVE_ANGLE
        hour_angle = math.degrees(math.acos(cos_h))
        t = 720.0 - 4.0 * longitude_deg - params.equation_of_time_min
        t = t - 4.0 * hour_angle if rising else t + 4.0 * hour_angle
        if abs(t - guess) < 1e-6:
            return t
        guess = t
    return Unreachable.NOT_CONVERGED


def minutes_to_utc(base: date, minutes: float) -> datetime:
    """Convert minutes-after-00:00-UTC-of-``base`` to an aware UTC datetime."""
    midnight = datetime(base.year, base.month, base.day, tzinfo=UTC)
    return midnight + timedelta(minutes=minutes)


def elevation_dip_degrees(elevation_m: float) -> float:
    """Geometric dip of the horizon for an observer ``elevation_m`` metres above the surface.

    ``acos(R / (R + h))`` with R = 6371.0088 km.  No terrestrial-refraction correction is applied
    (that is an additional, disputed modelling choice).  Negative elevations give 0.
    """
    if elevation_m <= 0.0:
        return 0.0
    r = EARTH_MEAN_RADIUS_KM * 1000.0
    return math.degrees(math.acos(r / (r + elevation_m)))
