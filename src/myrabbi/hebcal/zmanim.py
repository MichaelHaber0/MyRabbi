"""Zmanim (halachic times of day): computation of *named* conventions only.

Design rules (CLAUDE.md: accuracy over everything, never guess, fail closed)
---------------------------------------------------------------------------
* This module **computes what a named convention defines.**  It makes no claim about which
  convention is halachically correct, and never picks one for the caller.
* Every disputed choice is an explicit argument (``horizon``, ``day_model``, alot / tzeit
  definition, candle-lighting offset).  There are no defaults.  The high-level entry points
  (:func:`compute_zman`, :func:`fast_times`) take a :class:`Convention` and raise
  :class:`~myrabbi.hebcal.errors.ConventionRequired` if it, or a field the requested zman
  depends on, is missing.
* When the geometry does not yield a time (polar day/night, a depression angle the sun never
  reaches at that latitude and date, non-convergence) the result is an :class:`Unavailable` with a
  reason.  A time is never approximated or substituted.
* Times are exact computed instants (no rounding).  Rounding direction (e.g. rounding candle
  lighting down) is itself a convention and is left to the caller.

Definitions (summary; each function's docstring is authoritative)
-----------------------------------------------------------------
* Sunrise / sunset: centre of the sun at zenith distance 90 deg 50' (standard refraction and solar
  semi-diameter).  ``Horizon.SEA_LEVEL`` uses that zenith as-is; ``Horizon.ELEVATION_ADJUSTED``
  lowers the horizon by the geometric dip for ``Location.elevation_m`` (no terrain model).
* Alot hashachar: 16.1 deg below the horizon (zenith 106.1), or a fixed 72 / 90 minutes before
  sunrise.  Misheyakir: 11.5 deg (zenith 101.5).  Tzeit hakochavim: 8.5 deg, 7.083 deg (zenith
  98.5 / 97.083), a caller-supplied depression, or a fixed 72 / 42 minutes after sunset.
* Sha'ah zmanit (proportional hour) = 1/12 of the "day"; the day is defined by :class:`DayModel`:
  GRA = sunrise to sunset; MGA variants = alot to tzeit with 72 / 90 fixed minutes or 16.1 deg.
* Sof zman Shma = 3, Tefilla = 4, mincha gedola = 6.5, mincha ketana = 9.5, plag hamincha =
  10.75 proportional hours after the start of the day.
* Chatzot: two distinct named functions (astronomical solar noon; midpoint of sunrise-sunset).
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum, StrEnum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from myrabbi.hebcal.errors import ConventionRequired, HebCalError
from myrabbi.hebcal.hebdate import HebrewDate
from myrabbi.hebcal.holidays import MAJOR_FASTS, FastDay, fast_date
from myrabbi.hebcal.solar import (
    ZENITH_SUNRISE_SUNSET,
    Unreachable,
    elevation_dip_degrees,
    event_minutes,
    minutes_to_utc,
    transit_minutes,
)

# -- conventions ------------------------------------------------------------------------


class Horizon(Enum):
    """Which horizon sunrise / sunset (and offsets from them) are measured against."""

    SEA_LEVEL = "sea_level"
    """Zenith 90 deg 50' regardless of the observer's elevation."""
    ELEVATION_ADJUSTED = "elevation_adjusted"
    """Zenith 90 deg 50' + geometric dip of the horizon for ``Location.elevation_m``."""


class DayModel(Enum):
    """Definition of the "day" divided into 12 proportional hours (sha'ot zmaniyot)."""

    GRA_SUNRISE_SUNSET = "gra_sunrise_sunset"
    """Sunrise to sunset."""
    MGA_72_FIXED_MINUTES = "mga_72_fixed_minutes"
    """72 fixed minutes before sunrise to 72 fixed minutes after sunset."""
    MGA_90_FIXED_MINUTES = "mga_90_fixed_minutes"
    """90 fixed minutes before sunrise to 90 fixed minutes after sunset."""
    MGA_16_1_DEGREES = "mga_16_1_degrees"
    """Sun 16.1 deg below the horizon at dawn, to 16.1 deg below it at dusk."""


class AlotDefinition(Enum):
    DEGREES_16_1 = "alot_16_1_degrees"
    FIXED_72_MINUTES = "alot_72_fixed_minutes"
    FIXED_90_MINUTES = "alot_90_fixed_minutes"


class TzeitDefinition(Enum):
    DEGREES_8_5 = "tzeit_8_5_degrees"
    DEGREES_7_083 = "tzeit_7_083_degrees"
    FIXED_72_MINUTES = "tzeit_72_fixed_minutes"
    FIXED_42_MINUTES = "tzeit_42_fixed_minutes"
    THREE_STARS_AT_CALLER_DEGREES = "tzeit_three_stars_at_caller_degrees"
    """No number is built in for "three stars": the caller supplies the depression in
    ``Convention.three_stars_depression_degrees`` for the opinion they follow."""


@dataclass(frozen=True)
class Convention:
    """The explicit set of disputed choices.  Every field is optional *at construction* so that
    partial conventions can be expressed, but a zman that depends on a missing field raises
    :class:`ConventionRequired`.  Nothing is defaulted."""

    horizon: Horizon | None = None
    day_model: DayModel | None = None
    alot: AlotDefinition | None = None
    tzeit: TzeitDefinition | None = None
    candle_lighting_minutes: int | None = None
    three_stars_depression_degrees: float | None = None

    def __post_init__(self) -> None:
        if self.horizon is not None and not isinstance(self.horizon, Horizon):
            raise HebCalError("horizon must be a Horizon")
        if self.day_model is not None and not isinstance(self.day_model, DayModel):
            raise HebCalError("day_model must be a DayModel")
        if self.alot is not None and not isinstance(self.alot, AlotDefinition):
            raise HebCalError("alot must be an AlotDefinition")
        if self.tzeit is not None and not isinstance(self.tzeit, TzeitDefinition):
            raise HebCalError("tzeit must be a TzeitDefinition")
        m = self.candle_lighting_minutes
        if m is not None and (isinstance(m, bool) or not isinstance(m, int) or not 0 <= m <= 120):
            raise HebCalError("candle_lighting_minutes must be an int in 0..120")
        g = self.three_stars_depression_degrees
        if g is not None and (not isinstance(g, int | float) or not 0.0 < g < 30.0):
            raise HebCalError("three_stars_depression_degrees must be in (0, 30)")

    def require_horizon(self) -> Horizon:
        if self.horizon is None:
            raise ConventionRequired("Convention.horizon is required for this zman")
        return self.horizon

    def require_day_model(self) -> DayModel:
        if self.day_model is None:
            raise ConventionRequired("Convention.day_model is required for this zman")
        return self.day_model

    def require_alot(self) -> AlotDefinition:
        if self.alot is None:
            raise ConventionRequired("Convention.alot is required for this zman")
        return self.alot

    def require_tzeit(self) -> TzeitDefinition:
        if self.tzeit is None:
            raise ConventionRequired("Convention.tzeit is required for this zman")
        return self.tzeit

    def require_candle_lighting_minutes(self) -> int:
        if self.candle_lighting_minutes is None:
            raise ConventionRequired("Convention.candle_lighting_minutes is required")
        return self.candle_lighting_minutes


# -- location / results -----------------------------------------------------------------


@dataclass(frozen=True)
class Location:
    """A place.  Coordinates are personal data: they are excluded from ``repr`` so they cannot
    leak into logs by accident."""

    latitude: float = field(repr=False)
    longitude: float = field(repr=False)
    tzid: str
    elevation_m: float | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        for v in (self.latitude, self.longitude):
            if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
                raise HebCalError("coordinates must be finite numbers")
        if not -90.0 <= self.latitude <= 90.0:
            raise HebCalError("latitude out of range")
        if not -180.0 <= self.longitude <= 180.0:
            raise HebCalError("longitude out of range")
        if self.elevation_m is not None and not math.isfinite(self.elevation_m):
            raise HebCalError("elevation must be finite")
        try:
            ZoneInfo(self.tzid)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise HebCalError("unknown time zone id") from exc

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.tzid)


class UnavailableReason(StrEnum):
    SUN_ALWAYS_BELOW_ANGLE = "sun_always_below_angle"
    SUN_ALWAYS_ABOVE_ANGLE = "sun_always_above_angle"
    NOT_CONVERGED = "not_converged"
    DEPENDS_ON_UNAVAILABLE = "depends_on_unavailable"


@dataclass(frozen=True)
class ZmanTime:
    name: str
    utc: datetime
    local: datetime  # timezone-aware, in Location.tzid (DST applied by zoneinfo)


@dataclass(frozen=True)
class Unavailable:
    name: str
    reason: UnavailableReason
    detail: str


ZmanResult = ZmanTime | Unavailable


def _check_date(d: date) -> None:
    if isinstance(d, datetime) or not isinstance(d, date):
        raise HebCalError("a plain datetime.date is required")


def _solar_day(loc: Location, d: date) -> tuple[date, float]:
    """(UTC base date, transit minutes) of the solar noon whose local civil date is ``d``."""
    _check_date(d)
    best: tuple[float, date, float] | None = None
    for offset in (-1, 0, 1):
        base = d + timedelta(days=offset)
        noon = transit_minutes(base, loc.longitude)
        local = minutes_to_utc(base, noon).astimezone(loc.tz)
        if local.date() == d:
            distance = abs((local.hour * 60 + local.minute) - 720)
            if best is None or distance < best[0]:
                best = (distance, base, noon)
    if best is None:  # pragma: no cover - cannot happen for real zones
        raise HebCalError("could not place solar noon on the requested civil date")
    return best[1], best[2]


def _make(loc: Location, name: str, utc: datetime) -> ZmanTime:
    return ZmanTime(name=name, utc=utc, local=utc.astimezone(loc.tz))


_UNAVAILABLE_DETAIL = {
    UnavailableReason.SUN_ALWAYS_BELOW_ANGLE: "the sun does not reach the required altitude today",
    UnavailableReason.SUN_ALWAYS_ABOVE_ANGLE: "the sun does not descend to the required altitude",
    UnavailableReason.NOT_CONVERGED: "the solar geometry did not resolve to a unique time",
    UnavailableReason.DEPENDS_ON_UNAVAILABLE: "",
}


def _unavail(name: str, why: Unreachable) -> Unavailable:
    reason = UnavailableReason(why.value)
    return Unavailable(name, reason, _UNAVAILABLE_DETAIL[reason])


def _horizon_zenith(loc: Location, horizon: Horizon) -> float:
    if not isinstance(horizon, Horizon):
        raise ConventionRequired("an explicit Horizon is required")
    if horizon is Horizon.SEA_LEVEL:
        return ZENITH_SUNRISE_SUNSET
    if loc.elevation_m is None:
        raise ConventionRequired("Horizon.ELEVATION_ADJUSTED requires Location.elevation_m")
    return ZENITH_SUNRISE_SUNSET + elevation_dip_degrees(loc.elevation_m)


def _sun_event(loc: Location, d: date, name: str, zenith: float, *, rising: bool) -> ZmanResult:
    base, noon = _solar_day(loc, d)
    result = event_minutes(
        base, loc.latitude, loc.longitude, zenith, rising=rising, noon_minutes=noon
    )
    if isinstance(result, Unreachable):
        return _unavail(name, result)
    # Sanity: the morning event precedes transit, the evening event follows it, within a day.
    if (rising and not noon - 720.0 < result < noon) or (
        not rising and not noon < result < noon + 720.0
    ):
        return _unavail(name, Unreachable.NOT_CONVERGED)
    return _make(loc, name, minutes_to_utc(base, result))


def _shift(res: ZmanResult, minutes: float, name: str) -> ZmanResult:
    if isinstance(res, Unavailable):
        return Unavailable(
            name,
            UnavailableReason.DEPENDS_ON_UNAVAILABLE,
            f"{res.name} unavailable ({res.reason.value})",
        )
    utc = res.utc + timedelta(minutes=minutes)
    return ZmanTime(name, utc, utc.astimezone(res.local.tzinfo))


# -- sun events -------------------------------------------------------------------------


def sunrise(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    """Sunrise: sun's centre at zenith 90 deg 50' (sea level) or lowered by the dip for the
    observer's elevation (``Horizon.ELEVATION_ADJUSTED``)."""
    return _sun_event(loc, d, "sunrise", _horizon_zenith(loc, horizon), rising=True)


def sunset(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    """Sunset: mirror of :func:`sunrise`."""
    return _sun_event(loc, d, "sunset", _horizon_zenith(loc, horizon), rising=False)


def sunrise_sea_level(loc: Location, d: date) -> ZmanResult:
    """Sunrise at zenith 90 deg 50', ignoring elevation."""
    return sunrise(loc, d, Horizon.SEA_LEVEL)


def sunset_sea_level(loc: Location, d: date) -> ZmanResult:
    return sunset(loc, d, Horizon.SEA_LEVEL)


def sunrise_elevation_adjusted(loc: Location, d: date) -> ZmanResult:
    """Sunrise with the horizon lowered by the geometric dip for ``loc.elevation_m``."""
    return sunrise(loc, d, Horizon.ELEVATION_ADJUSTED)


def sunset_elevation_adjusted(loc: Location, d: date) -> ZmanResult:
    return sunset(loc, d, Horizon.ELEVATION_ADJUSTED)


def solar_noon(loc: Location, d: date) -> ZmanTime:
    """Astronomical solar transit (the sun is due south/north).  Always exists."""
    base, noon = _solar_day(loc, d)
    return _make(loc, "solar_noon", minutes_to_utc(base, noon))


def _degrees_event(
    loc: Location, d: date, name: str, degrees: float, *, rising: bool
) -> ZmanResult:
    return _sun_event(loc, d, name, 90.0 + degrees, rising=rising)


# -- alot / misheyakir ------------------------------------------------------------------


def alot_hashachar_16_1_degrees(loc: Location, d: date) -> ZmanResult:
    """Dawn: sun 16.1 deg below the horizon (zenith 106.1), morning."""
    return _degrees_event(loc, d, "alot_16_1_degrees", 16.1, rising=True)


def alot_hashachar_72_minutes(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    """Dawn: a fixed 72 minutes before :func:`sunrise` (with the given horizon)."""
    return _shift(sunrise(loc, d, horizon), -72.0, "alot_72_fixed_minutes")


def alot_hashachar_90_minutes(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    """Dawn: a fixed 90 minutes before :func:`sunrise`."""
    return _shift(sunrise(loc, d, horizon), -90.0, "alot_90_fixed_minutes")


def alot_hashachar(
    loc: Location, d: date, definition: AlotDefinition, horizon: Horizon
) -> ZmanResult:
    if definition is AlotDefinition.DEGREES_16_1:
        return alot_hashachar_16_1_degrees(loc, d)
    if definition is AlotDefinition.FIXED_72_MINUTES:
        return alot_hashachar_72_minutes(loc, d, horizon)
    if definition is AlotDefinition.FIXED_90_MINUTES:
        return alot_hashachar_90_minutes(loc, d, horizon)
    raise ConventionRequired("an explicit AlotDefinition is required")


def misheyakir_11_5_degrees(loc: Location, d: date) -> ZmanResult:
    """Earliest time for tallit and tefillin by this definition: sun 11.5 deg below the
    horizon (zenith 101.5), morning."""
    return _degrees_event(loc, d, "misheyakir_11_5_degrees", 11.5, rising=True)


# -- tzeit ------------------------------------------------------------------------------


def tzeit_8_5_degrees(loc: Location, d: date) -> ZmanResult:
    """Nightfall: sun 8.5 deg below the horizon (zenith 98.5), evening."""
    return _degrees_event(loc, d, "tzeit_8_5_degrees", 8.5, rising=False)


def tzeit_7_083_degrees(loc: Location, d: date) -> ZmanResult:
    """Nightfall: sun 7 deg 5' (7.0833 deg) below the horizon (zenith 97.0833), evening."""
    return _degrees_event(loc, d, "tzeit_7_083_degrees", 7.0 + 5.0 / 60.0, rising=False)


def tzeit_72_minutes(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    """Nightfall: a fixed 72 minutes after :func:`sunset`."""
    return _shift(sunset(loc, d, horizon), 72.0, "tzeit_72_fixed_minutes")


def tzeit_42_minutes(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    """Nightfall: a fixed 42 minutes after :func:`sunset`."""
    return _shift(sunset(loc, d, horizon), 42.0, "tzeit_42_fixed_minutes")


def tzeit_three_stars_at_depression(
    loc: Location, d: date, depression_degrees: float
) -> ZmanResult:
    """Nightfall at a *caller-supplied* solar depression.  The module embeds no number for
    "three stars"; whichever opinion the caller follows supplies it."""
    if not isinstance(depression_degrees, int | float) or not 0.0 < depression_degrees < 30.0:
        raise ConventionRequired("an explicit depression in (0, 30) degrees is required")
    return _degrees_event(
        loc,
        d,
        f"tzeit_three_stars_at_{depression_degrees:g}_degrees",
        float(depression_degrees),
        rising=False,
    )


def tzeit_hakochavim(
    loc: Location,
    d: date,
    definition: TzeitDefinition,
    horizon: Horizon,
    three_stars_depression_degrees: float | None = None,
) -> ZmanResult:
    if definition is TzeitDefinition.DEGREES_8_5:
        return tzeit_8_5_degrees(loc, d)
    if definition is TzeitDefinition.DEGREES_7_083:
        return tzeit_7_083_degrees(loc, d)
    if definition is TzeitDefinition.FIXED_72_MINUTES:
        return tzeit_72_minutes(loc, d, horizon)
    if definition is TzeitDefinition.FIXED_42_MINUTES:
        return tzeit_42_minutes(loc, d, horizon)
    if definition is TzeitDefinition.THREE_STARS_AT_CALLER_DEGREES:
        if three_stars_depression_degrees is None:
            raise ConventionRequired("three_stars_depression_degrees is required")
        return tzeit_three_stars_at_depression(loc, d, three_stars_depression_degrees)
    raise ConventionRequired("an explicit TzeitDefinition is required")


# -- proportional hours -----------------------------------------------------------------


def _day_bounds(
    loc: Location, d: date, day_model: DayModel, horizon: Horizon
) -> tuple[ZmanTime, ZmanTime] | Unavailable:
    if not isinstance(day_model, DayModel):
        raise ConventionRequired("an explicit DayModel is required")
    if day_model is DayModel.GRA_SUNRISE_SUNSET:
        start, end = sunrise(loc, d, horizon), sunset(loc, d, horizon)
    elif day_model is DayModel.MGA_72_FIXED_MINUTES:
        start, end = alot_hashachar_72_minutes(loc, d, horizon), tzeit_72_minutes(loc, d, horizon)
    elif day_model is DayModel.MGA_90_FIXED_MINUTES:
        start = alot_hashachar_90_minutes(loc, d, horizon)
        end = _shift(sunset(loc, d, horizon), 90.0, "tzeit_90_fixed_minutes")
    else:
        start = alot_hashachar_16_1_degrees(loc, d)
        end = _degrees_event(loc, d, "tzeit_16_1_degrees", 16.1, rising=False)
    for part in (start, end):
        if isinstance(part, Unavailable):
            return Unavailable(
                f"day[{day_model.value}]",
                UnavailableReason.DEPENDS_ON_UNAVAILABLE,
                f"{part.name} unavailable ({part.reason.value})",
            )
    if isinstance(start, Unavailable) or isinstance(end, Unavailable):  # pragma: no cover
        raise HebCalError("internal error: unavailable day boundary not handled")
    return start, end


def sha_zmanit_minutes(
    loc: Location, d: date, day_model: DayModel, horizon: Horizon
) -> float | Unavailable:
    """Length of one proportional hour in minutes for the given day model."""
    bounds = _day_bounds(loc, d, day_model, horizon)
    if isinstance(bounds, Unavailable):
        return bounds
    start, end = bounds
    return (end.utc - start.utc).total_seconds() / 60.0 / 12.0


def _proportional(
    loc: Location, d: date, day_model: DayModel, horizon: Horizon, hours: float, label: str
) -> ZmanResult:
    bounds = _day_bounds(loc, d, day_model, horizon)
    name = f"{label}[{day_model.value}]"
    if isinstance(bounds, Unavailable):
        return Unavailable(name, bounds.reason, bounds.detail)
    start, end = bounds
    hour = (end.utc - start.utc) / 12
    utc = start.utc + hour * hours
    return ZmanTime(name, utc, utc.astimezone(loc.tz))


def sof_zman_shma(loc: Location, d: date, day_model: DayModel, horizon: Horizon) -> ZmanResult:
    """End of the time for the morning Shma: 3 proportional hours into the day."""
    return _proportional(loc, d, day_model, horizon, 3.0, "sof_zman_shma")


def sof_zman_tefilla(loc: Location, d: date, day_model: DayModel, horizon: Horizon) -> ZmanResult:
    """End of the time for the morning Shacharit: 4 proportional hours into the day."""
    return _proportional(loc, d, day_model, horizon, 4.0, "sof_zman_tefilla")


def sof_zman_shma_gra(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    """Sof zman Shma, day = sunrise to sunset."""
    return sof_zman_shma(loc, d, DayModel.GRA_SUNRISE_SUNSET, horizon)


def sof_zman_shma_mga_72(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    """Sof zman Shma, day = 72 fixed minutes before sunrise to 72 after sunset."""
    return sof_zman_shma(loc, d, DayModel.MGA_72_FIXED_MINUTES, horizon)


def sof_zman_tefilla_gra(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    return sof_zman_tefilla(loc, d, DayModel.GRA_SUNRISE_SUNSET, horizon)


def sof_zman_tefilla_mga_72(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    return sof_zman_tefilla(loc, d, DayModel.MGA_72_FIXED_MINUTES, horizon)


def chatzot_solar_noon(loc: Location, d: date) -> ZmanTime:
    """Chatzot defined as astronomical solar noon (sun's transit)."""
    t = solar_noon(loc, d)
    return ZmanTime("chatzot_solar_noon", t.utc, t.local)


def chatzot_midpoint_sunrise_sunset(loc: Location, d: date, horizon: Horizon) -> ZmanResult:
    """Chatzot defined as the midpoint between sunrise and sunset (6 GRA hours).  It differs
    from solar noon by up to about a minute because the day is slightly asymmetric."""
    return _proportional(loc, d, DayModel.GRA_SUNRISE_SUNSET, horizon, 6.0, "chatzot_midpoint")


def mincha_gedola(loc: Location, d: date, day_model: DayModel, horizon: Horizon) -> ZmanResult:
    """Earliest mincha by the 'half a proportional hour after chatzot' definition: 6.5 hours."""
    return _proportional(loc, d, day_model, horizon, 6.5, "mincha_gedola")


def mincha_gedola_30_minutes_after_solar_noon(loc: Location, d: date) -> ZmanResult:
    """Earliest mincha defined as a fixed 30 minutes after astronomical solar noon."""
    t = solar_noon(loc, d)
    utc = t.utc + timedelta(minutes=30)
    return ZmanTime("mincha_gedola_30_minutes_after_solar_noon", utc, utc.astimezone(loc.tz))


def mincha_ketana(loc: Location, d: date, day_model: DayModel, horizon: Horizon) -> ZmanResult:
    """9.5 proportional hours into the day."""
    return _proportional(loc, d, day_model, horizon, 9.5, "mincha_ketana")


def plag_hamincha(loc: Location, d: date, day_model: DayModel, horizon: Horizon) -> ZmanResult:
    """10.75 proportional hours into the day (1.25 hours before its end)."""
    return _proportional(loc, d, day_model, horizon, 10.75, "plag_hamincha")


# -- candle lighting --------------------------------------------------------------------


def candle_lighting(
    loc: Location, d: date, minutes_before_sunset: int, horizon: Horizon
) -> ZmanResult:
    """Candle lighting on civil date ``d``: ``minutes_before_sunset`` fixed minutes before
    :func:`sunset`.  The offset is a **required** argument: customs differ (commonly 18, 20, 30,
    40) and none is assumed."""
    if (
        isinstance(minutes_before_sunset, bool)
        or not isinstance(minutes_before_sunset, int)
        or not 0 <= minutes_before_sunset <= 120
    ):
        raise ConventionRequired("an explicit candle-lighting offset (0..120 minutes) is required")
    return _shift(
        sunset(loc, d, horizon),
        -float(minutes_before_sunset),
        f"candle_lighting_{minutes_before_sunset}_minutes_before_sunset",
    )


# -- convention-driven entry point ------------------------------------------------------


class Zman(Enum):
    SUNRISE = "sunrise"
    SUNSET = "sunset"
    SOLAR_NOON = "solar_noon"
    CHATZOT_SOLAR_NOON = "chatzot_solar_noon"
    CHATZOT_MIDPOINT_SUNRISE_SUNSET = "chatzot_midpoint_sunrise_sunset"
    ALOT_HASHACHAR = "alot_hashachar"
    MISHEYAKIR_11_5_DEGREES = "misheyakir_11_5_degrees"
    SOF_ZMAN_SHMA = "sof_zman_shma"
    SOF_ZMAN_TEFILLA = "sof_zman_tefilla"
    MINCHA_GEDOLA = "mincha_gedola"
    MINCHA_GEDOLA_30_MINUTES_AFTER_SOLAR_NOON = "mincha_gedola_30_minutes_after_solar_noon"
    MINCHA_KETANA = "mincha_ketana"
    PLAG_HAMINCHA = "plag_hamincha"
    CANDLE_LIGHTING = "candle_lighting"
    TZEIT_HAKOCHAVIM = "tzeit_hakochavim"


def _horizon_if(convention: Convention, needed: bool) -> Horizon:
    """The convention's horizon when the zman depends on it, else a placeholder that the
    selected (degree-based) definition ignores."""
    return convention.require_horizon() if needed else Horizon.SEA_LEVEL


def _day_model_needs_horizon(day_model: DayModel) -> bool:
    return day_model is not DayModel.MGA_16_1_DEGREES


def _alot_needs_horizon(definition: AlotDefinition) -> bool:
    return definition is not AlotDefinition.DEGREES_16_1


def _tzeit_needs_horizon(definition: TzeitDefinition) -> bool:
    return definition in (TzeitDefinition.FIXED_72_MINUTES, TzeitDefinition.FIXED_42_MINUTES)


def compute_zman(zman: Zman, loc: Location, d: date, convention: Convention | None) -> ZmanResult:
    """Compute one zman under an explicit :class:`Convention`.

    Raises :class:`ConventionRequired` if ``convention`` is ``None`` or lacks a field the zman
    depends on (e.g. ``SOF_ZMAN_SHMA`` needs ``day_model``, and ``horizon`` unless the day model
    is degree-based).
    """
    if convention is None:
        raise ConventionRequired("a Convention is required")
    if not isinstance(zman, Zman):
        raise HebCalError("unknown zman")

    if zman is Zman.SUNRISE:
        return sunrise(loc, d, convention.require_horizon())
    if zman is Zman.SUNSET:
        return sunset(loc, d, convention.require_horizon())
    if zman is Zman.SOLAR_NOON:
        return solar_noon(loc, d)
    if zman is Zman.CHATZOT_SOLAR_NOON:
        return chatzot_solar_noon(loc, d)
    if zman is Zman.CHATZOT_MIDPOINT_SUNRISE_SUNSET:
        return chatzot_midpoint_sunrise_sunset(loc, d, convention.require_horizon())
    if zman is Zman.ALOT_HASHACHAR:
        alot = convention.require_alot()
        return alot_hashachar(loc, d, alot, _horizon_if(convention, _alot_needs_horizon(alot)))
    if zman is Zman.MISHEYAKIR_11_5_DEGREES:
        return misheyakir_11_5_degrees(loc, d)
    if zman is Zman.MINCHA_GEDOLA_30_MINUTES_AFTER_SOLAR_NOON:
        return mincha_gedola_30_minutes_after_solar_noon(loc, d)
    if zman is Zman.CANDLE_LIGHTING:
        return candle_lighting(
            loc, d, convention.require_candle_lighting_minutes(), convention.require_horizon()
        )
    if zman is Zman.TZEIT_HAKOCHAVIM:
        tz_def = convention.require_tzeit()
        return tzeit_hakochavim(
            loc,
            d,
            tz_def,
            _horizon_if(convention, _tzeit_needs_horizon(tz_def)),
            convention.three_stars_depression_degrees,
        )
    # proportional-hour zmanim
    day_model = convention.require_day_model()
    horizon = _horizon_if(convention, _day_model_needs_horizon(day_model))
    if zman is Zman.SOF_ZMAN_SHMA:
        return sof_zman_shma(loc, d, day_model, horizon)
    if zman is Zman.SOF_ZMAN_TEFILLA:
        return sof_zman_tefilla(loc, d, day_model, horizon)
    if zman is Zman.MINCHA_GEDOLA:
        return mincha_gedola(loc, d, day_model, horizon)
    if zman is Zman.MINCHA_KETANA:
        return mincha_ketana(loc, d, day_model, horizon)
    return plag_hamincha(loc, d, day_model, horizon)  # PLAG_HAMINCHA


def compute_zmanim(
    loc: Location, d: date, convention: Convention | None, zmanim: Iterable[Zman]
) -> dict[Zman, ZmanResult]:
    """Compute several zmanim under one convention (raises on the first missing convention)."""
    return {z: compute_zman(z, loc, d, convention) for z in zmanim}


# -- fast days --------------------------------------------------------------------------


@dataclass(frozen=True)
class FastTimes:
    fast: FastDay
    observed_on: date  # civil date of the fast (after Shabbat shifts)
    begins: ZmanResult
    begins_description: str
    ends: ZmanResult
    ends_description: str


def fast_times(
    fast: FastDay, hebrew_year: int, loc: Location, convention: Convention | None
) -> FastTimes:
    """Begin and end of a fast, from the explicit convention only.

    * Yom Kippur and Tisha B'Av begin at the **sunset that precedes the observed day** (the
      evening before, using ``convention.horizon``).  This is the sunset instant itself; earlier
      acceptance of the fast and the customary pre-fast meal timing are not modelled.
    * The other fasts begin at alot hashachar (``convention.alot``).
    * All fasts end at tzeit hakochavim (``convention.tzeit``).

    Raises :class:`ConventionRequired` if a needed field is absent.
    """
    if convention is None:
        raise ConventionRequired("a Convention is required")
    if not isinstance(fast, FastDay):
        raise HebCalError("unknown fast")
    observed = fast_date(fast, hebrew_year)
    tz_def = convention.require_tzeit()
    ends = tzeit_hakochavim(
        loc,
        observed,
        tz_def,
        _horizon_if(convention, _tzeit_needs_horizon(tz_def)),
        convention.three_stars_depression_degrees,
    )
    if fast in MAJOR_FASTS:
        begins = sunset(loc, observed - timedelta(days=1), convention.require_horizon())
        begins_description = "sunset on the preceding civil day"
    else:
        alot_def = convention.require_alot()
        begins = alot_hashachar(
            loc, observed, alot_def, _horizon_if(convention, _alot_needs_horizon(alot_def))
        )
        begins_description = f"alot hashachar ({alot_def.value})"
    return FastTimes(
        fast=fast,
        observed_on=observed,
        begins=begins,
        begins_description=begins_description,
        ends=ends,
        ends_description=f"tzeit hakochavim ({tz_def.value})",
    )


def hebrew_year_of(d: date) -> int:
    """Convenience: the Hebrew year number of civil date ``d`` (for :func:`fast_times`)."""
    return HebrewDate.from_gregorian(d).year


__all__ = [
    "AlotDefinition",
    "Convention",
    "DayModel",
    "FastTimes",
    "Horizon",
    "Location",
    "TzeitDefinition",
    "Unavailable",
    "UnavailableReason",
    "Zman",
    "ZmanResult",
    "ZmanTime",
    "alot_hashachar",
    "alot_hashachar_16_1_degrees",
    "alot_hashachar_72_minutes",
    "alot_hashachar_90_minutes",
    "candle_lighting",
    "chatzot_midpoint_sunrise_sunset",
    "chatzot_solar_noon",
    "compute_zman",
    "compute_zmanim",
    "fast_times",
    "hebrew_year_of",
    "mincha_gedola",
    "mincha_gedola_30_minutes_after_solar_noon",
    "mincha_ketana",
    "misheyakir_11_5_degrees",
    "plag_hamincha",
    "sha_zmanit_minutes",
    "sof_zman_shma",
    "sof_zman_shma_gra",
    "sof_zman_shma_mga_72",
    "sof_zman_tefilla",
    "sof_zman_tefilla_gra",
    "sof_zman_tefilla_mga_72",
    "solar_noon",
    "sunrise",
    "sunrise_elevation_adjusted",
    "sunrise_sea_level",
    "sunset",
    "sunset_elevation_adjusted",
    "sunset_sea_level",
    "tzeit_7_083_degrees",
    "tzeit_8_5_degrees",
    "tzeit_42_minutes",
    "tzeit_72_minutes",
    "tzeit_hakochavim",
    "tzeit_three_stars_at_depression",
]
