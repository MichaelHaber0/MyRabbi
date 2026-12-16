"""Conversation features: daily learning, calendar/zmanim queries, opt-in reminder plans, bookmarks,
study plans, question prep, follow-ups and multi-question handling.

Everything is SYNTHETIC: the demo world (placeholder corpus, mock WhatsApp) and made-up senders.
Calendar expectations are computed from ``myrabbi.hebcal`` itself (whose own correctness is tested
in tests/test_hebcal_*.py), so these tests check the PLUMBING and the honesty rules: nothing is
guessed, the convention is named, nothing is stored that is message text, and every reply is a typed
template that the authorizer will seal.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from myrabbi.conversation import feature_data as fd
from myrabbi.conversation import feature_parse as fp
from myrabbi.conversation.consent import PROFILE_STORAGE
from myrabbi.conversation.demo import DemoWorld, build_world
from myrabbi.conversation.feature_parse import Command, Kind, When
from myrabbi.conversation.feature_store import MAX_BOOKMARKS
from myrabbi.conversation.features import FeatureRouter, Place, Resubmit
from myrabbi.conversation.replies import DialogReply, Reroute
from myrabbi.hebcal.dafyomi import daf_yomi
from myrabbi.hebcal.hebdate import HebrewDate
from myrabbi.hebcal.holidays import Holiday, holidays_between
from myrabbi.hebcal.parasha import parasha_of_week
from myrabbi.hebcal.reminders import deny_all_budget
from myrabbi.hebcal.zmanim import Zman, ZmanTime, compute_zman
from myrabbi.profiles.model import Declared, Profile
from myrabbi.validation.answer import has_authority_claim
from myrabbi.validation.dialog import TEMPLATES, DialogCategory, Slot, render

A = "+15550000001"
B = "+15550000002"
NOW = datetime(2026, 12, 16, 15, 30, tzinfo=UTC)  # a Wednesday
TODAY = NOW.date()
PRACTICAL_Q = "is it permitted to use a synthetic widget today"
SAMPLE = Path(__file__).parents[1] / "scripts" / "sample_conversations.py"


@pytest.fixture
def w(tmp_path: Path) -> Iterator[DemoWorld]:
    world = build_world(tmp_path, clock=lambda: NOW)
    yield world
    world.close()


def ctx(w: DemoWorld, who: str = A):  # type: ignore[no-untyped-def]
    return w.processor._hasher.context_for(who)


def grant(w: DemoWorld, who: str = A) -> None:
    w.consent.grant(ctx(w, who), PROFILE_STORAGE)


def say(w: DemoWorld, text: str, who: str = A) -> str:
    out = w.say(who, text)
    assert len(out) == 1, out
    return out[0]


def rows(w: DemoWorld) -> list[tuple[str, str, str]]:
    cur = w.handler._data._conn.execute("SELECT user_id, key, value FROM user_data ORDER BY key")
    return [(str(a), str(b), str(c)) for a, b, c in cur.fetchall()]


def feat_rows(w: DemoWorld, who: str = A) -> dict[str, str]:
    uid = ctx(w, who).user_id
    return {k: v for u, k, v in rows(w) if u == uid and k.startswith("feat.")}


def set_place(w: DemoWorld, city: str = "Jerusalem", who: str = A) -> None:
    say(w, f"location {city}", who)


def set_conv(w: DemoWorld, name: str = "gra-85-cl18", who: str = A) -> None:
    say(w, f"convention {name}", who)


# =============================================================================== parser (pure) ====


@pytest.mark.parametrize(
    "text",
    [
        "parasha",
        "parsha",
        "parshas",
        "parashat hashavua",
        "parshat shavua",
        "Parashah?",
        "what's the parsha this week?",
        "torah portion",
        "weekly portion",
        "sedra",
        "פרשת השבוע",
        "הפרשה",
        "פָּרָשַׁת הַשָּׁבוּעַ",  # with niqqud
    ],
)
def test_parasha_transliterations_and_hebrew(text: str) -> None:
    c = fp.parse_command(text)
    assert c is not None and c.kind is Kind.PARASHA


@pytest.mark.parametrize(
    "text",
    [
        "daf yomi",
        "dafyomi",
        "daf hayomi",
        "Daf Yomi?",
        "DAF YOMI",
        "today's daf",
        "what daf are we on",
        "page of the day",
        "דף יומי",
        "הדף היומי",
    ],
)
def test_daf_transliterations_and_hebrew(text: str) -> None:
    c = fp.parse_command(text)
    assert c is not None and c.kind is Kind.DAF


@pytest.mark.parametrize(
    "text",
    [
        "zmanim",
        "zemanim",
        "Zmanim?",
        "candle lighting",
        "when is sunset",
        "sof zman shma",
        "shabbat times",
        "when does shabbos start",
        "זמנים",
        "הדלקת נרות",
    ],
)
def test_zmanim_transliterations_and_hebrew(text: str) -> None:
    c = fp.parse_command(text)
    assert c is not None and c.kind is Kind.ZMANIM


@pytest.mark.parametrize(
    "text",
    [
        "date",
        "today",
        "what's the date",
        "what is today's date",
        "hebrew date",
        "Jewish date?",
        "what day is it",
        "מה התאריך",
        "תאריך עברי",
    ],
)
def test_date_phrases(text: str) -> None:
    c = fp.parse_command(text)
    assert c is not None and c.kind is Kind.DATE


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("today's learning", Kind.DAILY),
        ("daily learning", Kind.DAILY),
        ("what should I learn today", Kind.DAILY),
        ("לימוד יומי", Kind.DAILY),
        ("parasha and daf", Kind.DAILY),
        ("upcoming holidays", Kind.UPCOMING),
        ("jewish calendar", Kind.UPCOMING),
    ],
)
def test_daily_and_calendar_kinds(text: str, kind: Kind) -> None:
    c = fp.parse_command(text)
    assert c is not None and c.kind is kind


@pytest.mark.parametrize(
    ("text", "holiday"),
    [
        ("when is chanukah", Holiday.CHANUKAH),
        ("when is hanukkah", Holiday.CHANUKAH),
        ("when's purim?", Holiday.PURIM),
        ("when is passover", Holiday.PESACH),
        ("rosh hashana", Holiday.ROSH_HASHANA),
        ("when is tisha b'av", Holiday.TISHA_BAV),
        ("when is 17 tammuz", Holiday.SEVENTEEN_TAMMUZ),
        ("when is shavuos", Holiday.SHAVUOT),
        ("when is simchat torah", Holiday.SIMCHAT_TORAH),
        ("when is tu b'shvat", Holiday.TU_BISHVAT),
        ("חנוכה", Holiday.CHANUKAH),
    ],
)
def test_holiday_names(text: str, holiday: Holiday) -> None:
    c = fp.parse_command(text)
    assert c is not None and c.kind is Kind.HOLIDAY and c.arg == holiday.value


@pytest.mark.parametrize(
    "text",
    [
        "can I drive on shabbat",
        "is it permitted to turn on a light after candle lighting",
        "what does daf 2 of berachot say",
        "should I light candles before sunset",
        "is chanukah candle lighting kosher",
        "I just ate chicken, can I have milk now?",
        "what is the weather",
        "quiz me on today's learning",
        "prepare this question for my rabbi",
        "show source",
        "daf 12a",
        "zmanim on december 25",
        "zmanim after shabbat",
        "erev shabbat zmanim",
        "date next month",
        "parasha " + "very long " * 8,
        "",
        "x" * 500,
    ],
)
def test_not_a_feature_command(text: str) -> None:
    assert fp.parse_command(text) is None


@pytest.mark.parametrize(
    ("text", "when"),
    [
        ("daf today", When(offset=0)),
        ("daf tomorrow", When(offset=1)),
        ("daf yesterday", When(offset=-1)),
        ("daf day after tomorrow", When(offset=2)),
        ("daf next week", When(offset=7)),
        ("daf in 5 days", When(offset=5)),
        ("daf 3 days ago", When(offset=-3)),
        ("daf on 2026-12-25", When(on=date(2026, 12, 25))),
        ("daf friday", When(weekday=4)),
        ("daf next friday", When(weekday=4, strict=True)),
        ("daf shabbat", When(weekday=5)),
        ("daf מחר", When(offset=1)),
    ],
)
def test_when_phrases(text: str, when: When) -> None:
    c = fp.parse_command(text)
    assert c is not None and c.kind is Kind.DAF and c.when == when


def test_when_resolution_rules() -> None:
    wed = date(2026, 12, 16)
    assert When(weekday=4).resolve(wed) == date(2026, 12, 18)
    assert When(weekday=2).resolve(wed) == wed  # on or after today
    assert When(weekday=2, strict=True).resolve(wed) == date(2026, 12, 23)
    assert When(weekday=5).resolve(date(2026, 12, 19)) == date(2026, 12, 19)  # Shabbat itself
    assert When(offset=10_000).resolve(wed) is None  # out of range -> None, never clamped
    assert When(on=date(1900, 1, 1)).resolve(wed) is None
    assert When(on=date(2300, 1, 1)).resolve(wed) is None


def test_impossible_iso_date_is_refused_not_guessed() -> None:
    c = fp.parse_command("daf 2026-02-31")
    assert c is not None and c.when is not None and c.when.resolve(TODAY) is None


@pytest.mark.parametrize(
    ("text", "city"),
    [
        ("Jerusalem", "jerusalem"),
        ("new york", "new-york"),
        ("NYC", "new-york"),
        ("Los Angeles", "los-angeles"),
        ("ירושלים", "jerusalem"),
        ("  London!  ", "london"),
    ],
)
def test_city_resolution(text: str, city: str) -> None:
    spec = fp.resolve_place(text)
    assert spec is not None and spec.city_id == city


def test_coordinate_resolution_and_rejection() -> None:
    ok = fp.resolve_place("40.71 -74.00 america/new_york")
    assert ok is not None and ok.tzid == "America/New_York" and ok.latitude == 40.71
    assert fp.resolve_place("91 10 Europe/London") is None  # latitude out of range
    assert fp.resolve_place("10 181 Europe/London") is None
    assert fp.resolve_place("10 10 Not/AZone") is None
    assert fp.resolve_place("Atlantis") is None
    assert fp.resolve_place("") is None


def test_location_phrases_need_a_resolvable_place_when_implicit() -> None:
    c = fp.parse_command("I am in London")
    assert c is not None and c.kind is Kind.SET_LOCATION
    # an ordinary sentence that starts the same way is NOT a location command
    assert fp.parse_command("I am in the middle of cooking, can I add milk?") is None
    c2 = fp.parse_command("location Atlantis")  # explicit, so we say we don't know it
    assert c2 is not None and c2.kind is Kind.SET_LOCATION
    assert fp.parse_command("location " + "word " * 8) is None


@pytest.mark.parametrize(
    ("text", "cat"),
    [
        ("remind me about the daf", "daf_yomi"),
        ("remind me about the parasha", "parasha"),
        ("remind me about candle lighting", "zmanim"),
        ("remind me about holidays", "holiday"),
        ("remind me about fast days", "fast_day"),
        ("remind me", None),
        ("remind me about the daf and the parasha", None),  # two categories: must ask
        ("remind me to call my mother", None),
    ],
)
def test_reminder_categories(text: str, cat: str | None) -> None:
    c = fp.parse_command(text)
    assert c is not None and c.kind is Kind.REMIND_ADD and c.arg == cat


def test_reminder_stop_list_and_bookmark_plan_prep_parsing() -> None:
    assert fp.parse_command("stop reminders") == Command(Kind.REMIND_STOP)
    assert fp.parse_command("stop reminders about the daf") == Command(
        Kind.REMIND_STOP, arg="daf_yomi"
    )
    assert fp.parse_command("my reminders") == Command(Kind.REMIND_LIST)
    assert fp.parse_command("bookmark this") == Command(Kind.BOOKMARK_ADD)
    assert fp.parse_command("my bookmarks") == Command(Kind.BOOKMARK_LIST)
    assert fp.parse_command("remove bookmark bk-abc123") == Command(
        Kind.BOOKMARK_REMOVE, arg="bk-abc123"
    )
    assert fp.parse_command("start a daf yomi plan") == Command(Kind.PLAN_START, arg="daf")
    assert fp.parse_command("start a parsha plan") == Command(Kind.PLAN_START, arg="parasha")
    assert fp.parse_command("start a plan") == Command(Kind.PLAN_START, arg=None)
    assert fp.parse_command("done") == Command(Kind.PLAN_DONE, arg="bare")
    assert fp.parse_command("I learned today") == Command(Kind.PLAN_DONE)
    assert fp.parse_command("prep my question") == Command(Kind.PREP)
    assert fp.parse_command("question prep") == Command(Kind.PREP)
    assert fp.parse_command("prepare this question for my rabbi") is None  # the existing command


@pytest.mark.parametrize(
    ("text", "topic", "when"),
    [
        ("and tomorrow?", None, When(offset=1)),
        ("what about next week?", None, When(offset=7)),
        ("and the daf?", Kind.DAF, None),
        ("how about zmanim for friday", Kind.ZMANIM, When(weekday=4)),
        ("tomorrow?", None, When(offset=1)),
    ],
)
def test_followup_parsing(text: str, topic: Kind | None, when: When | None) -> None:
    c = fp.parse_command(text)
    assert c == Command(Kind.FOLLOWUP, when=when, topic=topic)


def test_followup_does_not_swallow_ordinary_questions() -> None:
    assert fp.parse_command("and what about my mother in law who visits tomorrow") is None
    assert fp.parse_command("what about eating chicken") is None


def test_split_pieces_rules() -> None:
    assert fp.split_pieces("I just ate milk and meat") == ["I just ate milk and meat"]
    assert fp.split_pieces("what is the parasha and the daf?") == [
        "what is the parasha",
        "the daf?",
    ]
    assert len(fp.split_pieces("parasha, daf, and the date")) == 3
    assert fp.split_pieces("what is the parasha? what is the daf?") == [
        "what is the parasha?",
        "what is the daf?",
    ]
    assert fp.split_pieces("can I eat meat? I just had milk.") == [
        "can I eat meat?",
        "I just had milk.",
    ]


def test_ordinals() -> None:
    assert fp.ordinal("2") == 1
    assert fp.ordinal("the first one") == 0
    assert fp.ordinal("number 3") == 2
    assert fp.ordinal("banana") is None


# ============================================================================== daily + queries ====


def test_parasha_matches_hebcal_and_names_the_calendar(w: DemoWorld) -> None:
    r = say(w, "parasha")
    exp = parasha_of_week(TODAY, israel=False)
    assert exp.name is not None and exp.name in r
    assert exp.shabbat.isoformat() in r
    assert "not teaching and not a ruling" in r
    assert "same in Israel and the diaspora" in r  # no location: both calendars agree here


def test_daf_matches_hebcal(w: DemoWorld) -> None:
    r = say(w, "daf yomi")
    dy = daf_yomi(TODAY)
    assert str(dy) in r and f"Cycle {dy.cycle}" in r and f"day {dy.day_in_cycle}" in r
    assert "pointer to the page only" in r


def test_daily_learning_combines_pointers(w: DemoWorld) -> None:
    r = say(w, "today's learning")
    assert str(daf_yomi(TODAY)) in r and "Vayigash" in r
    assert str(HebrewDate.from_gregorian(TODAY)) in r
    assert "pointers only" in r and "UTC date" in r


def test_date_reply_has_hebrew_date_and_nightfall_caveat(w: DemoWorld) -> None:
    r = say(w, "date")
    assert str(HebrewDate.from_gregorian(TODAY)) in r
    assert "begins at nightfall" in r and "UTC date" in r and "Wednesday" in r


def test_local_date_comes_from_location_not_utc(w: DemoWorld) -> None:
    late = datetime(2026, 12, 16, 23, 30, tzinfo=UTC)  # already Dec 17 in Sydney
    w.handler._features._clock = lambda: late  # type: ignore[union-attr]
    assert "2026-12-16" in say(w, "date")
    set_place(w, "Sydney")
    r = say(w, "date")
    assert "2026-12-17" in r and "Sydney local date" in r


def test_explicit_date_and_weekday_queries(w: DemoWorld) -> None:
    r = say(w, "daf on 2026-12-25")
    assert str(daf_yomi(date(2026, 12, 25))) in r
    r2 = say(w, "daf friday")
    assert str(daf_yomi(date(2026, 12, 18))) in r2


def test_dates_outside_supported_range_fail_closed(w: DemoWorld) -> None:
    assert "won't guess" in say(w, "daf for 1900-01-01")
    assert "won't guess" in say(w, "parasha 2300-01-01")
    assert "won't guess" in say(w, "daf 2026-02-31")


def test_israel_and_diaspora_difference_is_shown_then_resolved_by_location(w: DemoWorld) -> None:
    d = date(2027, 6, 12)  # diaspora: festival reading; Israel: Nasso
    assert parasha_of_week(d, israel=False).is_holiday_shabbat
    r = say(w, f"parasha on {d.isoformat()}")
    assert "read differently" in r and "Diaspora: festival reading" in r and "Israel: Nasso" in r
    set_place(w, "Jerusalem")
    r2 = say(w, f"parasha on {d.isoformat()}")
    assert "Nasso" in r2 and "Israel calendar" in r2


def test_holiday_next_date_matches_hebcal(w: DemoWorld) -> None:
    r = say(w, "when is purim")
    occ = next(
        o
        for o in holidays_between(TODAY, TODAY + timedelta(days=400), israel=False)
        if o.holiday is Holiday.PURIM
    )
    assert occ.day.isoformat() in r and str(occ.hebrew_date) in r
    assert "evening before" in r


def test_holiday_in_progress_says_so(w: DemoWorld) -> None:
    w.handler._features._clock = lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC)  # type: ignore[union-attr]
    r = say(w, "is it chanukah")
    assert "Today (2026-12-10) is Chanukah, day 6" in r


def test_holiday_that_differs_by_calendar_shows_both(w: DemoWorld) -> None:
    r = say(w, "when is simchat torah")
    assert "differently in Israel and in the diaspora" in r
    assert "Diaspora:" in r and "Israel:" in r
    set_place(w, "Jerusalem")
    assert "differently" not in say(w, "when is simchat torah")


def test_upcoming_lists_the_next_fast(w: DemoWorld) -> None:
    r = say(w, "upcoming holidays")
    assert "2026-12-20" in r and "Asara B'Tevet" in r and "next 30 days" in r


def test_unknown_holiday_phrase_lists_what_is_tracked(w: DemoWorld) -> None:
    # parse_command gives HOLIDAY with no arg only via the router; exercise the reply directly
    ft = w.handler._features
    assert ft is not None
    s = w.sessions.get(ctx(w))
    reply = ft._holiday(ctx(w), s, Command(Kind.HOLIDAY), True)
    assert reply.template == "feat.holiday_unknown"


def test_practical_questions_are_never_answered_from_the_calendar(w: DemoWorld) -> None:
    for q in (
        "can I drive on shabbat before candle lighting?",
        "what does daf 2 of berachot say?",
        "is it permitted to cook after sunset?",
    ):
        r = say(w, q)
        assert "Zmanim" not in r and "Daf Yomi (Bavli)" not in r and "Convention" not in r
        assert "I won't guess" in r or "real situation" in r  # abstain, or the intent question


# ===================================================================================== zmanim ====


def test_zmanim_without_location_asks_and_never_guesses(w: DemoWorld) -> None:
    r = say(w, "zmanim")
    assert "I never guess it" in r and "location Jerusalem" in r
    assert not re.search(r"\b\d\d:\d\d\b", r)
    assert w.sessions.peek(ctx(w)) is not None
    assert "loc" not in w.sessions.peek(ctx(w)).feat  # type: ignore[union-attr]


def test_zmanim_without_convention_asks_and_lists_every_preset(w: DemoWorld) -> None:
    set_place(w)
    r = say(w, "zmanim")
    for p in fd.CONVENTIONS:
        assert p.name in r
    assert "won't choose one for you" in r and "not rulings" in r
    assert not re.search(r"\b\d\d:\d\d\b", r)


def test_location_then_convention_then_zmanim_flow_and_convention_is_named(w: DemoWorld) -> None:
    assert "I never guess it" in say(w, "zmanim")
    assert "won't choose one for you" in say(w, "location Jerusalem")  # resumes: now the convention
    r = say(w, "1")
    assert "Zmanim for Jerusalem on Wed 2026-12-16" in r
    assert "Convention used: gra-85-cl18" in r
    assert "candle lighting = 18 minutes before sunset" in r  # parameters spelled out
    assert "This is not a ruling" in r


@pytest.mark.parametrize(
    "follow", ["zmanim", "zmanim tomorrow", "and tomorrow?", "candle lighting"]
)
def test_every_zmanim_reply_names_the_convention(w: DemoWorld, follow: str) -> None:
    set_place(w)
    set_conv(w, "mga-72-cl18")
    say(w, "zmanim")
    r = say(w, follow)
    assert "Convention used: mga-72-cl18" in r


def test_zmanim_values_follow_the_chosen_convention(w: DemoWorld) -> None:
    set_place(w, "Jerusalem")
    set_conv(w, "gra-85-cl18")
    a = say(w, "zmanim")
    set_conv(w, "gra-72-cl18")
    b = say(w, "zmanim")

    def line(text: str, label: str) -> str:
        return next(ln for ln in text.split("\n") if ln.startswith(label))

    assert line(a, "Nightfall") != line(b, "Nightfall")  # 8.5 deg vs 72 minutes
    assert line(a, "Sunrise") == line(b, "Sunrise")  # not convention dependent here


def test_zmanim_times_equal_hebcal_with_stricter_rounding(w: DemoWorld) -> None:
    set_place(w, "Jerusalem")
    set_conv(w, "gra-85-cl18")
    r = say(w, "zmanim")
    city = fd.city_by_id("jerusalem")
    assert city is not None
    from myrabbi.hebcal.zmanim import Location

    loc = Location(city.latitude, city.longitude, city.tzid)
    conv = fd.CONVENTIONS[0].convention

    def shown(label: str) -> str:
        return next(ln for ln in r.split("\n") if ln.startswith(label)).split(": ")[1]

    def exact(z: Zman) -> ZmanTime:
        res = compute_zman(z, loc, TODAY, conv)
        assert isinstance(res, ZmanTime)
        return res

    sunset = exact(Zman.SUNSET).local
    shma = exact(Zman.SOF_ZMAN_SHMA).local
    dawn = exact(Zman.ALOT_HASHACHAR).local
    assert shown("Sunset") == sunset.strftime("%H:%M")  # deadline: floored
    assert shown("Latest Shema") == shma.strftime("%H:%M")  # deadline: floored
    up = (dawn.replace(second=0, microsecond=0) + timedelta(minutes=1)).strftime("%H:%M")
    assert shown("Alot") == (up if dawn.second or dawn.microsecond else dawn.strftime("%H:%M"))


def test_rounding_directions() -> None:
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Asia/Jerusalem")
    utc = datetime(2026, 12, 16, 10, 0, 40, tzinfo=UTC)
    zt = ZmanTime("x", utc, utc.astimezone(tz))
    fmt = FeatureRouter._fmt
    assert fmt(zt, "down") == "12:00"
    assert fmt(zt, "up") == "12:01"
    assert fmt(zt, "near") == "12:01"
    exact = ZmanTime("x", utc.replace(second=0), utc.replace(second=0).astimezone(tz))
    assert fmt(exact, "up") == "12:00" and fmt(exact, "down") == "12:00"


def test_candle_lighting_only_on_erev_shabbat_or_yom_tov(w: DemoWorld) -> None:
    set_place(w)
    set_conv(w)
    assert "Candle lighting" not in say(w, "zmanim")  # Wednesday
    fri = say(w, "zmanim friday")
    assert "Zmanim for Jerusalem on Fri 2026-12-18" in fri and "Candle lighting:" in fri


def test_unavailable_zmanim_are_reported_not_invented(w: DemoWorld) -> None:
    set_place(w, "Anchorage")
    set_conv(w)
    r = say(w, "zmanim on 2026-06-21")
    assert "unavailable (" in r and "Convention used: gra-85-cl18" in r


def test_unknown_city_is_not_guessed(w: DemoWorld) -> None:
    r = say(w, "location Atlantis")
    assert "I don't know that place" in r and "Jerusalem" in r
    assert "loc" not in w.sessions.peek(ctx(w)).feat  # type: ignore[union-attr]
    assert "I never guess it" in say(w, "zmanim")


def test_wrong_answers_to_the_location_question_retry_once_then_cancel(w: DemoWorld) -> None:
    say(w, "zmanim")
    assert "I don't know that place" in say(w, "somewhere nice")
    assert "cancelled" in say(w, "still not a place")
    assert w.sessions.peek(ctx(w)).awaiting is None  # type: ignore[union-attr]


def test_cancel_clears_the_pending_zmanim_so_a_later_location_does_not_resume_it(
    w: DemoWorld,
) -> None:
    say(w, "zmanim")
    assert "cancelled" in say(w, "cancel")
    r = say(w, "location Jerusalem")
    assert "Location set to Jerusalem" in r and "Zmanim for" not in r


def test_other_command_while_waiting_for_location_is_just_handled(w: DemoWorld) -> None:
    say(w, "zmanim")
    assert "Daf Yomi (Bavli)" in say(w, "daf yomi")
    assert w.sessions.peek(ctx(w)).awaiting is None  # type: ignore[union-attr]


def test_convention_by_number_name_and_unknown(w: DemoWorld) -> None:
    set_place(w)
    say(w, "zmanim")
    assert "Convention used: gra-85-cl40" in say(w, "gra-85-cl40")
    assert "I don't have a convention by that name" in say(w, "convention nonsense")
    assert "Convention set to mga-72-cl18" in say(w, "4")
    assert "Convention used: mga-72-cl18" in say(w, "zmanim")


def test_coordinates_work_for_the_session_but_are_never_stored(w: DemoWorld) -> None:
    grant(w)
    r = say(w, "location 40.71 -74.00 America/New_York")
    assert "this chat only" in r and "never saved" in r
    set_conv(w)
    assert "Zmanim for 40.71, -74.00 (America/New_York)" in say(w, "zmanim")
    assert "feat.loc" not in feat_rows(w)
    assert not any("40.71" in v for _u, _k, v in rows(w))


def test_city_is_stored_only_with_consent_and_only_as_a_city_id(w: DemoWorld) -> None:
    assert "this chat only" in say(w, "location London")
    assert feat_rows(w) == {}
    grant(w)
    assert "saved privately" in say(w, "location London")
    assert feat_rows(w)["feat.loc"] == '{"city":"london"}'


def test_unsaved_location_dies_with_the_session(w: DemoWorld) -> None:
    set_place(w)
    w.sessions.drop(ctx(w))
    assert "I never guess it" in say(w, "zmanim")


def test_forget_my_location_removes_session_and_stored_value(w: DemoWorld) -> None:
    grant(w)
    set_place(w)
    assert "feat.loc" in feat_rows(w)
    assert "forgot your location" in say(w, "forget my location")
    assert "feat.loc" not in feat_rows(w)
    assert "I never guess it" in say(w, "zmanim")


def test_profile_relevant_location_is_used_when_it_names_a_known_city(w: DemoWorld) -> None:
    grant(w)
    w.profiles.save(ctx(w), Profile(relevant_location=Declared(value="Jerusalem")))
    set_conv(w)
    assert "Zmanim for Jerusalem" in say(w, "zmanim")
    w.profiles.save(ctx(w), Profile(version=2, relevant_location=Declared(value="somewhere vague")))
    w.sessions.drop(ctx(w))
    set_conv(w)
    assert "I never guess it" in say(w, "zmanim")


def test_settings_say_where_things_are_kept(w: DemoWorld) -> None:
    set_place(w)
    r = say(w, "my settings")
    assert "Location: Jerusalem (this chat only)" in r and "Convention: not chosen" in r
    assert "Storage consent: not given" in r


# ================================================================================== follow-ups ====


def test_followup_reuses_the_last_topic_and_day(w: DemoWorld) -> None:
    say(w, "daf yomi")
    r = say(w, "and tomorrow?")
    assert str(daf_yomi(TODAY + timedelta(days=1))) in r
    r2 = say(w, "and the parasha?")  # topic switch keeps the last day
    assert parasha_of_week(TODAY + timedelta(days=1), israel=False).name in r2  # type: ignore[operator]
    r3 = say(w, "what about next week?")
    assert parasha_of_week(TODAY + timedelta(days=7), israel=False).name in r3  # type: ignore[operator]


def test_followup_for_zmanim_keeps_location_and_convention(w: DemoWorld) -> None:
    set_place(w)
    set_conv(w)
    say(w, "zmanim")
    r = say(w, "and tomorrow?")
    assert "Thu 2026-12-17" in r and "Convention used: gra-85-cl18" in r


def test_followup_without_context_is_refused_not_guessed(w: DemoWorld) -> None:
    assert "not sure what you are following up on" in say(w, "and tomorrow?")


def test_a_normal_question_clears_the_followup_context(w: DemoWorld) -> None:
    say(w, "daf yomi")
    say(w, PRACTICAL_Q + "?")
    assert "not sure what you are following up on" in say(w, "and tomorrow?")


def test_followup_topic_is_an_opaque_id_not_text(w: DemoWorld) -> None:
    say(w, "daf yomi tomorrow please thank you")
    f = w.sessions.peek(ctx(w)).feat  # type: ignore[union-attr]
    assert f["topic"] == "daf" and f["day"] == "2026-12-17"
    assert "please" not in repr(f) and "thank" not in repr(f)


def test_holiday_followup_with_a_day_does_not_pretend(w: DemoWorld) -> None:
    say(w, "when is purim")
    assert "not sure what you are following up on" in say(w, "and tomorrow?")


# ============================================================================== multi-question ====


def test_two_calendar_questions_are_answered_in_one_reply(w: DemoWorld) -> None:
    r = say(w, "what is the parasha and the daf?")
    assert "I found 2 separate questions" in r
    assert "1) Torah portion" in r and "2) Daf Yomi" in r and str(daf_yomi(TODAY)) in r
    assert r.count("not teaching and not a ruling") == 1  # one shared disclaimer


def test_three_calendar_questions_with_commas(w: DemoWorld) -> None:
    r = say(w, "parasha, daf, and the date")
    assert "I found 3 separate questions" in r and "3) " in r and "Hebrew calendar" in r


def test_mixed_message_answers_the_calendar_part_and_offers_the_rest(w: DemoWorld) -> None:
    r = say(w, f"what is the daf? {PRACTICAL_Q}?")
    assert "1) Daf Yomi" in r and "2) I can't answer that one here" in r
    out = say(w, "next")  # the offered question goes through the normal (abstaining) path
    assert "I won't guess" in out


def test_zmanim_inside_a_multi_message_is_a_pointer_not_times(w: DemoWorld) -> None:
    r = say(w, "what is the daf and the zmanim?")
    assert "ask 'zmanim' on its own" in r
    assert not re.search(r"\b\d\d:\d\d\b", r)


def test_two_practical_questions_ask_which_first(w: DemoWorld) -> None:
    r = say(w, f"{PRACTICAL_Q}? can i open a synthetic gadget?")
    assert "I see 2 separate questions" in r and "1) " in r and "2) " in r
    assert "I won't guess" in say(w, "2")  # picked one; handled as a single question
    assert "I won't guess" in say(w, "next")  # the other one


def test_which_first_bad_answer_retries_once_then_cancels(w: DemoWorld) -> None:
    say(w, f"{PRACTICAL_Q}? can i open a synthetic gadget?")
    assert "Please reply with the number" in say(w, "banana")
    assert "cancelled" in say(w, "banana")


def test_single_question_with_conjunction_is_not_split(w: DemoWorld) -> None:
    r = say(w, "is it permitted to use milk and meat together today?")
    assert "separate questions" not in r


def test_too_many_questions_are_refused_politely(w: DemoWorld) -> None:
    r = say(w, " ".join(f"is synthetic thing number {i} permitted today?" for i in range(8)))
    assert "more than 6 questions" in r
    r2 = say(w, "parasha, daf, date, zmanim, upcoming holidays, daily learning")
    assert "more than 4 questions" in r2


def test_multi_pieces_that_cannot_be_computed_fail_closed_per_piece(w: DemoWorld) -> None:
    r = say(w, "daf on 1900-01-01 and parasha")
    assert "1) I couldn't work that out reliably" in r and "2) Torah portion" in r


# ================================================================================== reminders ====


def test_reminders_require_storage_consent_first(w: DemoWorld) -> None:
    r = say(w, "remind me about the daf")
    assert "I need your OK to store details" in r
    assert feat_rows(w) == {}


def test_reminder_opt_in_flow_with_explicit_yes(w: DemoWorld) -> None:
    grant(w)
    assert "I never guess it" in say(w, "remind me about the daf")  # needs a time zone
    r = say(w, "location new york")
    assert (
        "Reminders are strictly opt-in" in r and "America/New_York" in r and "At most 1 a day" in r
    )
    assert feat_rows(w).get("feat.remind") is None  # nothing stored before the YES
    r2 = say(w, "yes")
    assert "Opted in to Daf Yomi reminders" in r2 and "plan only" in r2
    assert feat_rows(w)["feat.remind"] == '{"cats":["daf_yomi"]}'


def test_reminder_anything_but_yes_cancels_and_stores_nothing(w: DemoWorld) -> None:
    grant(w)
    set_place(w)
    for no in ("no", "maybe", "later"):
        say(w, "remind me about the parasha")
        assert "no reminders were set up" in say(w, no)
    assert "feat.remind" not in feat_rows(w)


def test_reminder_without_a_category_asks_which(w: DemoWorld) -> None:
    grant(w)
    assert "Which reminders would you like" in say(w, "remind me")
    assert "Which reminders would you like" in say(w, "remind me to call my mother")
    assert feat_rows(w) == {}


def test_candle_lighting_reminder_needs_a_convention_first(w: DemoWorld) -> None:
    grant(w)
    set_place(w)
    assert "won't choose one for you" in say(w, "remind me about candle lighting")
    r = say(w, "1")  # picks the convention, then resumes the opt-in question
    assert "Opt in to candle-lighting reminders?" in r
    assert "Opted in to candle-lighting" in say(w, "yes")


def test_zero_cost_budget_gate_blocks_planning(w: DemoWorld) -> None:
    ft = w.handler._features
    assert ft is not None
    ft._budget = deny_all_budget
    grant(w)
    set_place(w)
    say(w, "remind me about the daf")
    r = say(w, "yes")
    assert "no verified zero-cost sending channel" in r and "nothing is planned or sent" in r
    assert feat_rows(w)["feat.remind"] == '{"cats":["daf_yomi"]}'  # the opt-in itself is kept


def test_reminder_plan_is_opaque_and_budget_limited(w: DemoWorld) -> None:
    ft = w.handler._features
    assert ft is not None
    grant(w)
    set_place(w, "New York")
    say(w, "remind me about the daf")
    r = say(w, "yes")
    n = int(re.search(r"has (\d+) reminder", r).group(1))  # type: ignore[union-attr]
    assert 1 <= n <= 14  # daily cap 1 over a 14-day window, none on Shabbat/Yom Tov
    plan = ft._reminder_plan(ctx(w), w.sessions.get(ctx(w)), ft._store.reminders(ctx(w)))
    assert plan is not None and plan.user_ref == ctx(w).user_id and plan.daily_cap == 1
    assert A not in repr(plan) and "5550000001" not in repr(plan)


def test_reminders_never_send_anything(w: DemoWorld) -> None:
    grant(w)
    set_place(w)
    before = len(w.transport.outbox)
    say(w, "remind me about the daf")
    say(w, "yes")
    # exactly one outbound message per inbound turn (the conversation reply), nothing proactive
    assert len(w.transport.outbox) - before == 2


def test_stop_list_and_selective_stop(w: DemoWorld) -> None:
    grant(w)
    set_place(w)
    set_conv(w)
    for cat in ("the daf", "the parasha"):
        say(w, f"remind me about {cat}")
        say(w, "yes")
    r = say(w, "my reminders")
    assert "Daf Yomi" in r and "parasha" in r
    assert "Daf Yomi reminders are off" in say(w, "stop reminders about the daf")
    assert "Daf Yomi" not in say(w, "my reminders")
    assert "All reminders are off" in say(w, "stop reminders")
    assert "no reminders on" in say(w, "my reminders")
    assert "feat.remind" not in feat_rows(w)


def test_stop_reminders_works_without_consent_and_when_there_are_none(w: DemoWorld) -> None:
    assert "no reminders on" in say(w, "stop reminders")


# =================================================================================== bookmarks ====


def test_bookmark_needs_something_to_save_then_consent(w: DemoWorld) -> None:
    assert "nothing to bookmark yet" in say(w, "bookmark this")
    say(w, "parasha")
    assert "I need your OK to store details" in say(w, "bookmark this")
    assert feat_rows(w) == {}


def test_bookmark_roundtrip_and_idempotence(w: DemoWorld) -> None:
    grant(w)
    say(w, "daf yomi")
    r = say(w, "bookmark this")
    bid = re.search(r"bk-[0-9a-f]{6}", r).group(0)  # type: ignore[union-attr]
    assert f"Daf Yomi - {daf_yomi(TODAY)}" in r
    assert "already saved" in say(w, "bookmark")
    lst = say(w, "my bookmarks")
    assert bid in lst and str(daf_yomi(TODAY)) in lst
    assert f"Removed bookmark {bid}" in say(w, f"remove bookmark {bid}")
    assert "no bookmarks" in say(w, "my bookmarks")


def test_daily_learning_bookmarks_both_pointers(w: DemoWorld) -> None:
    grant(w)
    say(w, "today's learning")
    r = say(w, "bookmark this")
    assert "Saved 2 bookmark(s)" in r and "Parasha - Vayigash" in r and "Daf Yomi - " in r


def test_bookmark_of_a_researched_source_uses_the_ref_only(w: DemoWorld) -> None:
    grant(w)
    say(w, "show me the torah passages on synthetic widgets")
    r = say(w, "bookmark this")
    assert "Source - Synthetic" in r
    stored = feat_rows(w)["feat.bookmarks"]
    assert '"kind":"ref"' in stored and "widgets" not in stored  # the ref, not the question


def test_bookmarks_are_private_per_user(w: DemoWorld) -> None:
    grant(w)
    grant(w, B)
    say(w, "daf yomi")
    bid = re.search(r"bk-[0-9a-f]{6}", say(w, "bookmark")).group(0)  # type: ignore[union-attr]
    assert "no bookmarks" in say(w, "my bookmarks", B)
    assert "no bookmark with that id" in say(w, f"remove bookmark {bid}", B)
    assert bid in say(w, "my bookmarks")  # still there for A


def test_bookmark_ids_are_opaque_and_unknown_ids_are_refused(w: DemoWorld) -> None:
    grant(w)
    assert "no bookmark with that id" in say(w, "remove bookmark bk-000000")
    assert "Removed" not in say(w, "remove bookmark ../../etc")  # not even parsed as an id
    assert "no bookmark with that id" in say(w, "remove bookmark")


def test_bookmark_cap(w: DemoWorld) -> None:
    ft = w.handler._features
    assert ft is not None
    grant(w)
    for i in range(MAX_BOOKMARKS):
        assert ft._store.add_bookmark(ctx(w), "ref", f"Synthetic Ref {i}") is not None
    say(w, "daf yomi")
    assert f"maximum of {MAX_BOOKMARKS} bookmarks" in say(w, "bookmark this")


def test_corrupt_stored_data_is_ignored_fail_closed(w: DemoWorld) -> None:
    grant(w)
    uid = ctx(w)
    w.handler._data.put(uid, "feat.bookmarks", "{not json")
    w.handler._data.put(uid, "feat.plan", '{"id":"sp-zzzzzz","kind":"daf","start":"x"}')
    w.handler._data.put(uid, "feat.loc", '{"city":"atlantis"}')
    w.handler._data.put(uid, "feat.conv", '{"name":"made-up"}')
    assert "no bookmarks" in say(w, "my bookmarks")
    assert "no study plan" in say(w, "my plan")
    assert "I never guess it" in say(w, "zmanim")


# ===================================================================================== plans ====


def test_study_plan_lifecycle(w: DemoWorld) -> None:
    grant(w)
    r = say(w, "start a daf yomi plan")
    pid = re.search(r"sp-[0-9a-f]{6}", r).group(0)  # type: ignore[union-attr]
    assert "from 2026-12-16" in r
    assert str(daf_yomi(TODAY)) in say(w, "plan today")
    assert "Days marked done so far: 1" in say(w, "done")
    assert "already marked" in say(w, "done")
    st = say(w, "my plan")
    assert pid in st and "Days marked done: 1" in st and "Last marked: 2026-12-16" in st
    assert "already have study plan" in say(w, "start a parasha plan")
    assert "is deleted" in say(w, "stop plan")
    assert "no study plan" in say(w, "my plan")


def test_plan_needs_consent_and_a_kind(w: DemoWorld) -> None:
    assert "Which plan" in say(w, "start a plan")
    assert "I need your OK to store details" in say(w, "start a daf yomi plan")
    assert feat_rows(w) == {}


def test_parasha_plan_points_at_this_weeks_portion(w: DemoWorld) -> None:
    grant(w)
    say(w, "start a parasha plan")
    assert "Vayigash" in say(w, "plan today")


def test_bare_done_without_a_plan_is_not_ours(w: DemoWorld) -> None:
    r = say(w, "done")
    assert "study plan" not in r  # falls through to the normal pipeline (which abstains)


def test_plan_is_private_per_user(w: DemoWorld) -> None:
    grant(w)
    say(w, "start a daf yomi plan")
    assert "no study plan" in say(w, "my plan", B)


def test_plan_id_is_opaque_and_stored_record_holds_no_text(w: DemoWorld) -> None:
    grant(w)
    say(w, "start a daf yomi plan")
    stored = feat_rows(w)["feat.plan"]
    assert re.fullmatch(
        r'\{"done":\[\],"id":"sp-[0-9a-f]{6}","kind":"daf","start":"2026-12-16"\}', stored
    )


# ====================================================================================== prep ====


def test_prep_without_a_question_asks_for_one(w: DemoWorld) -> None:
    assert "Send me the question first" in say(w, "prep my question")


def test_prep_asks_missing_circumstances_with_the_existing_clarify_prompts(w: DemoWorld) -> None:
    say(w, "I just ate chicken, can I have milk now?")
    say(w, "cancel")
    r = say(w, "prep my question")
    assert r == clarify_prompt("meat-eaten-recently")
    r2 = say(w, "yes")
    assert "meat-eaten-recently: yes" in r2 and "I make no ruling on this" in r2
    assert "Summary you can send to your rabbi" in say(w, "prepare this question for my rabbi")


def test_prep_records_unsure_without_guessing(w: DemoWorld) -> None:
    say(w, "I just ate chicken, can I have milk now?")
    say(w, "cancel")
    say(w, "prep my question")
    r = say(w, "not sure")
    assert "meat-eaten-recently: user unsure" in r and "need a rabbi's judgment" in r


def test_prep_with_no_identified_topic_says_so(w: DemoWorld) -> None:
    say(w, "is it permitted to open a synthetic gadget?")
    say(w, "learning")
    r = say(w, "prep my question")
    assert "No specific details were needed" in r


def clarify_prompt(key: str) -> str:
    from myrabbi.conversation import clarify

    return next(n.prompt for n in clarify.DRAFT_NEEDS if n.key == key)


# ====================================================================== help / safety / privacy ====


def test_help_is_honest_and_lists_the_features(w: DemoWorld) -> None:
    r = say(w, "what can you do")
    assert "I am not a rabbi" in r and "personal psak" in r and "don't give rulings" in r
    assert "emergency" in r.lower() and "local emergency number" in r
    for word in ("parasha", "daf yomi", "zmanim", "remind me", "bookmark", "start a daf yomi plan"):
        assert word in r
    assert say(w, "help") == r and say(w, "are you a rabbi?") == r


def test_emergency_still_comes_first(w: DemoWorld) -> None:
    say(w, "zmanim")  # now waiting for a location
    r = say(w, "my father is not breathing")
    assert "emergency" in r.lower() and "Zmanim" not in r


def test_nothing_stored_is_message_text(w: DemoWorld) -> None:
    grant(w)
    token = "zebraquartz"
    say(w, f"location Jerusalem {token}")  # unknown place: refused, nothing stored
    say(w, "location Jerusalem")
    say(w, f"convention gra-85-cl18 {token}")
    say(w, "convention gra-85-cl18")
    say(w, "daf yomi")
    say(w, f"bookmark this {token}")  # not an exact command: handled as a question, not stored
    say(w, "daf yomi")
    say(w, "bookmark this")
    say(w, f"start a daf yomi plan {token}")  # not an exact command: not handled, not stored
    say(w, "start a daf yomi plan")
    say(w, "remind me about the daf")
    say(w, "yes")
    stored = " ".join(v for _u, k, v in rows(w) if k.startswith("feat."))
    assert token not in stored and "Jerusalem" not in stored  # city ids, not text
    assert set(feat_rows(w)) == {
        "feat.loc",
        "feat.conv",
        "feat.bookmarks",
        "feat.plan",
        "feat.remind",
    }


def test_delete_my_information_erases_every_feature_row(w: DemoWorld) -> None:
    grant(w)
    set_place(w)
    set_conv(w)
    say(w, "daf yomi")
    say(w, "bookmark this")
    say(w, "start a daf yomi plan")
    say(w, "remind me about the daf")
    say(w, "yes")
    assert len(feat_rows(w)) == 5
    say(w, "delete my information")
    assert "deleted" in say(w, "yes")
    assert feat_rows(w) == {}
    assert w.sessions.peek(ctx(w)) is None  # the in-memory session (location, topic) is gone


def test_withdraw_consent_erases_feature_rows_too(w: DemoWorld) -> None:
    grant(w)
    set_place(w)
    say(w, "daf yomi")
    say(w, "bookmark this")
    assert feat_rows(w)
    say(w, "withdraw consent")
    assert feat_rows(w) == {}
    say(w, "daf yomi")
    assert "need your OK to store" in say(w, "bookmark this")


def test_other_users_data_is_untouched_by_erasure(w: DemoWorld) -> None:
    grant(w)
    grant(w, B)
    for who in (A, B):
        say(w, "daf yomi", who)
        say(w, "bookmark this", who)
    say(w, "delete my information", A)
    say(w, "yes", A)
    assert feat_rows(w, A) == {} and "feat.bookmarks" in feat_rows(w, B)


def test_session_state_is_per_user(w: DemoWorld) -> None:
    set_place(w, "Jerusalem", A)
    assert "I never guess it" in say(w, "zmanim", B)


def test_replies_contain_no_phone_number(w: DemoWorld) -> None:
    grant(w)
    out = " ".join(
        say(w, t)
        for t in ("parasha", "my settings", "location london", "remind me about the daf", "yes")
    )
    assert "5550000001" not in out


def test_naive_clock_fails_closed(w: DemoWorld) -> None:
    w.handler._features._clock = lambda: datetime(2026, 12, 16, 12, 0)  # type: ignore[union-attr]
    assert "won't guess" in say(w, "date")


# ===================================================================== typed-template guarantee ====

CASES = [
    "parasha",
    "daf yomi",
    "today's learning",
    "date",
    "when is chanukah",
    "when is simchat torah",
    "upcoming holidays",
    "zmanim",
    "location Jerusalem",
    "convention gra-72-cl18",
    "zmanim friday",
    "my settings",
    "remind me about the daf",
    "yes",
    "my reminders",
    "bookmark this",
    "my bookmarks",
    "start a daf yomi plan",
    "plan today",
    "done",
    "my plan",
    "what is the parasha and the daf?",
    "prep my question",
    "what can you do",
    "and tomorrow?",
    "stop reminders",
    "stop plan",
    "forget my location",
]


def test_every_feature_reply_is_a_typed_template_that_seals(w: DemoWorld) -> None:
    grant(w)
    c = ctx(w)
    seen: set[str] = set()
    for text in CASES:
        r = w.handler.handle(c, text)
        assert r is None or isinstance(r, DialogReply | Reroute), (text, r)
        assert not isinstance(r, Resubmit)
        if isinstance(r, DialogReply):
            assert r.template in TEMPLATES
            sealed = w.stack.authorizer.dialog(r, recipient=c.user_id)
            assert sealed.text == r.text and not has_authority_claim(sealed.text)
            seen.add(r.template)
    assert len(seen) >= 20


def _sample_params(tid: str) -> dict[str, object]:
    out: dict[str, object] = {}
    for name, kind in TEMPLATES[tid].slots.items():
        out[name] = {Slot.INT: 3, Slot.BLOCK: ("a", "b")}.get(kind, "x")
    return out


def test_all_feature_templates_render_and_make_no_authority_claim() -> None:
    feat = [t for t in TEMPLATES.values() if t.id.startswith("feat.")]
    assert len(feat) >= 55
    for t in feat:
        text = render(t.id, _sample_params(t.id))
        assert text.strip() and not has_authority_claim(text)
        assert t.category in (
            DialogCategory.CALENDAR,
            DialogCategory.ADMINISTRATIVE,
            DialogCategory.CLARIFYING,
        )
        assert not any(k is Slot.QUOTE or k is Slot.DATA for k in t.slots.values())
        assert len(text) < 3500


def test_calendar_category_cannot_smuggle_a_quotation_or_ruling_template() -> None:
    # the new category may carry deterministic calendar facts only: no quote slot anywhere in it
    for t in TEMPLATES.values():
        if t.category is DialogCategory.CALENDAR:
            assert Slot.QUOTE not in t.slots.values()
            assert "ruling" not in t.body.replace("not a ruling", "").replace(
                "not teaching and not a ruling", ""
            ).replace("not rulings", "")


def test_feature_modules_import_no_model_or_network_code() -> None:
    root = Path(__file__).parents[1] / "src" / "myrabbi" / "conversation"
    banned = {"requests", "httpx", "urllib", "socket", "openai", "anthropic", "aiohttp", "http"}
    for name in ("features.py", "feature_parse.py", "feature_data.py", "feature_store.py"):
        tree = ast.parse((root / name).read_text())
        for node in ast.walk(tree):
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module]
            for m in mods:
                assert m.split(".")[0] not in banned, (name, m)
                assert "myrabbi.models" not in m and "myrabbi.generation" not in m, (name, m)


def test_router_is_deterministic_for_a_fixed_clock(w: DemoWorld) -> None:
    a = say(w, "today's learning")
    w.sessions.drop(ctx(w))
    assert say(w, "today's learning") == a


def test_place_dataclass_hides_nothing_surprising() -> None:
    p = Place("X", 1.0, 2.0, "UTC", False)
    assert p.location().tzid == "UTC"


# ============================================================================= sample document ====


def test_sample_document_has_the_feature_section_flagged_synthetic() -> None:
    doc = (Path(__file__).parents[1] / "docs" / "SAMPLE_CONVERSATIONS.md").read_text()
    section = doc[doc.index("## Calendar, learning and conversation features") :]
    assert "SYNTHETIC" in section.split("###")[0]
    convos = re.findall(r"^### F\d+\. ", section, flags=re.M)
    assert len(convos) >= 10
    assert "2026-12-16 15:30 UTC" in section
    for needle in (
        "Convention used:",
        "I never guess it",
        "strictly opt-in",
        "separate questions",
        "my father is not breathing",
        "פרשת השבוע",
    ):
        assert needle in section
