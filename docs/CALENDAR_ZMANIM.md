# Hebrew calendar, zmanim and reminder planning (`myrabbi.hebcal`)

Package: `src/myrabbi/hebcal/` (named `hebcal`, not `calendar`, to avoid shadowing the stdlib).
Standard library only (`zoneinfo` for time zones). Pure functions, no I/O, no network.
Status labels follow CLAUDE.md: IMPLEMENTED / TESTED / PROPOSED / BLOCKED, and UNVERIFIED where a
claim has not been checked against an authoritative source.

## 1. Modules and public API

| Module | Purpose | Main names |
|---|---|---|
| `hebdate` | Gregorian <-> Hebrew conversion, leap years, month lengths, molad and dechiyot | `HebrewDate`, `gregorian_to_hebrew`, `hebrew_to_gregorian`, `is_leap_year`, `days_in_month`, `days_in_year`, `new_year_rd`, `Molad`, `molad_tishrei` |
| `parasha` | Weekly Torah portion (diaspora and Israel, combined portions, holiday Shabbatot) | `reading_for_shabbat`, `parasha_of_week`, `Parasha`, `ShabbatReading` |
| `holidays` | Yom Tov, Chol HaMoed, fasts (with Shabbat shifts), Chanukah, Purim, Rosh Chodesh, Omer, special Shabbatot | `holidays_on`, `holidays_between`, `fast_date`, `is_yom_tov`, `is_erev_yom_tov`, `omer_count_for_hebrew_day`, `special_shabbat` |
| `dafyomi` | Daf Yomi Bavli (cycle 14 began 2020-01-05; Shekalim length change handled) | `daf_yomi`, `cycle_start`, `cycle_length` |
| `solar` | NOAA-style solar position and event solver | `event_minutes`, `transit_minutes`, `elevation_dip_degrees` |
| `zmanim` | Named zmanim functions, `Convention`, fast-day times | `Convention`, `Location`, `ZmanTime`, `Unavailable`, `compute_zman`, `fast_times`, one function per definition |
| `reminders` | Opt-in reminder planning (pure) | `ReminderPlan`, `plan_reminders`, `make_budget_hook`, `PlannedReminder` |
| `errors` | `HebCalError`, `ConventionRequired` (both derive from `FailClosedError`) | |

`israel` (Eretz Yisrael or diaspora calendar) is a required argument everywhere it matters; there is
no default.

## 2. Design rules

* **No silent convention.** Every disputed definition is a separate named function or enum member.
  `compute_zman` and `fast_times` require a `Convention` object whose fields have no defaults, and
  raise `ConventionRequired` when a needed field is `None`. The module never says which convention
  is halachically correct; it only computes what the named definition says.
* **"Three stars" has no built-in number.** `TzeitDefinition.THREE_STARS_AT_CALLER_DEGREES`
  requires the caller to pass the sun's depression in degrees (design choice: this project does not
  choose a depression angle for the caller).
* **Unavailable instead of a guess.** When a sun event does not occur (polar day/night, depression
  angle never reached, solver not converged) the result is `Unavailable(reason)`. Anything derived
  from an unavailable time is `Unavailable(DEPENDS_ON_UNAVAILABLE)`. Solar noon (transit) is still
  returned where the sun transits.
* **Time zones.** Results hold a UTC instant and a local `datetime` in the location's IANA zone
  (`zoneinfo`). Each requested civil date selects the solar day whose local date equals it, which
  also handles zones such as Pacific/Apia and Pacific/Kiritimati. The IANA database is whatever
  the host system provides.
* **Fast days.** Yom Kippur and Tisha B'Av begin at the sunset that precedes the observed day
  (horizon from the caller's `Convention`). Minor fasts begin at the caller's `alot` definition.
  All fasts end at the caller's `tzeit` definition. These are modelling definitions of "begin" and
  "end", not rulings. A postponed fast uses its observed date (for example 9 Av 5782 is Shabbat
  2022-08-06, observed Sunday 2022-08-07).
* **Elevation.** `ELEVATION_ADJUSTED` horizons use the geometric dip `acos(R/(R+h))`
  (R = 6371.0088 km, no refraction term) and require the caller to supply an elevation. Missing
  elevation raises `ConventionRequired`; negative elevation is treated as sea level.
* **Reminders.** `plan_reminders(plan, start, days, budget)` returns
  `(utc_time, category, template_id)` tuples and sends nothing. Properties: no opt-in means nothing;
  `budget` is required and anything other than a literal `True` (including an exception) means
  nothing is planned; per-category opt-in; quiet hours (shift to the window end on the same local
  date, otherwise drop); per-local-day cap (priority FAST_DAY > ZMANIM > HOLIDAY > PARASHA >
  DAF_YOMI > REVIEW); nothing planned on Shabbat or Yom Tov and no late reminders on an erev (a
  civil-date rule, with the candle-lighting reminder as the only exemption); DST via `zoneinfo`
  (`fold=0`: a nonexistent spring-forward time uses the pre-transition offset, an ambiguous autumn
  time uses the first occurrence). The plan holds an opaque `user_ref` only, and coordinates are
  excluded from `repr`.

## 3. Verification status

### VERIFIED (at development time, against an independent software implementation)

The reference was the public hebcal.com REST API (v1.37.0), an independent implementation, **not a
halachic authority**. Tests embed only small fixtures; the full comparisons were run once from
scratch scripts and are not part of the test suite (they need network access).

| Area | Comparison | Result |
|---|---|---|
| Hebrew date conversion | every civil day 1900-2100 (177,183 days) | 0 mismatches |
| Hebrew date conversion, held-out | 1751-1899 and 2101-2299 (268,762 days) | 0 mismatches |
| Rosh Hashana weekday / year length | independent molad + four-dechiyot implementation in the test file vs the closed form, years 1..6000 (and the weekday check to 13000) | identical |
| Weekly parasha | every Shabbat 1900-2100, diaspora and Israel (10,436 each) | 0 mismatches |
| Weekly parasha, held-out years | 1751-1899 and 2101-2299 (18,159 Shabbatot per region) | 0 mismatches |
| Holidays, fasts with shifts, Rosh Chodesh, Omer, special Shabbatot | 1900-2100, both regions | 0 mismatches |
| Daf Yomi | every day 1923-09-11 to 2100-12-31 (64,761 days) | 0 mismatches |
| Zmanim | 16 cities x 10 dates x 17 zmanim (including DST transition days) | worst difference about 32 s (hebcal rounds to the minute); polar cases agree (hebcal returns no time where this module returns `Unavailable`) |

Also TESTED without external data: the Hebrew calendar invariants (year-length set, 14 keviyot,
each portion read once and in order, Devarim on Shabbat Chazon, Nitzavim before Rosh Hashana),
the Daf Yomi bijection and Shekalim lengths, and zmanim against an independent USNO low-precision
solar position implementation with bisection on altitude over a latitude/longitude/date grid
(tolerance 2 minutes), plus physical invariants and DST behaviour (NY 2025-03-09 and 2025-11-02,
Asia/Jerusalem 2025-03-28 and 2025-10-26).

### UNVERIFIED or caveats

* **Not compared with official NOAA published values.** No NOAA table was available offline and none
  is quoted from memory. Agreement is with hebcal.com and with the independent Meeus/USNO-style
  implementation only.
* **The parasha combination table was derived from hebcal output** (years 5662-5859; each of the
  14 year types was fully deterministic in both regions). Agreement with hebcal for 1901-2099 is
  therefore not independent. The independent parts are the held-out years, the structural
  invariants and the internal self-check that slots equal units.
* Elevation-adjusted horizons are verified only analytically (the dip formula); the hebcal
  elevation option was not used for comparison.
* The fast-day begin/end model and all proportional-hour day models are definitions, not rulings.
  No halachic claim is made about any convention.
* **Mishnah Yomit is NOT IMPLEMENTED.** Modern Israeli observances (Yom HaShoah, Yom HaZikaron,
  Yom HaAtzmaut, Yom Yerushalayim) and Purim Meshulash are not included.
* Reminder defaults (08:00 local send time, 60-minute candle-lighting lead, 12:00 erev cutoff) are
  product choices. The erev rule uses civil dates and does not compute sunset.
* **Budget/pricing is UNVERIFIED.** The module ships no allow-list of free transports.
  `make_budget_hook` takes ids that a human has verified as zero-cost. Whether business-initiated
  WhatsApp messages cost money is not established here, so the plan is not wired to any sender.
* Time zone rules come from the host's tzdata; a stale tzdata yields stale offsets.

### Corrections made during development

* An early assumption that Tisha B'Av 5785 was postponed was wrong: 9 Av 5785 is Sunday 2025-08-03
  (Shabbat 2025-08-02 is 8 Av), so there is no shift. Postponed examples used in tests:
  9 Av 5782 observed 2022-08-07, 17 Tammuz 5782 observed 2022-07-17, Tzom Gedaliah 5785 observed
  2024-10-06, Ta'anit Esther 5784 on 2024-03-21.
* A claimed rule "Bamidbar is read on the Shabbat immediately before Shavuot" was wrong: when
  Shavuot falls on Monday or Wednesday, Nasso is read the Shabbat before Shavuot. The tests assert
  only that Bamidbar is read before Shavuot, on that Shabbat or the one before.

## 4. Running the tests

```
uv run pytest tests/test_hebcal_*.py -q
uv run ruff check src/myrabbi/hebcal tests/test_hebcal_*.py
uv run mypy
```

Test files: `test_hebcal_calendar.py`, `test_hebcal_parasha_holidays.py`, `test_hebcal_dafyomi.py`,
`test_hebcal_zmanim.py`, `test_hebcal_reminders.py`. Each documents which reference points it uses
and why.
