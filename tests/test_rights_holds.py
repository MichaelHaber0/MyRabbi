"""Rights-hold rules (data/library/rights_holds.json): modern works labelled freely reusable.

Fixtures are edition METADATA only (titles/sources), never religious text.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from scripts.apply_rights_holds import compile_rules, first_match, load_rules

RULES = Path(__file__).resolve().parents[1] / "data" / "library" / "rights_holds.json"


def ed(work: str, title: str, source: str = "") -> Any:
    return SimpleNamespace(
        work_id=work, version_title=title, publisher_or_source=source, source_url=source
    )


@pytest.fixture(scope="module")
def compiled() -> Any:
    return compile_rules(load_rules(RULES))


@pytest.mark.parametrize(
    ("work", "title", "rule"),
    [
        ("Care of the Critically Ill", "Iggerot Moshe, New York, 1985", "iggerot-moshe-1985"),
        ("Gray Matter I", "Gray Matter, by Chaim Jachter. Teaneck, N.J, 2000-2012", "gray-matter"),
        (
            "Amudei Yerushalayim on Jerusalem Talmud Makkot",
            "Jerusalem, 1969-1970",
            "amudei-yerushalayim",
        ),
        (
            "Jerusalem Talmud Makkot",
            "The Jerusalem Talmud, edition by Heinrich W. Guggenheimer. Berlin, De Gruyter, 1999-2015",
            "guggenheimer-yerushalmi",
        ),
        (
            "Jerusalem Talmud Makkot",
            "The Jerusalem Talmud, translation and commentary by Heinrich W. Guggenheimer. Berlin, De Gruyter, 1999-2015",
            "guggenheimer-yerushalmi",
        ),
    ],
)
def test_modern_works_with_unevidenced_free_labels_are_held(
    compiled: Any, work: str, title: str, rule: str
) -> None:
    assert first_match(ed(work, title), compiled) == rule


@pytest.mark.parametrize(
    ("work", "title"),
    [
        ("Jerusalem Talmud Makkot", "Venice Edition, 1523"),
        ("Mishnah Berakhot", "Mishnah, ed. Romm, Vilna 1913"),
        ("Iggerot Moshe on Something", "Iggerot Moshe, New York, 1959"),  # different volume/year
        ("Shulchan Arukh, Orach Chayim", "Maginei Eretz: Shulchan Aruch, Lemberg, 1888"),
        (
            "Study Notes on Amudei Yerushalayim",
            "Jerusalem, 1969-1970",
        ),  # name does not start with it
    ],
)
def test_ordinary_editions_are_not_caught(compiled: Any, work: str, title: str) -> None:
    assert first_match(ed(work, title), compiled) is None


def test_existing_phase1_rules_still_present(compiled: Any) -> None:
    ids = {rid for rid, _, _ in compiled}
    assert {"torat-emet", "wikisource", "gerlitz-oraita", "mechon-mamre"} <= ids
