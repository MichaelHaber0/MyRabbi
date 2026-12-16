"""Static, reviewable data for the conversation features (cities, conventions, holiday names).

STATUS: ENGINEERING DRAFT. Nothing here is a ruling or a recommendation.

* ``CITIES`` is a deliberately tiny gazetteer. The coordinates are the ones the hebcal test-suite
  already cross-checks against an independent source (``tests/test_hebcal_zmanim.py``, kind B/C);
  they are city-centre values, NOT a user's street address, and a user in another part of a large
  city can differ by a minute or more. A place that is not in this table is never guessed: the user
  is asked for coordinates and a time zone instead. Growing the table needs a verified source
  (see BLOCKERS suggestion in the hand-back report).
* ``CONVENTIONS`` are named bundles of the *disputed choices* of :class:`hebcal.zmanim.Convention`.
  They are named for their PARAMETERS, never for a community or an authority, and none is a
  default: the user (or their rabbi) must pick one. Which bundle a given community follows is
  UNVERIFIED and needs rabbinic review; this module makes no claim about it.
* ``israel_for`` decides the Eretz-Yisrael calendar from the time-zone id alone (``Asia/Jerusalem``).
  That is a documented simplification (DRAFT): a user in Israel using a different zone is treated as
  diaspora for the calendar, and the reply always names the calendar that was used.
"""

from __future__ import annotations

from dataclasses import dataclass

from myrabbi.hebcal.holidays import Holiday
from myrabbi.hebcal.zmanim import (
    AlotDefinition,
    Convention,
    DayModel,
    Horizon,
    TzeitDefinition,
)

ISRAEL_TZIDS = frozenset({"Asia/Jerusalem"})


def israel_for(tzid: str) -> bool:
    return tzid in ISRAEL_TZIDS


@dataclass(frozen=True, slots=True)
class City:
    city_id: str
    name: str
    latitude: float
    longitude: float
    tzid: str
    aliases: tuple[str, ...] = ()


CITIES: tuple[City, ...] = (
    City(
        "new-york",
        "New York",
        40.7128,
        -74.0060,
        "America/New_York",
        ("new york", "new york city", "nyc", "ny"),
    ),
    City(
        "jerusalem",
        "Jerusalem",
        31.7683,
        35.2137,
        "Asia/Jerusalem",
        ("jerusalem", "yerushalayim", "ירושלים"),
    ),
    City("london", "London", 51.5074, -0.1278, "Europe/London", ("london",)),
    City(
        "los-angeles",
        "Los Angeles",
        34.0522,
        -118.2437,
        "America/Los_Angeles",
        ("los angeles", "la", "l.a."),
    ),
    City("sydney", "Sydney", -33.8688, 151.2093, "Australia/Sydney", ("sydney",)),
    City(
        "johannesburg",
        "Johannesburg",
        -26.2041,
        28.0473,
        "Africa/Johannesburg",
        ("johannesburg", "joburg"),
    ),
    City("moscow", "Moscow", 55.7558, 37.6173, "Europe/Moscow", ("moscow",)),
    City(
        "buenos-aires",
        "Buenos Aires",
        -34.6037,
        -58.3816,
        "America/Argentina/Buenos_Aires",
        ("buenos aires",),
    ),
    City("singapore", "Singapore", 1.3521, 103.8198, "Asia/Singapore", ("singapore",)),
    City("anchorage", "Anchorage", 61.2181, -149.9003, "America/Anchorage", ("anchorage",)),
)
_BY_ID = {c.city_id: c for c in CITIES}
_BY_ALIAS: dict[str, City] = {}
for _c in CITIES:
    _BY_ALIAS[_c.name.casefold()] = _c
    for _a in _c.aliases:
        _BY_ALIAS[_a.casefold()] = _c


def city_by_id(city_id: str) -> City | None:
    return _BY_ID.get(city_id)


def city_by_name(name: str) -> City | None:
    return _BY_ALIAS.get(" ".join(name.casefold().split()).strip(" .,!"))


def city_names() -> str:
    return ", ".join(c.name for c in CITIES)


# ---- zmanim conventions ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ConventionPreset:
    name: str
    convention: Convention
    details: tuple[str, ...]


_HORIZON = {
    Horizon.SEA_LEVEL: "sunrise/sunset measured at sea level (zenith 90 deg 50 min)",
    Horizon.ELEVATION_ADJUSTED: "sunrise/sunset adjusted for elevation",
}
_DAY = {
    DayModel.GRA_SUNRISE_SUNSET: "halachic hour = 1/12 of the day from sunrise to sunset",
    DayModel.MGA_72_FIXED_MINUTES: "halachic hour = 1/12 of the day from 72 minutes before "
    "sunrise to 72 minutes after sunset",
    DayModel.MGA_90_FIXED_MINUTES: "halachic hour = 1/12 of the day from 90 minutes before "
    "sunrise to 90 minutes after sunset",
    DayModel.MGA_16_1_DEGREES: "halachic hour = 1/12 of the day from sun 16.1 deg below the "
    "horizon (dawn) to the same at dusk",
}
_ALOT = {
    AlotDefinition.DEGREES_16_1: "dawn (alot) = sun 16.1 deg below the horizon",
    AlotDefinition.FIXED_72_MINUTES: "dawn (alot) = 72 minutes before sunrise",
    AlotDefinition.FIXED_90_MINUTES: "dawn (alot) = 90 minutes before sunrise",
}
_TZEIT = {
    TzeitDefinition.DEGREES_8_5: "nightfall (tzeit) = sun 8.5 deg below the horizon",
    TzeitDefinition.DEGREES_7_083: "nightfall (tzeit) = sun 7.083 deg below the horizon",
    TzeitDefinition.FIXED_72_MINUTES: "nightfall (tzeit) = 72 minutes after sunset",
    TzeitDefinition.FIXED_42_MINUTES: "nightfall (tzeit) = 42 minutes after sunset",
    TzeitDefinition.THREE_STARS_AT_CALLER_DEGREES: "nightfall (tzeit) = caller-supplied angle",
}


def describe(c: Convention) -> tuple[str, ...]:
    out: list[str] = []
    if c.horizon is not None:
        out.append(_HORIZON[c.horizon])
    if c.day_model is not None:
        out.append(_DAY[c.day_model])
    if c.alot is not None:
        out.append(_ALOT[c.alot])
    if c.tzeit is not None:
        out.append(_TZEIT[c.tzeit])
    if c.candle_lighting_minutes is not None:
        out.append(f"candle lighting = {c.candle_lighting_minutes} minutes before sunset")
    return tuple(out)


def _preset(name: str, c: Convention) -> ConventionPreset:
    return ConventionPreset(name, c, describe(c))


_SEA = Horizon.SEA_LEVEL
_GRA = DayModel.GRA_SUNRISE_SUNSET
CONVENTIONS: tuple[ConventionPreset, ...] = (
    _preset(
        "gra-85-cl18",
        Convention(
            horizon=_SEA,
            day_model=_GRA,
            alot=AlotDefinition.DEGREES_16_1,
            tzeit=TzeitDefinition.DEGREES_8_5,
            candle_lighting_minutes=18,
        ),
    ),
    _preset(
        "gra-85-cl40",
        Convention(
            horizon=_SEA,
            day_model=_GRA,
            alot=AlotDefinition.DEGREES_16_1,
            tzeit=TzeitDefinition.DEGREES_8_5,
            candle_lighting_minutes=40,
        ),
    ),
    _preset(
        "gra-72-cl18",
        Convention(
            horizon=_SEA,
            day_model=_GRA,
            alot=AlotDefinition.FIXED_72_MINUTES,
            tzeit=TzeitDefinition.FIXED_72_MINUTES,
            candle_lighting_minutes=18,
        ),
    ),
    _preset(
        "mga-72-cl18",
        Convention(
            horizon=_SEA,
            day_model=DayModel.MGA_72_FIXED_MINUTES,
            alot=AlotDefinition.FIXED_72_MINUTES,
            tzeit=TzeitDefinition.FIXED_72_MINUTES,
            candle_lighting_minutes=18,
        ),
    ),
)
_CONV_BY_NAME = {p.name: p for p in CONVENTIONS}


def convention_by_name(name: str) -> ConventionPreset | None:
    return _CONV_BY_NAME.get(name.strip().casefold())


def convention_menu() -> tuple[str, ...]:
    return tuple(f"{i}) {p.name}: " + "; ".join(p.details) for i, p in enumerate(CONVENTIONS, 1))


# ---- holidays -------------------------------------------------------------------------------

HOLIDAY_NAMES: dict[Holiday, str] = {
    Holiday.ROSH_HASHANA: "Rosh Hashana",
    Holiday.TZOM_GEDALIAH: "Tzom Gedaliah (fast)",
    Holiday.YOM_KIPPUR: "Yom Kippur",
    Holiday.SUKKOT: "Sukkot",
    Holiday.SHMINI_ATZERET: "Shmini Atzeret",
    Holiday.SIMCHAT_TORAH: "Simchat Torah",
    Holiday.CHANUKAH: "Chanukah",
    Holiday.ASARA_BTEVET: "Asara B'Tevet (fast)",
    Holiday.TU_BISHVAT: "Tu BiShvat",
    Holiday.PURIM_KATAN: "Purim Katan",
    Holiday.SHUSHAN_PURIM_KATAN: "Shushan Purim Katan",
    Holiday.TAANIT_ESTHER: "Ta'anit Esther (fast)",
    Holiday.PURIM: "Purim",
    Holiday.SHUSHAN_PURIM: "Shushan Purim",
    Holiday.TAANIT_BECHOROT: "Ta'anit Bechorot (fast)",
    Holiday.PESACH: "Pesach",
    Holiday.PESACH_SHENI: "Pesach Sheni",
    Holiday.LAG_BAOMER: "Lag BaOmer",
    Holiday.SHAVUOT: "Shavuot",
    Holiday.SEVENTEEN_TAMMUZ: "17 Tammuz (fast)",
    Holiday.TISHA_BAV: "Tisha B'Av (fast)",
    Holiday.TU_BAV: "Tu B'Av",
    Holiday.ROSH_CHODESH: "Rosh Chodesh",
}

# alias (apostrophes removed, case-folded) -> holiday. Longest alias wins when matching.
HOLIDAY_ALIASES: dict[str, Holiday] = {
    "rosh hashana": Holiday.ROSH_HASHANA,
    "rosh hashanah": Holiday.ROSH_HASHANA,
    "rosh hashono": Holiday.ROSH_HASHANA,
    "rosh ha shana": Holiday.ROSH_HASHANA,
    "ראש השנה": Holiday.ROSH_HASHANA,
    "yom kippur": Holiday.YOM_KIPPUR,
    "yom kipur": Holiday.YOM_KIPPUR,
    "יום כיפור": Holiday.YOM_KIPPUR,
    "sukkot": Holiday.SUKKOT,
    "succos": Holiday.SUKKOT,
    "sukkos": Holiday.SUKKOT,
    "סוכות": Holiday.SUKKOT,
    "shmini atzeret": Holiday.SHMINI_ATZERET,
    "shemini atzeret": Holiday.SHMINI_ATZERET,
    "shemini atzeres": Holiday.SHMINI_ATZERET,
    "simchat torah": Holiday.SIMCHAT_TORAH,
    "simchas torah": Holiday.SIMCHAT_TORAH,
    "simchat tora": Holiday.SIMCHAT_TORAH,
    "chanukah": Holiday.CHANUKAH,
    "chanuka": Holiday.CHANUKAH,
    "hanukkah": Holiday.CHANUKAH,
    "hanukah": Holiday.CHANUKAH,
    "hanuka": Holiday.CHANUKAH,
    "חנוכה": Holiday.CHANUKAH,
    "tu bishvat": Holiday.TU_BISHVAT,
    "tu bshvat": Holiday.TU_BISHVAT,
    "tu b shvat": Holiday.TU_BISHVAT,
    "purim": Holiday.PURIM,
    "פורים": Holiday.PURIM,
    "taanit esther": Holiday.TAANIT_ESTHER,
    "taanis esther": Holiday.TAANIT_ESTHER,
    "fast of esther": Holiday.TAANIT_ESTHER,
    "pesach": Holiday.PESACH,
    "pesah": Holiday.PESACH,
    "passover": Holiday.PESACH,
    "פסח": Holiday.PESACH,
    "lag baomer": Holiday.LAG_BAOMER,
    "lag bomer": Holiday.LAG_BAOMER,
    "lag ba omer": Holiday.LAG_BAOMER,
    "shavuot": Holiday.SHAVUOT,
    "shavuos": Holiday.SHAVUOT,
    "shavuoth": Holiday.SHAVUOT,
    "שבועות": Holiday.SHAVUOT,
    "17 tammuz": Holiday.SEVENTEEN_TAMMUZ,
    "seventeenth of tammuz": Holiday.SEVENTEEN_TAMMUZ,
    "shiva asar btamuz": Holiday.SEVENTEEN_TAMMUZ,
    "tisha bav": Holiday.TISHA_BAV,
    "tisha beav": Holiday.TISHA_BAV,
    "tisha b av": Holiday.TISHA_BAV,
    "9 av": Holiday.TISHA_BAV,
    "תשעה באב": Holiday.TISHA_BAV,
    "tzom gedaliah": Holiday.TZOM_GEDALIAH,
    "tzom gedalia": Holiday.TZOM_GEDALIAH,
    "fast of gedaliah": Holiday.TZOM_GEDALIAH,
    "asara btevet": Holiday.ASARA_BTEVET,
    "asara b tevet": Holiday.ASARA_BTEVET,
    "10 tevet": Holiday.ASARA_BTEVET,
    "rosh chodesh": Holiday.ROSH_CHODESH,
    "ראש חודש": Holiday.ROSH_CHODESH,
}
