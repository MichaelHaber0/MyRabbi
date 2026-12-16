"""Generate UNAPPROVED review candidates (Phase 2: six everyday topics; Phase 3: 100+ prioritised).

Each candidate is a QUESTION plus retrieval suggestions. It contains NO answer and NO ruling.
Evidence entries hold only identifiers and a sha256 of the stored text (no source text is
republished). Anchor refs are an engineer's suggestions of where a topic is discussed; relevance is
UNVERIFIED and the reviewer decides. An anchor that is not found in the corpus is skipped and
reported, never invented. Editions on RIGHTS_HOLD are never used (the Retriever excludes them).

Outputs (all deterministic for a fixed corpus; safe to re-run):
* ``data/review/candidates/<id>.json``   one ``CandidatePackage`` per candidate (status UNAPPROVED)
* ``data/review/candidate_meta.json``    sidecar keyed by candidate id: priority tier, topic detail,
                                         why prioritised, circumstances the reviewer must specify,
                                         questions about areas of difference, suggested works,
                                         checklist, anchor verification status
* ``data/review/CANDIDATE_INDEX.md``     human-readable prioritised index

The corpus is opened strictly read-only (``mode=ro&immutable=1``): nothing here can write to it.

    uv run python scripts/make_candidates.py [--corpus var/corpus/library.db] [--out ...]
"""

# The spec tables below are prose data; wrapping every sentence to 100 columns would hurt review.
# ruff: noqa: E501

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from myrabbi.library.store import LibraryStore
from myrabbi.retrieval.engine import Hit, Retriever
from myrabbi.review.models import CandidateEvidence, CandidatePackage

# (candidate_id, topic, neutral question, retrieval query, anchor refs to look up)
# Phase 2 specs, kept as they were. Their Phase 3 metadata is in ``_OLD_META`` below.
SPECS: tuple[tuple[str, str, str, str, tuple[str, ...]], ...] = (
    (
        "prayer-obligation",
        "prayer",
        "What are the obligations regarding daily prayer?",
        "prayer obligation daily",
        ("Mishneh Torah, Prayer and the Priestly Blessing 1:1", "Mishnah Berakhot 4:1"),
    ),
    (
        "prayer-times",
        "prayer",
        "What are the times for the morning prayer?",
        "morning prayer time",
        ("Shulchan Arukh, Orach Chayim 89:1", "Mishnah Berakhot 1:2"),
    ),
    (
        "prayer-shema",
        "prayer",
        "What is the obligation to recite the Shema and when does it apply?",
        "recite Shema time",
        ("Mishnah Berakhot 1:1", "Mishneh Torah, Reading the Shema 1:1"),
    ),
    (
        "blessings-fruit",
        "blessings",
        "Which blessing is said before eating fruit?",
        "blessing before eating fruit",
        ("Mishnah Berakhot 6:1", "Shulchan Arukh, Orach Chayim 202:1"),
    ),
    (
        "blessings-general",
        "blessings",
        "What is the basis for saying blessings before and after enjoyment?",
        "blessing before enjoyment",
        ("Mishneh Torah, Blessings 1:1", "Mishnah Berakhot 6:1"),
    ),
    (
        "blessings-bread",
        "blessings",
        "What is the blessing over bread and what does it cover?",
        "blessing over bread",
        ("Mishnah Berakhot 6:1", "Shulchan Arukh, Orach Chayim 167:1"),
    ),
    (
        "shabbat-melachot",
        "shabbat",
        "What are the categories of work prohibited on Shabbat?",
        "forbidden work Sabbath categories",
        ("Mishnah Shabbat 7:2", "Mishneh Torah, Sabbath 1:1"),
    ),
    (
        "shabbat-candles",
        "shabbat",
        "What is the practice of lighting candles before Shabbat?",
        "Sabbath candles lighting",
        ("Shulchan Arukh, Orach Chayim 263:1", "Mishneh Torah, Sabbath 5:1"),
    ),
    (
        "shabbat-preparation",
        "shabbat",
        "What preparations are made on the eve of Shabbat?",
        "preparation eve of Sabbath",
        ("Shulchan Arukh, Orach Chayim 242:1", "Mishneh Torah, Sabbath 30:1"),
    ),
    (
        "holidays-yomtov-work",
        "holidays",
        "How does work on a festival differ from work on Shabbat?",
        "festival work permitted food preparation",
        ("Mishneh Torah, Rest on a Holiday 1:1", "Mishnah Beitzah 5:2"),
    ),
    (
        "holidays-seder",
        "holidays",
        "What are the main elements of the Passover seder?",
        "Passover eve seder matzah",
        ("Mishnah Pesachim 10:1", "Mishneh Torah, Leavened and Unleavened Bread 7:1"),
    ),
    (
        "holidays-new-year",
        "holidays",
        "What does the tradition say about the days of the year that mark a new year?",
        "new year four",
        ("Mishnah Rosh Hashanah 1:1",),
    ),
    (
        "kashrut-meat-milk",
        "kashrut",
        "What are the laws on mixing meat and milk?",
        "meat and milk",
        (
            "Mishnah Chullin 8:1",
            "Mishneh Torah, Forbidden Foods 9:1",
            "Shulchan Arukh, Yoreh De'ah 87:1",
        ),
    ),
    (
        "kashrut-waiting",
        "kashrut",
        "How long is waiting between meat and dairy?",
        "waiting between meat and milk",
        ("Shulchan Arukh, Yoreh De'ah 89:1",),
    ),
    (
        "kashrut-blood",
        "kashrut",
        "What is the prohibition on eating blood and how is meat treated?",
        "blood prohibited eating",
        ("Mishneh Torah, Forbidden Foods 6:1",),
    ),
    (
        "everyday-morning-hands",
        "everyday-practice",
        "What is the practice of washing hands in the morning?",
        "washing hands morning",
        ("Shulchan Arukh, Orach Chayim 4:1", "Mishneh Torah, Prayer and the Priestly Blessing 4:1"),
    ),
    (
        "everyday-rising",
        "everyday-practice",
        "How does the tradition describe the start of the day?",
        "rise in the morning",
        ("Shulchan Arukh, Orach Chayim 1:1",),
    ),
    (
        "everyday-eating-hands",
        "everyday-practice",
        "What is the practice of washing hands before a meal?",
        "washing hands before eating bread",
        ("Shulchan Arukh, Orach Chayim 158:1", "Mishnah Berakhot 8:2"),
    ),
)


# ---- Phase 3 metadata model ------------------------------------------------------------------

TIERS = ("P1", "P2", "P3")
TIER_MEANING = {
    "P1": "review first: everyday frequency, source layer compact, little expected dispute (ENGINEER OPINION, UNVERIFIED)",
    "P2": "next: common but with more variation between communities, or more circumstances to define",
    "P3": "later: less frequent, or heavier community variation, or a more specialised audience",
}

COMMON_CHECKLIST: tuple[str, ...] = (
    "Decide whether the question is well framed; narrow, split or reject it if it is not.",
    "Choose which retrieved sources (if any) your answer relies on; replace or add others. Read the stored text yourself.",
    "State the community, tradition and authorities the answer is for; no default is assumed.",
    "Define the required, excluded and exceptional circumstances (see the missing-circumstance list).",
    "Record whether the matter is disputed between communities; if so, write the dispute, not one answer.",
    "Write the answer wording yourself; quote sources word for word from the stored text.",
    "Confirm the answer is general and does not depend on a person's own situation; otherwise reject it and refer such cases to a rabbi directly.",
    "You may reject, request more research, or decline; a short note is enough and no reason is required.",
)

_RANKING_NOTE = "listed alphabetically; the order and the choice of names carry no ranking or weight; availability in the local library is not checked unless it appears as evidence"

_BASE_OC = (
    "Arukh HaShulchan",
    "Kitzur Shulchan Arukh",
    "Mishnah Berurah",
    "Shulchan Arukh, Orach Chayim, with the Rema",
    "Shulchan Arukh HaRav",
)
_BASE_YD = (
    "Arukh HaShulchan, Yoreh De'ah",
    "Kitzur Shulchan Arukh",
    "Shulchan Arukh, Yoreh De'ah, with the Rema",
    "Siftei Kohen (Shakh) and Turei Zahav (Taz) on Yoreh De'ah",
    "Tur, Yoreh De'ah",
)

AREA_CONSULT: dict[str, tuple[str, ...]] = {
    "food-blessings": (
        "Mishnah Berakhot",
        "Mishneh Torah, Hilkhot Berakhot",
        "Talmud Bavli, Berakhot",
        *_BASE_OC,
    ),
    "morning-routine": (
        "Mishneh Torah, Hilkhot Tefillah",
        "Talmud Bavli, Berakhot",
        "the siddur used by the reviewer's own community",
        *_BASE_OC,
    ),
    "prayer": (
        "Mishnah Berakhot",
        "Mishneh Torah, Hilkhot Tefillah and Hilkhot Keriat Shema",
        "Talmud Bavli, Berakhot",
        *_BASE_OC,
    ),
    "shabbat": (
        "Mishnah Eruvin",
        "Mishnah Shabbat",
        "Mishneh Torah, Hilkhot Shabbat and Hilkhot Eruvin",
        "Talmud Bavli, Shabbat and Eruvin",
        *_BASE_OC,
    ),
    "kashrut": (
        "Mishnah Chullin",
        "Mishneh Torah, Hilkhot Ma'akhalot Assurot",
        "Talmud Bavli, Chullin and Avodah Zarah",
        *_BASE_YD,
    ),
    "pesach": (
        "Mishnah Pesachim",
        "Mishneh Torah, Hilkhot Chametz u-Matzah",
        "Talmud Bavli, Pesachim",
        "a Haggadah used in the reviewer's community",
        *_BASE_OC,
    ),
    "festivals": (
        "Mishnah Beitzah",
        "Mishneh Torah, Hilkhot Yom Tov",
        "Talmud Bavli, Beitzah",
        *_BASE_OC,
    ),
    "omer-shavuot": (
        "Mishnah Menachot",
        "Mishneh Torah, Hilkhot Temidin u-Musafin",
        "Talmud Bavli, Menachot and Yevamot",
        *_BASE_OC,
    ),
    "sukkot": (
        "Mishnah Sukkah",
        "Mishneh Torah, Hilkhot Shofar, Sukkah ve-Lulav",
        "Talmud Bavli, Sukkah",
        *_BASE_OC,
    ),
    "high-holidays": (
        "Mishnah Rosh Hashanah",
        "Mishnah Yoma",
        "Mishneh Torah, Hilkhot Shofar, Sukkah ve-Lulav and Hilkhot Teshuvah",
        "Talmud Bavli, Rosh Hashanah and Yoma",
        *_BASE_OC,
    ),
    "chanukah-purim": (
        "Mishnah Megillah",
        "Mishneh Torah, Hilkhot Megillah ve-Chanukkah",
        "Talmud Bavli, Megillah and Shabbat",
        *_BASE_OC,
    ),
    "fasts": (
        "Mishnah Ta'anit",
        "Mishneh Torah, Hilkhot Ta'aniyot",
        "Talmud Bavli, Ta'anit",
        *_BASE_OC,
    ),
    "mourning-family": (
        "Mishnah Moed Katan",
        "Mishneh Torah, Hilkhot Evel",
        "Talmud Bavli, Moed Katan and Ketubot",
        "Tractate Semachot",
        *_BASE_YD,
    ),
    "life-cycle": (
        "Mishnah Niddah",
        "Mishneh Torah, Hilkhot Ishut",
        "Talmud Bavli, Niddah",
        *_BASE_OC,
    ),
    "interpersonal": (
        "Mishneh Torah, Hilkhot De'ot, Hilkhot Gezelah va-Avedah, Hilkhot Matnot Aniyim and Hilkhot Mamrim",
        "Sefer HaChinukh",
        "Talmud Bavli, Bava Metzia, Kiddushin and Arakhin",
        "Shulchan Arukh, Yoreh De'ah and Choshen Mishpat, with the Rema",
        "Kitzur Shulchan Arukh",
    ),
    "tefillin-tzitzit-mezuzah": (
        "Mishnah Menachot",
        "Mishneh Torah, Hilkhot Tefillin, Mezuzah ve-Sefer Torah and Hilkhot Tzitzit",
        "Talmud Bavli, Menachot",
        "Tractates Tefillin, Mezuzah and Tzitzit (minor tractates)",
        *_BASE_OC,
    ),
    "brit-milah": (
        "Mishnah Shabbat, chapter 19",
        "Mishneh Torah, Hilkhot Milah",
        "Talmud Bavli, Shabbat and Yevamot",
        *_BASE_YD,
    ),
    "conversion": (
        "Mishneh Torah, Hilkhot Issurei Bi'ah, chapters 13-14",
        "Talmud Bavli, Yevamot",
        *_BASE_YD,
    ),
}


@dataclass(frozen=True)
class Spec:
    cid: str
    topic: str  # one of review.models.TOPICS
    area: str  # finer topic label used only in the sidecar and the index
    tier: str  # P1 / P2 / P3
    question: str
    query: str
    anchors: tuple[str, ...]
    why: str  # frequency / benefit reasoning: ENGINEER OPINION, UNVERIFIED
    circumstances: tuple[str, ...]  # what a reviewer must specify before any answer could be given
    differences: tuple[str, ...]  # QUESTIONS about where traditions/communities may differ
    extra_works: tuple[str, ...] = ()

    def works(self) -> tuple[str, ...]:
        return tuple(sorted(set(AREA_CONSULT[self.area]) | set(self.extra_works)))


def oc(ref: str) -> str:
    return f"Shulchan Arukh, Orach Chayim {ref}"


def yd(ref: str) -> str:
    return f"Shulchan Arukh, Yoreh De'ah {ref}"


def cm(ref: str) -> str:
    return f"Shulchan Arukh, Choshen Mishpat {ref}"


def mt(book: str, ref: str) -> str:
    return f"Mishneh Torah, {book} {ref}"


def mn(tractate: str, ref: str) -> str:
    return f"Mishnah {tractate} {ref}"


def _s(
    cid: str,
    topic: str,
    area: str,
    tier: str,
    question: str,
    query: str,
    anchors: tuple[str, ...],
    why: str,
    circumstances: tuple[str, ...],
    differences: tuple[str, ...],
    extra: tuple[str, ...] = (),
) -> Spec:
    return Spec(
        cid, topic, area, tier, question, query, anchors, why, circumstances, differences, extra
    )


# ---- Phase 3 metadata for the 18 Phase 2 candidates: id -> (area, tier, why, circumstances, differences)
_OLD_META: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...]]] = {
    "prayer-obligation": (
        "prayer",
        "P1",
        "Daily prayer is the base of most other prayer questions; the Mishnah, Rambam and Shulchan Arukh layers are short and widely studied.",
        (
            "which prayers (morning, afternoon, evening) the answer covers",
            "who is meant (adult men, women, minors)",
            "whether prayer with a congregation is being asked about",
        ),
        (
            "Do communities differ on the source of the obligation (biblical or rabbinic)?",
            "Do communities differ on the obligation of women?",
        ),
    ),
    "prayer-times": (
        "prayer",
        "P2",
        "The time of the morning prayer arises every day; the source layer is short, but the time calculation varies.",
        (
            "the prayer being asked about",
            "the method of calculating hours of the day the reviewer relies on",
            "the situation (usual circumstances versus unusual ones)",
        ),
        (
            "Do communities calculate the hours of the day from different starting points?",
            "Do authorities differ on the latest time for the morning prayer?",
        ),
    ),
    "prayer-shema": (
        "prayer",
        "P1",
        "The Shema is recited twice daily; the Mishnah's opening is a classic source.",
        ("morning or evening Shema", "the latest times the answer relies on", "who is obligated"),
        (
            "Do authorities differ on the latest time of the morning Shema?",
            "Do communities differ on the end of the evening time?",
        ),
    ),
    "blessings-fruit": (
        "food-blessings",
        "P1",
        "Blessings on fruit arise at nearly every meal; the categories are largely agreed in the sources.",
        (
            "the kind of fruit and whether raw or cooked",
            "whether it is eaten alone or as part of a meal",
            "the community's custom for borderline fruits",
        ),
        ("Do traditions differ on any fruit that is borderline between categories?",),
    ),
    "blessings-general": (
        "food-blessings",
        "P2",
        "A foundation question for all blessing questions; useful as context rather than as a daily answer.",
        (
            "whether the answer is about blessings before or after food",
            "the kind of enjoyment (food, drink, scent)",
            "the community's usual formulations",
        ),
        ("Do traditions differ on the exact wording of any blessing?",),
    ),
    "blessings-bread": (
        "food-blessings",
        "P1",
        "Bread is the most common food blessing; the Mishnah and Shulchan Arukh layers are compact.",
        (
            "the type of bread or bread-like food",
            "whether eaten as a meal or as a snack",
            "the quantity eaten",
        ),
        ("Do communities differ on what counts as bread for this blessing?",),
    ),
    "shabbat-melachot": (
        "shabbat",
        "P2",
        "The categories of work underlie almost every Shabbat question; the Mishnah list is the standard starting point.",
        (
            "whether the answer is a list of categories or their application",
            "the community's method of counting the categories",
            "whether Torah or rabbinic prohibitions are meant",
        ),
        (
            "Do traditions differ in how the categories are defined or counted?",
            "Is application to modern activities in scope, or only the category list?",
        ),
    ),
    "shabbat-candles": (
        "shabbat",
        "P1",
        "Candle lighting is among the most widely kept Shabbat practices.",
        (
            "the time of lighting relative to sunset",
            "who lights",
            "the community's custom on the blessing",
        ),
        (
            "Do communities differ on how many minutes before sunset to light?",
            "Do communities differ on the order of blessing and lighting?",
        ),
    ),
    "shabbat-preparation": (
        "shabbat",
        "P2",
        "Eve-of-Shabbat preparation is routine; many of the practices are customs, so scope definition takes time.",
        (
            "which preparations the answer covers (food, bathing, clothing, home)",
            "the time of day on the eve",
            "the community's customs",
        ),
        ("Which preparations are custom rather than obligation, and do communities differ?",),
    ),
    "holidays-yomtov-work": (
        "festivals",
        "P3",
        "Needed for festival cooking questions, but the answer depends on many circumstances.",
        (
            "which festival day",
            "which activity (cooking, carrying, lighting a fire)",
            "festival falling next to Shabbat or not",
        ),
        ("Do authorities differ on how far the festival leniencies extend?",),
    ),
    "holidays-seder": (
        "pesach",
        "P1",
        "The seder is among the most widely observed practices; the sources are well-known and structured.",
        (
            "which element of the seder",
            "the community's customs and order",
            "the first or second night",
        ),
        ("Do communities differ on the order or details of the seder?",),
    ),
    "holidays-new-year": (
        "high-holidays",
        "P2",
        "The four 'new years' of the Mishnah are a source-orientation question rather than a practical one.",
        (
            "which new year (kings, animals, trees, Rosh Hashanah)",
            "the purpose of the new year (legal, agricultural, religious)",
        ),
        ("Do sources differ on the dates or the purpose of any of these new years?",),
    ),
    "kashrut-meat-milk": (
        "kashrut",
        "P1",
        "Meat and milk separation arises in every kosher kitchen; the sources are rich but the layers are classical.",
        (
            "the foods concerned (meat, poultry, fish, dairy)",
            "cooking, eating, or benefit",
            "the kitchen setup",
        ),
        (
            "Do communities differ on the treatment of poultry or fish in this context?",
            "Do communities differ on the status of hard cheese or other dairy?",
        ),
    ),
    "kashrut-waiting": (
        "kashrut",
        "P2",
        "The waiting period is a frequent practical question; it is also a well-known point of community variation, so it may need several scoped answers.",
        (
            "which direction (meat then dairy, dairy then meat)",
            "the kind of food eaten first",
            "the community's custom on the length of the wait",
        ),
        (
            "Do communities keep different waiting periods?",
            "Does the answer differ after soft dairy foods or after hard cheese?",
        ),
    ),
    "kashrut-blood": (
        "kashrut",
        "P3",
        "Salting and blood removal are handled by suppliers for most households; useful for background and source questions.",
        (
            "meat, poultry or other foods",
            "whether the question is about the source prohibition or a process",
        ),
        ("Do traditions differ on the process of removing blood?",),
    ),
    "everyday-morning-hands": (
        "morning-routine",
        "P1",
        "A daily practice for observant users; the Shulchan Arukh and Mishnah Berurah text is compact.",
        (
            "what is being asked (the reason, the blessing, the procedure)",
            "the community's customs on the washing",
            "timing relative to rising",
        ),
        ("Do communities differ on how the hands are washed on waking?",),
    ),
    "everyday-rising": (
        "morning-routine",
        "P3",
        "General orientation for morning practice; broad and descriptive.",
        ("which aspect of the start of the day is meant",),
        ("Do communities differ on the customs of the morning?",),
    ),
    "everyday-eating-hands": (
        "morning-routine",
        "P1",
        "Hand washing before bread is a daily practice at meals; the procedure has a stable source layer.",
        (
            "the food (bread or other)",
            "the quantity eaten",
            "the community's customs on speaking and the procedure",
        ),
        ("Do communities differ on the manner or on the amount of bread that requires washing?",),
    ),
}

# ---- Phase 3 specs ------------------------------------------------------------------------------
NEW_SPECS: tuple[Spec, ...] = (
    # ----- blessings --------------------------------------------------------------------------
    _s(
        "blessings-vegetables",
        "blessings",
        "food-blessings",
        "P1",
        "Which blessing is said before eating vegetables that grow from the ground, and what determines the choice?",
        "blessing vegetables ground",
        (
            oc("205:1"),
            oc("203:1"),
            mt("Blessings", "8:1"),
            mn("Berakhot", "6:1"),
            mn("Berakhot", "6:3"),
        ),
        "Vegetables are eaten daily and the basic categories appear in the Mishnah, Rambam and Shulchan Arukh.",
        (
            "the specific vegetable and whether it is raw, cooked or processed",
            "whether eaten alone, as part of a bread meal, or as a dessert",
            "the reviewer's community for borderline foods",
        ),
        (
            "Do traditions differ on cooked or mashed vegetables?",
            "Are there foods on which communities differ about the category (vegetable, fruit, other)?",
        ),
    ),
    _s(
        "blessings-wine",
        "blessings",
        "food-blessings",
        "P1",
        "Which blessing is said over wine or grape juice, and what do the sources say about its scope?",
        "blessing over wine grape",
        (
            oc("174:1"),
            oc("202:1"),
            oc("175:1"),
            mt("Blessings", "8:1"),
            mn("Berakhot", "6:1"),
            mn("Berakhot", "6:5"),
        ),
        "Wine and grape juice blessings arise weekly; the source layer is compact.",
        (
            "wine versus grape juice versus other grape products",
            "drunk on its own or at a bread meal",
            "the kind of wine (cooked, mixed, diluted) and quantity",
        ),
        (
            "Do traditions treat grape juice and wine alike for this blessing?",
            "Does the practice at the start of a bread meal differ between communities?",
        ),
    ),
    _s(
        "blessings-drinks",
        "blessings",
        "food-blessings",
        "P1",
        "Which blessing is said over water and other drinks that are not wine?",
        "blessing over water drinks",
        (oc("204:1"), oc("204:7"), mn("Berakhot", "6:3"), mt("Blessings", "8:2")),
        "Drinks are the most frequent blessing occasion after bread; the sources are compact.",
        (
            "the kind of drink (water, juice, milk, tea, coffee, other)",
            "whether drunk for thirst or for another purpose",
            "whether drunk with a meal",
        ),
        (
            "Do traditions differ on the blessing for fruit juices or for drinks flavoured with other ingredients?",
        ),
    ),
    _s(
        "blessings-grain-foods",
        "blessings",
        "food-blessings",
        "P2",
        "Which blessing is said over grain-based foods other than bread, and how are they distinguished from bread?",
        "blessing grain foods cake",
        (oc("168:1"), oc("168:6"), oc("208:1"), mt("Blessings", "3:1"), mn("Berakhot", "6:3")),
        "Cakes, pasta and cereals are frequent daily foods; the sources are well-developed.",
        (
            "the food and how it is prepared (baked, cooked, fried)",
            "the quantity and whether it forms a meal",
            "the grain species",
        ),
        (
            "Do communities differ on the dividing line between bread and other grain foods?",
            "Do communities differ on the after-blessing for these foods?",
        ),
    ),
    _s(
        "blessings-grace-after-meals",
        "blessings",
        "food-blessings",
        "P1",
        "What is the obligation of Grace after Meals and what are its main parts?",
        "grace after meals",
        (
            oc("184:1"),
            oc("187:1"),
            oc("185:1"),
            oc("186:1"),
            mt("Blessings", "2:1"),
            mn("Berakhot", "7:1"),
        ),
        "Grace after Meals follows every bread meal; the structure is described in classical sources.",
        (
            "the meal (bread or other)",
            "the quantity needed to be satisfied",
            "the person (adult, minor, woman)",
        ),
        (
            "Do communities differ on the text or on which additions are made?",
            "Do communities differ on the obligation level (biblical or rabbinic) for this blessing?",
        ),
    ),
    _s(
        "blessings-after-snacks",
        "blessings",
        "food-blessings",
        "P2",
        "Which after-blessing is said after eating food that was not part of a bread meal?",
        "blessing after eating fruit",
        (oc("207:1"), oc("208:1"), oc("210:1"), mn("Berakhot", "6:8")),
        "Common after fruit, cake and drinks; many people are unsure about it, but the answer depends on the food type.",
        (
            "the food eaten and the quantity",
            "the time elapsed since eating",
            "the community's wording of the blessing",
        ),
        (
            "Do communities differ on the quantity that triggers the blessing?",
            "Do communities differ on which foods receive which after-blessing?",
        ),
    ),
    _s(
        "blessings-new-fruit",
        "blessings",
        "food-blessings",
        "P2",
        "When is the blessing Shehecheyanu said on a fruit eaten for the first time in a season?",
        "shehecheyanu new fruit season",
        (oc("225:3"), oc("225:1"), mt("Blessings", "10:1"), mt("Blessings", "10:2")),
        "Seasonal fruit questions recur annually; the source is brief.",
        (
            "the kind of fruit and whether it is new for the season",
            "whether the fruit is fresh or preserved",
            "whether a blessing was already said that season",
        ),
        (
            "Do communities differ on which fruits call for Shehecheyanu?",
            "Do communities differ on repeating it in later seasons?",
        ),
    ),
    _s(
        "blessings-order-several-foods",
        "blessings",
        "food-blessings",
        "P2",
        "When several foods are eaten together, how is the order of blessings determined?",
        "order of blessings several foods precedence",
        (oc("211:1"), oc("212:1"), oc("213:1"), mn("Berakhot", "6:4")),
        "Mixed plates and desserts make this a regular question; the rules need careful scoping.",
        (
            "the foods in question",
            "whether one food is primary and another secondary",
            "whether bread is part of the meal",
        ),
        ("Do traditions differ on which food takes precedence?",),
    ),
    # ----- morning routine -----------------------------------------------------------------------
    _s(
        "morning-blessings",
        "everyday-practice",
        "morning-routine",
        "P2",
        "What are the morning blessings (Birkot HaShachar) and when are they said?",
        "morning blessings",
        (oc("46:1"), oc("6:1")),
        "Part of the daily routine for many prayer-book users; the source layer is short.",
        (
            "which blessings are meant",
            "the time they are said and the person's circumstances on waking",
            "the community's order of the blessings",
        ),
        ("Do communities differ on the text, the order or the time of these blessings?",),
    ),
    _s(
        "morning-torah-blessing",
        "everyday-practice",
        "morning-routine",
        "P2",
        "What is the blessing recited before Torah study and when is it said?",
        "blessing before Torah study",
        (oc("47:1"), oc("47:2"), oc("46:1")),
        "Raised by students and by daily learners; the Shulchan Arukh text is short.",
        (
            "the kind of study (text, discussion, review)",
            "whether a blessing was already said that day",
            "the person (adult, minor)",
        ),
        ("Do communities differ on the wording or on the circumstances calling for it?",),
    ),
    _s(
        "morning-asher-yatzar",
        "everyday-practice",
        "morning-routine",
        "P2",
        "What is the blessing Asher Yatzar and in what circumstances is it said?",
        "Asher Yatzar blessing",
        (oc("6:1"), oc("7:1")),
        "Said many times a day by those who keep it; the sources are concise.",
        (
            "the circumstance in which it is said",
            "the time since the last occasion",
            "the person's usual practice for the wording",
        ),
        ("Do communities differ on the wording and on the circumstances?",),
    ),
    _s(
        "everyday-hands-procedure",
        "everyday-practice",
        "morning-routine",
        "P1",
        "How is the ritual washing of the hands performed (vessel, water and manner)?",
        "washing hands vessel water pouring",
        (oc("159:1"), oc("160:1"), oc("161:1"), oc("162:1"), oc("164:1")),
        "Done daily at meals; the procedural source layer is fairly stable.",
        (
            "the vessel and the water used",
            "the manner and number of pourings",
            "the community's custom",
        ),
        (
            "Do communities differ on the number of pourings or on the manner?",
            "Do communities differ on the vessel requirement?",
        ),
    ),
    # ----- prayer -------------------------------------------------------------------------------
    _s(
        "prayer-shema-morning",
        "prayer",
        "prayer",
        "P2",
        "By when may the morning Shema be recited?",
        "morning Shema time",
        (oc("58:1"), mn("Berakhot", "1:2"), mt("Reading the Shema", "1:11")),
        "A daily question; the time varies by method, so scoping is needed.",
        (
            "the method of calculating hours the reviewer relies on",
            "the location and season",
            "whether before the latest time is meant, or after-the-fact situations",
        ),
        (
            "Do authorities differ on the start and end of the time?",
            "Do communities differ on the method of calculating the hours?",
        ),
    ),
    _s(
        "prayer-minyan",
        "prayer",
        "prayer",
        "P1",
        "What is a minyan (prayer quorum) and which parts of the service require one?",
        "minyan ten quorum prayer",
        (
            oc("55:1"),
            oc("55:2"),
            mt("Prayer and the Priestly Blessing", "8:4"),
            mn("Megillah", "4:3"),
        ),
        "Minyan questions are among the most common community questions; the source layer is fairly compact.",
        (
            "which part of the service (Kaddish, Kedusha, Torah reading, other)",
            "who counts toward the ten",
            "whether in person or another arrangement",
        ),
        (
            "Do communities differ on who is counted?",
            "Do communities differ on the minimum for each part of the service?",
        ),
    ),
    _s(
        "prayer-kaddish",
        "prayer",
        "prayer",
        "P2",
        "What is the Kaddish and in what parts of the service is it recited?",
        "Kaddish recited",
        (oc("55:1"), oc("56:1")),
        "A well-known part of services; the answer needs to separate the types of Kaddish.",
        (
            "which type of Kaddish",
            "who may say it and when",
            "the community's order of the service",
        ),
        (
            "Do communities differ on who says which Kaddish?",
            "Do communities differ on the number of Kaddish recitations?",
        ),
    ),
    _s(
        "prayer-travelers",
        "prayer",
        "prayer",
        "P2",
        "What is the Wayfarer's Prayer (Tefilat HaDerech) and when is it said?",
        "traveler's prayer journey",
        (oc("110:4"), oc("110:1")),
        "Travel is frequent; the prayer is short and widely printed in prayer books.",
        (
            "the kind of journey (distance, mode of travel)",
            "the time it is said",
            "whether travelling in daylight or at night",
        ),
        (
            "Do communities differ on the minimum journey length?",
            "Do communities differ on the form of the blessing?",
        ),
    ),
    _s(
        "prayer-afternoon-evening",
        "prayer",
        "prayer",
        "P2",
        "What are the times of the afternoon and evening prayers?",
        "afternoon evening prayer time",
        (oc("233:1"), oc("235:1"), oc("234:1"), mn("Berakhot", "4:1")),
        "Daily questions; times depend on calculation methods, so scoping is needed.",
        ("which prayer", "the method of calculating hours", "the season and location"),
        (
            "Do authorities differ on the earliest and latest times of each prayer?",
            "Do communities differ on combining prayers at certain times?",
        ),
    ),
    _s(
        "prayer-amidah-structure",
        "prayer",
        "prayer",
        "P2",
        "What is the structure of the Amidah (Shemoneh Esrei) and what are its main sections?",
        "Amidah blessings structure",
        (
            oc("112:1"),
            oc("113:1"),
            oc("114:1"),
            mn("Berakhot", "4:3"),
            mt("Prayer and the Priestly Blessing", "1:4"),
        ),
        "Central to every service; many users want a clear source-based overview.",
        (
            "weekday, Shabbat or festival",
            "the community's text",
            "the point in the Amidah the question concerns",
        ),
        ("Do communities differ in the text of any of the blessings?",),
    ),
    _s(
        "prayer-women",
        "prayer",
        "prayer",
        "P2",
        "What do the sources say about women's obligation in prayer?",
        "women obligation prayer",
        (
            oc("106:1"),
            mt("Prayer and the Priestly Blessing", "1:2"),
            mn("Berakhot", "3:3"),
            "Berakhot 20b:1",
        ),
        "A frequent question; the sources and their later discussion are well-known, but community views vary.",
        (
            "which prayers (Shema, Amidah, other)",
            "the reviewer's community",
            "the scope (source discussion versus practice)",
        ),
        (
            "Do authorities differ on the nature and extent of the obligation?",
            "Do communities differ in practice?",
        ),
    ),
    _s(
        "prayer-torah-reading",
        "prayer",
        "prayer",
        "P2",
        "On which days is the Torah read in public and how many are called to the reading?",
        "Torah reading days public aliyot",
        (oc("135:1"), oc("282:1"), oc("137:1"), mn("Megillah", "4:1")),
        "Regular for synagogue-goers; the structure is stable in the sources.",
        ("the day (Monday, Thursday, Shabbat, festival)", "the community's cycle", "who is called"),
        ("Do communities differ on the cycle or on who may be called?",),
    ),
    _s(
        "prayer-head-covering",
        "prayer",
        "prayer",
        "P2",
        "What do the sources say about covering the head during prayer and Torah study?",
        "covering head prayer",
        (oc("91:3"), oc("91:1"), oc("2:6")),
        "A common question; the sources discuss it in terms of practice and respect, and communities differ.",
        (
            "the setting (prayer, study, meals, daily life)",
            "the person asking",
            "the community's custom",
        ),
        (
            "Do authorities describe this as law or custom?",
            "Do communities differ on the practice outside prayer?",
        ),
    ),
    # ----- Shabbat -----------------------------------------------------------------------------
    _s(
        "shabbat-candle-time",
        "shabbat",
        "shabbat",
        "P2",
        "At what time are the Shabbat candles lit?",
        "time kindle Shabbat lights",
        (oc("261:1"), oc("261:2"), mt("Sabbath", "5:3"), mn("Shabbat", "2:7")),
        "Weekly; the sources are compact and the practice widespread.",
        (
            "the community's custom on the number of minutes before sunset",
            "the location and season",
            "the method of calculating sunset",
        ),
        (
            "Do communities differ on the number of minutes before sunset?",
            "Do authorities differ on the latest time for lighting?",
        ),
    ),
    _s(
        "shabbat-candle-blessing",
        "shabbat",
        "shabbat",
        "P1",
        "What blessing is said when lighting Shabbat candles, and does it come before or after lighting?",
        "blessing Shabbat candles",
        (oc("263:5"), oc("263:1"), oc("263:4"), mt("Sabbath", "5:1")),
        "Weekly; the order of lighting and blessing is a recurring question.",
        (
            "who is lighting",
            "the community's custom on covering the eyes and on the order",
            "the wording the reviewer relies on",
        ),
        ("Do communities differ on the order of the blessing and lighting?",),
    ),
    _s(
        "shabbat-kiddush",
        "shabbat",
        "shabbat",
        "P1",
        "What is Kiddush and what is its source?",
        "Kiddush Sabbath sanctify wine",
        (oc("271:1"), oc("271:2"), mt("Sabbath", "29:1"), mt("Sabbath", "29:6")),
        "Weekly practice; the source structure is stable.",
        (
            "the occasion (Friday night, Shabbat day)",
            "who recites and who listens",
            "the community's text",
        ),
        ("Do communities differ on the text or on who may recite it?",),
    ),
    _s(
        "shabbat-kiddush-wine-bread",
        "shabbat",
        "shabbat",
        "P2",
        "Over what, and in what place, is Kiddush recited, and what is used in place of wine?",
        "Kiddush place wine bread substitute",
        (oc("272:1"), oc("272:2"), oc("273:1")),
        "Frequent for hosts and guests; the sources are detailed and include substitutes.",
        (
            "the drink or food available",
            "whether Kiddush is at a meal or elsewhere",
            "the community's custom",
        ),
        (
            "Do authorities differ on which drinks may be used?",
            "Do communities differ on the location requirements?",
        ),
    ),
    _s(
        "shabbat-three-meals",
        "shabbat",
        "shabbat",
        "P2",
        "What do the sources say about the three Shabbat meals?",
        "three meals Sabbath",
        (oc("291:1"), oc("274:1"), oc("289:1"), mt("Sabbath", "30:9")),
        "Weekly; the sources describe the meals and their order.",
        (
            "which meal",
            "the community's custom on bread and on the time",
            "the person's circumstances",
        ),
        ("Do communities differ on the details of the third meal?",),
    ),
    _s(
        "shabbat-havdalah",
        "shabbat",
        "shabbat",
        "P1",
        "What is Havdalah and when is it recited?",
        "Havdalah recited",
        (oc("296:1"), oc("299:1"), oc("294:1"), mt("Sabbath", "29:29")),
        "Weekly; the source layer is well-known.",
        ("the time (end of Shabbat or festival)", "who recites", "the community's practice"),
        ("Do communities differ on the time by which Havdalah may be recited?",),
    ),
    _s(
        "shabbat-havdalah-elements",
        "shabbat",
        "shabbat",
        "P2",
        "What are the elements of Havdalah (wine, spices, candle) and what do the sources say about each?",
        "Havdalah spices candle wine",
        (oc("297:1"), oc("298:1"), oc("296:1"), mt("Sabbath", "29:29")),
        "Weekly; people often ask about substitutes and details of each element.",
        ("which element", "available substitutes", "the community's custom"),
        ("Do communities differ on the spices or the candle?",),
    ),
    _s(
        "shabbat-ending-time",
        "shabbat",
        "shabbat",
        "P2",
        "How is the time at which Shabbat ends determined according to the sources?",
        "end of Sabbath nightfall time",
        (oc("293:1"), oc("293:2"), oc("261:2")),
        "Weekly; the practical time depends on method, so scoping is needed.",
        (
            "the method of calculating nightfall",
            "the location and season",
            "the community's custom",
        ),
        (
            "Do communities differ on how the end of Shabbat is calculated?",
            "Do authorities differ on the interval after sunset?",
        ),
    ),
    _s(
        "shabbat-cooking-heating",
        "shabbat",
        "shabbat",
        "P2",
        "What are the source principles regarding cooking and keeping food warm on Shabbat?",
        "cooking Sabbath keeping food warm",
        (oc("318:1"), oc("253:1"), oc("257:1"), mn("Shabbat", "3:1"), mt("Sabbath", "9:1")),
        "Cooking and keeping food warm are among the most common Shabbat questions.",
        (
            "the food and its state (cooked, raw, liquid, solid)",
            "the heat source",
            "whether before Shabbat or during it",
        ),
        (
            "Do authorities differ on the details of keeping food warm?",
            "Do communities differ on the use of covers or the placement of food?",
        ),
    ),
    _s(
        "shabbat-fire-electricity",
        "shabbat",
        "shabbat",
        "P2",
        "Which sources are cited in discussions of kindling and extinguishing fire on Shabbat, and in later discussions of electricity?",
        "kindling fire Sabbath electricity",
        (mt("Sabbath", "12:1"), mn("Shabbat", "2:5")),
        "Electricity on Shabbat is very frequent; it is also a high-dispute area, so this package asks only about the sources.",
        (
            "the activity (turning on a light, using an appliance, other)",
            "the type of device",
            "the reasoning of the authority the reviewer relies on",
        ),
        (
            "Which authorities describe the prohibition as biblical, rabbinic, or as a different type?",
            "Do communities differ in practice on specific appliances?",
        ),
        (
            "Shemirat Shabbat KeHilchato",
            "Iggerot Moshe, Orach Chayim",
            "Minchat Shlomo",
            "Tzitz Eliezer",
            "Yabia Omer",
        ),
    ),
    _s(
        "shabbat-carrying",
        "shabbat",
        "shabbat",
        "P2",
        "What are the source concepts behind the prohibition of carrying objects on Shabbat (domains and carrying out)?",
        "carrying Sabbath public domain",
        (mn("Shabbat", "1:1"), oc("345:1"), oc("301:1"), mt("Sabbath", "18:1")),
        "Very frequent in daily life; sources are classical and structured.",
        (
            "the domain (private, public, other)",
            "the object and manner of carrying",
            "whether an eruv is relied on",
        ),
        ("Do authorities differ on the classification of modern settings?",),
    ),
    _s(
        "shabbat-eruv",
        "shabbat",
        "shabbat",
        "P2",
        "What is an eruv and what sources discuss it?",
        "eruv Sabbath boundary alley",
        (mn("Eruvin", "1:1"), mt("Eruvin", "1:1"), oc("363:1"), oc("366:1")),
        "Eruv questions are common in communities; the sources are technical.",
        (
            "which kind of eruv (courtyards, boundaries, other)",
            "the locality and its arrangement",
            "the reviewer's own community",
        ),
        ("Do communities differ on relying on a city-wide eruv?",),
    ),
    _s(
        "shabbat-muktzeh",
        "shabbat",
        "shabbat",
        "P2",
        "What is muktzeh and which sources discuss handling certain items on Shabbat?",
        "muktzeh Sabbath handling",
        (oc("308:1"), oc("310:1"), mt("Sabbath", "24:12")),
        "Frequent household questions; the source layer is classical.",
        (
            "the item and its use",
            "the category of muktzeh involved",
            "whether moving or only touching",
        ),
        ("Do authorities differ on specific categories of items?",),
    ),
    _s(
        "shabbat-honor-delight",
        "shabbat",
        "shabbat",
        "P3",
        "What do the sources say about honouring and delighting in Shabbat?",
        "honor delight Sabbath",
        (mt("Sabbath", "30:1"), mt("Sabbath", "30:7"), oc("262:2"), oc("242:1")),
        "General orientation for Shabbat; less of a specific practical question.",
        ("which aspect (clothing, food, house, mood)", "the community's customs"),
        ("Do communities differ on the details of honouring Shabbat?",),
    ),
    # ----- kashrut ------------------------------------------------------------------------------
    _s(
        "kashrut-utensils-meat-dairy",
        "kashrut",
        "kashrut",
        "P1",
        "How do the sources treat separate utensils for meat and dairy?",
        "separate utensils meat milk pot",
        (yd("93:1"), yd("94:1"), yd("95:1"), yd("96:1")),
        "Every kosher kitchen; the source layer is detailed and classical.",
        (
            "the utensil and its material",
            "whether used hot or cold, and how recently",
            "the community's custom on dishwashing and storage",
        ),
        (
            "Do communities differ on shared dishwashers or sinks?",
            "Do communities differ on utensils of different materials?",
        ),
    ),
    _s(
        "kashrut-kashering",
        "kashrut",
        "kashrut",
        "P2",
        "What are the source principles for purging and kashering utensils?",
        "kashering utensils boiling water",
        (oc("451:1"), yd("121:1"), yd("121:2"), mt("Forbidden Foods", "17:4")),
        "Needed when moving house or after a change; the process depends on the utensil.",
        ("the utensil and its material", "how it was used", "the reviewer's tradition on methods"),
        ("Do authorities differ on which materials can be kashered?",),
    ),
    _s(
        "kashrut-vegetables-insects",
        "kashrut",
        "kashrut",
        "P2",
        "What do the sources say about checking vegetables, fruit and grain products for insects?",
        "insects vegetables checking",
        (yd("84:1"), yd("84:8"), mt("Forbidden Foods", "2:1"), mt("Forbidden Foods", "2:12")),
        "A daily kitchen question with a wide practical audience.",
        (
            "the food and the type of insect",
            "the season and the source of the food",
            "the checking method the reviewer relies on",
        ),
        (
            "Do authorities differ on which items need checking?",
            "Do communities differ on methods of checking?",
        ),
    ),
    _s(
        "kashrut-fish-signs",
        "kashrut",
        "kashrut",
        "P2",
        "What are the identifying signs of kosher fish according to the sources?",
        "fish fins scales signs",
        (yd("83:1"), mn("Niddah", "6:9")),
        "Common for shoppers and cooks; the signs are described in the Torah and elaborated in the sources.",
        (
            "the fish and how it is prepared",
            "whether whole or processed",
            "the supervision arrangement",
        ),
        ("Do authorities differ on fish whose scales are borderline?",),
    ),
    _s(
        "kashrut-eggs-blood",
        "kashrut",
        "kashrut",
        "P2",
        "What do the sources say about eggs and blood spots?",
        "eggs blood spot",
        (yd("66:3"), yd("86:1"), mt("Forbidden Foods", "3:1")),
        "Frequent kitchen question; the sources are brief.",
        (
            "the egg and the kind of spot",
            "whether the egg is cooked or raw",
            "the community's custom",
        ),
        ("Do communities differ on checking eggs?",),
    ),
    _s(
        "kashrut-salting-meat",
        "kashrut",
        "kashrut",
        "P2",
        "What is the process of salting and soaking meat, and what is its purpose according to the sources?",
        "salting soaking meat blood",
        (yd("69:1"), yd("69:3"), yd("70:1"), mt("Forbidden Foods", "6:10")),
        "Relevant to home cooks; the source layer is detailed and classical.",
        (
            "the type of meat",
            "whether the meat is already prepared by the seller",
            "the community's process",
        ),
        ("Do communities differ on the method or the duration?",),
    ),
    _s(
        "kashrut-wine-non-jews",
        "kashrut",
        "kashrut",
        "P2",
        "What do the sources say about wine handled by non-Jews (stam yeinam)?",
        "wine non-Jew prohibited",
        (yd("123:1"), yd("124:1"), mn("Avodah Zarah", "2:3"), mn("Avodah Zarah", "2:4")),
        "Relevant to wine at restaurants and events; the source layer is extensive and high-dispute in its application.",
        (
            "the kind of wine and who handled it",
            "whether the wine is cooked or pasteurised",
            "the reviewer's tradition",
        ),
        (
            "Do authorities differ on whether present-day circumstances change the rule?",
            "Do communities differ on cooked wine?",
        ),
    ),
    _s(
        "kashrut-bishul-akum",
        "kashrut",
        "kashrut",
        "P3",
        "What is the rabbinic prohibition of food cooked by a non-Jew (bishul akum)?",
        "cooked by non-Jew",
        (yd("113:1"), mt("Forbidden Foods", "17:9")),
        "Relevant at restaurants and caterers; the application is detailed and varies.",
        (
            "the food and the cooking method",
            "whether a Jew took part in the cooking",
            "the community's custom",
        ),
        ("Do authorities differ on which foods fall under the prohibition?",),
    ),
    _s(
        "kashrut-challah-separation",
        "kashrut",
        "kashrut",
        "P2",
        "What is the separation of challah from dough and when does it apply?",
        "separation of challah dough",
        (yd("322:1"), yd("324:1"), yd("328:1"), mn("Challah", "1:1"), mn("Challah", "2:1")),
        "Done by many households before Shabbat; the sources are detailed.",
        (
            "the quantity of flour and the kind of dough",
            "the location (land of Israel or elsewhere)",
            "the community's custom on the blessing",
        ),
        (
            "Do communities differ on the minimum amount of flour?",
            "Do communities differ on the blessing?",
        ),
    ),
    _s(
        "kashrut-tevilat-keilim",
        "kashrut",
        "kashrut",
        "P2",
        "What is the immersion of newly acquired utensils and which utensils does it cover?",
        "immersion new utensils purchased",
        (yd("120:1"), yd("120:2"), mt("Forbidden Foods", "17:5")),
        "Arises for anyone setting up a kitchen; the sources are compact.",
        (
            "the utensil and its material",
            "the source of the utensil",
            "the community's custom on the blessing",
        ),
        ("Do authorities differ on which materials need immersion?",),
    ),
    _s(
        "kashrut-milk-cheese-supervision",
        "kashrut",
        "kashrut",
        "P3",
        "What do the sources say about milk and cheese produced without Jewish supervision?",
        "milk cheese non-Jewish supervision",
        (yd("115:1"), mn("Avodah Zarah", "2:5")),
        "A recurring supermarket question; communities differ.",
        (
            "the product and its production",
            "the supervision arrangement",
            "the reviewer's tradition",
        ),
        ("Do authorities and communities differ on the rule for milk in modern conditions?",),
    ),
    _s(
        "kashrut-nullification",
        "kashrut",
        "kashrut",
        "P2",
        "What is the principle of nullification of a forbidden substance in a mixture?",
        "nullification mixture forbidden",
        (yd("98:1"), yd("99:1"), yd("106:1"), mt("Forbidden Foods", "15:1")),
        "Behind many kitchen questions; the sources are technical and the application is case-specific.",
        (
            "the substances and their quantities",
            "whether liquid or solid, hot or cold",
            "the status of the forbidden item",
        ),
        ("Do authorities differ on the proportion and the circumstances?",),
    ),
    _s(
        "kashrut-pat-akum",
        "kashrut",
        "kashrut",
        "P3",
        "What is the rabbinic prohibition of bread baked by a non-Jew (pat akum)?",
        "bread baked by non-Jew",
        (yd("112:1"), mt("Forbidden Foods", "17:12")),
        "Relevant when buying bread outside the community; communities differ.",
        (
            "the product and its baker",
            "the availability of alternatives",
            "the reviewer's community",
        ),
        ("Do communities differ on commercial bakeries?",),
    ),
    # ----- Pesach and the Omer ------------------------------------------------------------------
    _s(
        "pesach-chametz-prohibition",
        "holidays",
        "pesach",
        "P1",
        "What is the prohibition of chametz on Passover and which grains are included?",
        "chametz prohibition Passover five grains",
        (
            mt("Leavened and Unleavened Bread", "1:1"),
            mt("Leavened and Unleavened Bread", "5:1"),
            oc("453:1"),
            mn("Pesachim", "2:5"),
        ),
        "Annual and highly widespread; the sources are standard.",
        (
            "the food and grain involved",
            "whether eating, owning or deriving benefit is meant",
            "the community's custom on borderline foods",
        ),
        ("Do communities differ on products mixed with chametz?",),
    ),
    _s(
        "pesach-search-for-chametz",
        "holidays",
        "pesach",
        "P1",
        "What is the search for chametz and when is it done?",
        "search for chametz night",
        (
            oc("431:1"),
            oc("433:1"),
            mn("Pesachim", "1:1"),
            mt("Leavened and Unleavened Bread", "3:1"),
        ),
        "Annual and widespread; the sources are compact.",
        (
            "the place and the situation",
            "when the eve of Passover falls on Shabbat",
            "the community's custom",
        ),
        ("Do communities differ on the time and the manner of the search?",),
    ),
    _s(
        "pesach-sale-of-chametz",
        "holidays",
        "pesach",
        "P2",
        "What do the sources say about selling or transferring ownership of chametz before Passover?",
        "sale of chametz before Passover",
        (oc("448:1"), oc("443:1"), mt("Leavened and Unleavened Bread", "4:1")),
        "Widely practised; the source discussion is technical.",
        ("the chametz and who owns it", "the arrangement for the sale", "the reviewer's tradition"),
        ("Do authorities differ on the validity and conditions of a sale?",),
    ),
    _s(
        "pesach-matzah",
        "holidays",
        "pesach",
        "P1",
        "What is the obligation to eat matzah at the Passover seder and in what amount?",
        "matzah obligation seder amount",
        (
            oc("475:1"),
            oc("486:1"),
            mt("Leavened and Unleavened Bread", "6:1"),
            mn("Pesachim", "2:5"),
        ),
        "Annual and widely practised; the source layer is compact.",
        (
            "the night (first or second)",
            "the amount and the kind of matzah",
            "the person (adult, minor)",
        ),
        ("Do communities differ on measuring the required amount?",),
    ),
    _s(
        "pesach-four-cups",
        "holidays",
        "pesach",
        "P2",
        "What are the four cups of wine at the seder and what do the sources say about them?",
        "four cups wine seder",
        (
            mn("Pesachim", "10:1"),
            oc("472:1"),
            oc("473:1"),
            mt("Leavened and Unleavened Bread", "7:9"),
        ),
        "Annual; the structure comes from the Mishnah.",
        ("the wine or substitute used", "the quantity", "the community's order of the cups"),
        ("Do communities differ on the substitutes for wine?",),
    ),
    _s(
        "pesach-maror-charoset",
        "holidays",
        "pesach",
        "P2",
        "What do the sources say about the maror (bitter herbs) and charoset at the seder?",
        "bitter herbs maror charoset seder",
        (
            mn("Pesachim", "2:6"),
            mn("Pesachim", "10:3"),
            oc("473:4"),
            mt("Leavened and Unleavened Bread", "7:12"),
        ),
        "Annual; the details need scoping because customs differ.",
        ("the vegetable used", "the amount", "the community's recipe and order"),
        ("Do communities differ on which vegetable is used?",),
    ),
    _s(
        "pesach-haggadah-telling",
        "holidays",
        "pesach",
        "P2",
        "What is the obligation to tell the story of the Exodus at the seder?",
        "tell Exodus seder obligation",
        (
            mt("Leavened and Unleavened Bread", "7:1"),
            mt("Leavened and Unleavened Bread", "8:5"),
            mn("Pesachim", "10:5"),
        ),
        "Annual; the sources describe the obligation and its content.",
        ("the person (adult, minor)", "the language used", "the community's text"),
        ("Do communities differ on the text or the order?",),
    ),
    _s(
        "pesach-kitniyot",
        "holidays",
        "pesach",
        "P2",
        "What do the sources say about legumes and similar foods (kitniyot) on Passover?",
        "kitniyot legumes Passover",
        (oc("453:1"), mt("Leavened and Unleavened Bread", "5:1")),
        "Annual and frequently asked; communities differ widely.",
        ("the food", "the reviewer's tradition", "whether the food is processed or in a mixture"),
        ("Do communities differ on the practice?", "Do communities differ on the foods included?"),
    ),
    _s(
        "pesach-kashering-kitchen",
        "holidays",
        "pesach",
        "P2",
        "What are the sources on preparing kitchen utensils and surfaces for Passover?",
        "kashering utensils Passover",
        (oc("451:1"), oc("452:1"), oc("451:2")),
        "Annual; the sources are detailed and depend on material and use.",
        (
            "the utensil, surface or appliance",
            "how it was used during the year",
            "the reviewer's tradition",
        ),
        ("Do authorities differ on which utensils can be prepared?",),
    ),
    _s(
        "omer-count",
        "holidays",
        "omer-shavuot",
        "P2",
        "What is the counting of the Omer and how is it done?",
        "counting Omer",
        (oc("489:1"), oc("489:2")),
        "Daily for seven weeks; the sources are well-known.",
        ("the time of day", "the community's wording", "whether a count was missed"),
        ("Do communities differ on the wording or on the counting after a missed day?",),
    ),
    _s(
        "omer-mourning-customs",
        "holidays",
        "omer-shavuot",
        "P2",
        "What customs of mourning during the Omer period are described in the sources?",
        "Omer mourning customs",
        (oc("493:1"), oc("493:2")),
        "Annual; the details of the period differ between communities.",
        ("the activities in question", "the dates the community keeps", "the reviewer's tradition"),
        (
            "Do communities differ on the dates of the customs?",
            "Do communities differ on the activities included?",
        ),
    ),
    # ----- Sukkot -----------------------------------------------------------------------------
    _s(
        "sukkot-sukkah-requirements",
        "holidays",
        "sukkot",
        "P2",
        "What are the basic requirements for a sukkah?",
        "sukkah requirements roof",
        (oc("626:1"), oc("631:1"), mt("Shofar, Sukkah and Lulav", "4:1"), mn("Sukkah", "1:1")),
        "Annual; the sources are detailed and technical.",
        ("the structure and the materials", "the location of the sukkah", "the community's custom"),
        ("Do authorities differ on the roof and walls?",),
    ),
    _s(
        "sukkot-dwelling",
        "holidays",
        "sukkot",
        "P2",
        "What is the obligation to eat and dwell in the sukkah and who is exempt?",
        "dwell eat sukkah exempt",
        (
            oc("639:1"),
            oc("640:1"),
            mt("Shofar, Sukkah and Lulav", "6:5"),
            mt("Shofar, Sukkah and Lulav", "6:1"),
            mn("Sukkah", "2:9"),
        ),
        "Annual; the sources are compact.",
        (
            "the activity (eating, sleeping, other)",
            "the weather and location",
            "the person (adult, minor, woman)",
        ),
        ("Do communities differ on sleeping in the sukkah?",),
    ),
    _s(
        "sukkot-four-species",
        "holidays",
        "sukkot",
        "P2",
        "What are the four species taken on Sukkot and what are their basic requirements?",
        "four species lulav etrog",
        (
            oc("645:1"),
            oc("651:1"),
            mt("Shofar, Sukkah and Lulav", "7:5"),
            mt("Shofar, Sukkah and Lulav", "8:1"),
            mn("Sukkah", "3:1"),
        ),
        "Annual; the sources are technical and the detail is high.",
        ("each species and its quality", "the day (Shabbat or weekday)", "the community's custom"),
        ("Do communities differ on the manner of taking them?",),
    ),
    # ----- High Holidays and fasts --------------------------------------------------------------
    _s(
        "roshhashana-shofar",
        "holidays",
        "high-holidays",
        "P1",
        "What are the sources on the mitzvah of hearing the shofar on Rosh Hashanah?",
        "shofar Rosh Hashanah hearing",
        (
            mt("Shofar, Sukkah and Lulav", "1:1"),
            mt("Shofar, Sukkah and Lulav", "3:1"),
            oc("588:1"),
            oc("590:1"),
            mn("Rosh Hashanah", "3:7"),
        ),
        "Annual and widespread; the sources are standard.",
        (
            "the day (including Shabbat)",
            "the person (adult, minor, woman)",
            "the community's order of the blasts",
        ),
        ("Do communities differ on the order of the blasts?",),
    ),
    _s(
        "roshhashana-customs-foods",
        "holidays",
        "high-holidays",
        "P3",
        "What do the sources say about customary foods and symbolic practices on Rosh Hashanah?",
        "Rosh Hashanah customary foods",
        (oc("583:1"), oc("583:2")),
        "Widespread customs; they are customs, so scoping is by community.",
        ("the custom in question", "the community"),
        ("Which of these are customs of specific communities?",),
    ),
    _s(
        "yomkippur-five-afflictions",
        "holidays",
        "high-holidays",
        "P1",
        "What are the five afflictions (prohibitions) of Yom Kippur according to the sources (this question does not cover illness or other health circumstances)?",
        "Yom Kippur afflictions eating washing anointing",
        (mn("Yoma", "8:1"), oc("611:1"), oc("612:1"), oc("613:1")),
        "Annual; the Mishnah lists them, and the later sources are compact.",
        (
            "which prohibition",
            "the person (adult, minor)",
            "health circumstances are excluded: those require a rabbi directly",
        ),
        ("Do communities differ on any of the details?",),
    ),
    _s(
        "fast-days-minor",
        "holidays",
        "fasts",
        "P2",
        "What do the sources say about the minor fast days of the Jewish year (this question does not cover illness or other health circumstances)?",
        "fast days Gedaliah Tevet Tammuz Esther",
        (oc("549:1"), mn("Ta'anit", "4:6"), mt("Fasts", "5:5")),
        "Several times a year; the sources are brief.",
        (
            "which fast day",
            "the person (adult, minor)",
            "health circumstances are excluded: those require a rabbi directly",
        ),
        ("Do communities differ on the details of observance?",),
    ),
    _s(
        "repentance-basics",
        "holidays",
        "high-holidays",
        "P3",
        "What do the sources say about repentance (teshuvah) and its components?",
        "repentance teshuvah confession",
        (mt("Repentance", "2:1"), mt("Repentance", "2:9"), mt("Repentance", "1:1")),
        "Relevant around the High Holidays; the source is a well-known chapter of Rambam.",
        (
            "the aspect (confession, regret, forgiveness)",
            "the person's context is not part of this question",
        ),
        ("Do authorities differ on any of the components?",),
    ),
    # ----- Chanukah and Purim -------------------------------------------------------------------
    _s(
        "chanukah-lights",
        "holidays",
        "chanukah-purim",
        "P1",
        "What is the mitzvah of lighting Chanukah lights and how many are lit each night?",
        "Chanukah lights kindle each night",
        (
            oc("671:1"),
            mt("Scroll of Esther and Hanukkah", "4:1"),
            mt("Scroll of Esther and Hanukkah", "4:12"),
        ),
        "Annual and widespread; the sources are compact.",
        ("the night", "the community's custom on the number of lights", "who lights"),
        ("Do communities differ on how many lights each person lights?",),
    ),
    _s(
        "chanukah-blessings-timing",
        "holidays",
        "chanukah-purim",
        "P2",
        "What blessings are said at the Chanukah lighting and when are the lights lit?",
        "Chanukah blessings time lighting",
        (oc("676:1"), oc("672:1"), mt("Scroll of Esther and Hanukkah", "4:5")),
        "Annual and widespread.",
        (
            "the night (including the Shabbat evening)",
            "the time of lighting and the location",
            "the community's order of blessings",
        ),
        ("Do communities differ on the time of lighting?",),
    ),
    _s(
        "chanukah-placement",
        "holidays",
        "chanukah-purim",
        "P2",
        "Where are the Chanukah lights placed according to the sources?",
        "Chanukah lights placement entrance window",
        (oc("671:5"), oc("671:7"), oc("675:1")),
        "Annual; location varies by housing and community.",
        ("the dwelling type", "the community's custom (doorway or window)", "who lights"),
        ("Do communities differ on the placement?",),
    ),
    _s(
        "purim-megillah",
        "holidays",
        "chanukah-purim",
        "P1",
        "What is the mitzvah of reading the Megillah, at night and by day?",
        "reading the Megillah Purim",
        (
            oc("687:1"),
            oc("690:1"),
            oc("692:1"),
            mt("Scroll of Esther and Hanukkah", "1:1"),
            mn("Megillah", "2:4"),
        ),
        "Annual and widespread; the sources are well-known.",
        (
            "night or day reading",
            "the person (adult, minor, woman)",
            "the community's blessings and customs",
        ),
        ("Do communities differ on who may read for others?",),
    ),
    _s(
        "purim-mishloach-manot",
        "holidays",
        "chanukah-purim",
        "P2",
        "What do the sources say about sending portions (mishloach manot) on Purim?",
        "mishloach manot Purim portions",
        (oc("695:4"), mt("Scroll of Esther and Hanukkah", "2:15")),
        "Annual and widespread.",
        ("the items sent and the number of recipients", "the community's customs", "the person"),
        ("Do communities differ on what is sent?",),
    ),
    _s(
        "purim-matanot-laevyonim",
        "holidays",
        "chanukah-purim",
        "P2",
        "What do the sources say about gifts to the poor (matanot la'evyonim) on Purim?",
        "gifts to the poor Purim",
        (
            oc("694:1"),
            mt("Scroll of Esther and Hanukkah", "2:16"),
            mt("Scroll of Esther and Hanukkah", "2:17"),
        ),
        "Annual and widespread.",
        ("the amount and the recipients", "the time of giving", "the community's custom"),
        ("Do authorities differ on the minimum amount?",),
    ),
    # ----- Tisha B'Av and the Three Weeks; Shavuot ---------------------------------------------
    _s(
        "tishabav-restrictions",
        "holidays",
        "fasts",
        "P2",
        "What are the practices and restrictions of Tisha B'Av according to the sources (this question does not cover illness or other health circumstances)?",
        "Tisha B'Av fast restrictions",
        (oc("554:1"), oc("552:1"), oc("555:1"), mt("Fasts", "5:7")),
        "Annual; sources are well-known; application depends on circumstances.",
        (
            "which restriction",
            "the community's customs",
            "health circumstances are excluded: those require a rabbi directly",
        ),
        ("Do communities differ on the restrictions and their timing?",),
    ),
    _s(
        "nine-days-customs",
        "holidays",
        "fasts",
        "P2",
        "What do the sources say about the customs of the Nine Days (meat, wine, laundry, building)?",
        "Nine Days Av meat wine",
        (oc("551:1"), oc("551:9"), mt("Fasts", "5:6")),
        "Annual; customs vary by community.",
        (
            "the activity in question",
            "the community's customs and dates",
            "the reviewer's tradition",
        ),
        ("Do communities differ on the dates and on the activities included?",),
    ),
    _s(
        "three-weeks-customs",
        "holidays",
        "fasts",
        "P2",
        "What do the sources say about customs of the Three Weeks (music, haircuts, new clothing)?",
        "Three Weeks customs Tammuz Av",
        (oc("551:2"), oc("551:3"), oc("549:1")),
        "Annual; customs vary.",
        (
            "the activity in question",
            "the community's customs and dates",
            "the reviewer's tradition",
        ),
        ("Do communities differ on the activities and on the start and end dates?",),
    ),
    _s(
        "shavuot-customs",
        "holidays",
        "omer-shavuot",
        "P2",
        "What do the sources say about the customs of Shavuot?",
        "Shavuot customs",
        (oc("494:1"), oc("494:3")),
        "Annual; customs vary and the sources are brief.",
        ("the custom in question", "the community"),
        ("Which of these are customs of specific communities?",),
    ),
    # ----- Mourning and family ---------------------------------------------------------------
    _s(
        "mourning-shiva-basics",
        "everyday-practice",
        "mourning-family",
        "P2",
        "What are the main practices of the seven days of mourning (shiva) described in the sources?",
        "seven days of mourning practices",
        (yd("375:1"), yd("380:1"), yd("378:1"), mt("Mourning", "1:1"), mt("Mourning", "4:4")),
        "Needed by many families; individual cases need a rabbi, so this package asks only about the sources.",
        (
            "which practice (seating, washing, work, greetings)",
            "the community's customs",
            "general source layer only: no individual cases",
        ),
        ("Do communities differ on the practices?",),
    ),
    _s(
        "mourning-kaddish",
        "everyday-practice",
        "mourning-family",
        "P2",
        "What do the sources say about the mourner's Kaddish and how long it is recited?",
        "mourner Kaddish",
        (yd("376:4"), oc("132:2")),
        "Frequent; the sources describe the custom and its development.",
        ("the community's custom", "the period of recitation"),
        ("Do communities differ on the period and on who recites?",),
    ),
    _s(
        "mourning-comforting",
        "everyday-practice",
        "mourning-family",
        "P2",
        "What do the sources say about comforting mourners and visiting a house of mourning?",
        "comforting mourners visit",
        (yd("376:1"), yd("393:1"), yd("395:1"), yd("394:1")),
        "Widely relevant; the sources are compact.",
        ("the visit and its timing", "the community's custom", "the practice of speaking"),
        ("Do communities differ on the manner of comforting?",),
    ),
    _s(
        "mourning-yahrzeit",
        "everyday-practice",
        "mourning-family",
        "P2",
        "What do the sources say about observing the anniversary of a death (yahrzeit)?",
        "yahrzeit anniversary death",
        (yd("402:12"), yd("402:1")),
        "Widely observed; mostly custom, so scoping is by community.",
        ("the custom in question", "the community"),
        ("Which practices are customs of specific communities?",),
    ),
    _s(
        "visiting-the-sick",
        "everyday-practice",
        "mourning-family",
        "P1",
        "What do the sources say about the mitzvah of visiting the sick (this question does not concern medical decisions)?",
        "visiting the sick mitzvah",
        (yd("335:1"), yd("335:4")),
        "Widely applicable; the sources describe the practice, not medical decisions.",
        ("the setting of the visit", "the community's custom"),
        ("Do communities differ on the manner of visiting?",),
    ),
    _s(
        "barmitzvah-age",
        "everyday-practice",
        "life-cycle",
        "P2",
        "At what age do the sources treat a boy as obligated in the commandments, and how is it described?",
        "age of obligation boy thirteen",
        (mn("Niddah", "5:6"), mn("Niddah", "6:11"), mt("Marriage", "2:10"), mt("Marriage", "2:11")),
        "Frequently asked in families; the sources are brief.",
        (
            "the aspect (age, signs, customs)",
            "the community's customs",
            "the practice of marking the occasion",
        ),
        ("Do authorities and communities differ on how the age is determined?",),
    ),
    _s(
        "batmitzvah-age",
        "everyday-practice",
        "life-cycle",
        "P3",
        "At what age do the sources treat a girl as obligated in the commandments, and how is it described?",
        "age of obligation girl twelve",
        (mn("Niddah", "5:6"), mn("Niddah", "6:11"), mt("Marriage", "2:1"), mt("Marriage", "2:9")),
        "Frequently asked in families; practice and customs vary.",
        (
            "the aspect (age, signs, customs)",
            "the community's customs",
            "the practice of marking the occasion",
        ),
        (
            "Do authorities and communities differ on how the age is determined?",
            "Do communities differ on marking the occasion?",
        ),
    ),
    # ----- Interpersonal -----------------------------------------------------------------------
    _s(
        "lashon-hara-definition",
        "everyday-practice",
        "interpersonal",
        "P1",
        "What is lashon hara (derogatory speech) and which sources define it?",
        "lashon hara derogatory speech",
        (
            mt("Human Dispositions", "7:1"),
            mt("Human Dispositions", "7:2"),
            mt("Human Dispositions", "7:5"),
        ),
        "A daily-life topic of broad interest; the Rambam text is compact.",
        (
            "the kind of speech (true, false, neutral)",
            "the audience and the purpose",
            "the person and the relationship",
        ),
        ("Do authorities differ on the categories of prohibited speech?",),
        ("Chofetz Chaim (Sefer Chofetz Chaim)",),
    ),
    _s(
        "lashon-hara-exceptions",
        "everyday-practice",
        "interpersonal",
        "P2",
        "In what circumstances do the sources discuss exceptions to the prohibition of derogatory speech?",
        "exceptions derogatory speech",
        (
            mt("Human Dispositions", "7:4"),
            mt("Human Dispositions", "7:5"),
            mt("Human Dispositions", "6:7"),
            mt("Human Dispositions", "6:9"),
        ),
        "Common in real-life situations; this package asks only about the sources, since each case needs a rabbi.",
        ("the purpose", "the audience", "the authority the reviewer relies on"),
        ("Do authorities differ on whether a particular purpose creates an exception?",),
        ("Chofetz Chaim (Sefer Chofetz Chaim)",),
    ),
    _s(
        "lost-object-return",
        "everyday-practice",
        "interpersonal",
        "P1",
        "What are the obligations when a lost object is found?",
        "lost object return finder",
        (
            mn("Bava Metzia", "2:1"),
            mn("Bava Metzia", "2:5"),
            cm("259:1"),
            cm("260:1"),
            mt("Robbery and Lost Property", "11:12"),
        ),
        "A common ethical question with classical sources.",
        ("the object and its value", "the place found", "whether signs of ownership are present"),
        ("Do authorities differ on small-value or unmarked objects?",),
    ),
    _s(
        "lost-object-signs",
        "everyday-practice",
        "interpersonal",
        "P2",
        "How do the sources describe identifying the owner of a lost object?",
        "lost object signs owner identify",
        (
            mn("Bava Metzia", "2:7"),
            cm("262:1"),
            cm("267:1"),
            mt("Robbery and Lost Property", "15:1"),
        ),
        "Follows the previous question; the details are technical.",
        ("the object and its signs", "how the owner is identified", "the time and place"),
        ("Do authorities differ on what counts as a sign?",),
    ),
    _s(
        "honoring-parents",
        "everyday-practice",
        "interpersonal",
        "P1",
        "What does honouring and revering parents include according to the sources?",
        "honor revere parents",
        (yd("240:1"), yd("240:2"), yd("240:3"), mt("Rebels", "6:1"), mn("Peah", "1:1")),
        "Universal topic; the sources are rich but the basic text is compact. Individual family situations are not covered.",
        (
            "the activity in question",
            "the circumstances of the parent and child",
            "the community's customs",
        ),
        ("Do authorities differ on the limits of the obligation?",),
    ),
    _s(
        "tzedakah-obligation",
        "everyday-practice",
        "interpersonal",
        "P1",
        "What do the sources say about the obligation of tzedakah and who is obligated?",
        "tzedakah obligation charity",
        (yd("247:1"), yd("248:1"), mt("Gifts to the Poor", "7:1"), mt("Gifts to the Poor", "10:1")),
        "Universal; the sources are compact.",
        ("who is meant", "the kind of recipient", "the community's customs"),
        ("Do communities differ on the form of giving?",),
    ),
    _s(
        "tzedakah-amount",
        "everyday-practice",
        "interpersonal",
        "P2",
        "What do the sources say about how much to give to tzedakah, including a tenth or a fifth of income?",
        "amount of charity tenth fifth",
        (yd("249:1"), yd("250:1"), mt("Gifts to the Poor", "7:5")),
        "Widely asked; communities differ on practice.",
        (
            "the kind of income",
            "the person's situation is not part of this question",
            "the community's custom",
        ),
        ("Do communities differ on the practice of a tenth or a fifth?",),
    ),
    _s(
        "interpersonal-forgiveness",
        "everyday-practice",
        "interpersonal",
        "P2",
        "What do the sources say about asking forgiveness from a person one has wronged?",
        "asking forgiveness wronged",
        (mt("Repentance", "2:9"), oc("606:1"), mt("Human Dispositions", "6:6")),
        "Relevant around the High Holidays and daily life; the sources are compact.",
        (
            "the kind of wrong",
            "the time since",
            "the person's situation is not part of this question",
        ),
        ("Do authorities differ on how many times and in what manner?",),
    ),
    _s(
        "interpersonal-honest-business",
        "everyday-practice",
        "interpersonal",
        "P3",
        "What do the sources say about honesty in weights, measures and trade?",
        "honesty weights measures trade",
        (mt("Theft", "7:12"), cm("231:1")),
        "Relevant to business people; the sources are well-known.",
        ("the kind of transaction", "the parties", "the setting"),
        ("Do authorities differ on any of the details?",),
    ),
    _s(
        "bal-tashchit",
        "everyday-practice",
        "interpersonal",
        "P3",
        "What do the sources say about avoiding needless destruction (bal tashchit)?",
        "wasteful destruction fruit trees",
        (mt("Kings and Wars", "6:10"), mt("Kings and Wars", "6:8")),
        "A topic of broad interest; sources are compact.",
        ("the kind of destruction", "the purpose"),
        ("Do authorities differ on the scope?",),
    ),
    # ----- Tefillin, tzitzit, mezuzah -------------------------------------------------------------
    _s(
        "tefillin-times",
        "everyday-practice",
        "tefillin-tzitzit-mezuzah",
        "P1",
        "At what times of the day and week are tefillin worn?",
        "tefillin time morning Shabbat",
        (oc("30:1"), oc("31:1"), oc("37:1"), mt("Tefillin, Mezuzah and the Torah Scroll", "4:13")),
        "Daily for many; the source layer is compact.",
        ("the day (weekday, Shabbat, festival)", "the time of day", "the person"),
        ("Do communities differ on any of the details?",),
    ),
    _s(
        "tefillin-order",
        "everyday-practice",
        "tefillin-tzitzit-mezuzah",
        "P2",
        "What is the order of putting on arm and head tefillin and what blessings are said?",
        "tefillin order arm head blessing",
        (oc("25:5"), oc("25:1"), oc("27:1"), mt("Tefillin, Mezuzah and the Torah Scroll", "4:5")),
        "Daily for many; the order differs by community.",
        ("the arm and the community's custom", "the blessings said", "the person"),
        ("Do communities differ on the order, the arm and the blessings?",),
    ),
    _s(
        "tzitzit-obligation",
        "everyday-practice",
        "tefillin-tzitzit-mezuzah",
        "P1",
        "Which garments require tzitzit, and what do the sources say about the obligation?",
        "tzitzit garments obligation four corners",
        (oc("9:1"), oc("10:1"), oc("17:1"), mt("Fringes", "3:1"), mn("Menachot", "4:1")),
        "Daily for many; the source layer is classical.",
        ("the garment", "the person", "the time of day"),
        ("Do communities differ on the obligation of women?",),
    ),
    _s(
        "tzitzit-blessing",
        "everyday-practice",
        "tefillin-tzitzit-mezuzah",
        "P2",
        "What blessing and practice accompany putting on tzitzit?",
        "blessing tzitzit putting on",
        (oc("8:1"), oc("8:5"), oc("19:1"), oc("18:1")),
        "Daily for many; the sources are compact.",
        ("the garment (large or small)", "the time of day", "the community's custom"),
        ("Do communities differ on the practice?",),
    ),
    _s(
        "mezuzah-obligation",
        "everyday-practice",
        "tefillin-tzitzit-mezuzah",
        "P2",
        "Which doorways require a mezuzah and what do the sources say about its placement?",
        "mezuzah doorway obligation placement",
        (
            yd("285:1"),
            yd("286:1"),
            yd("287:1"),
            mt("Tefillin, Mezuzah and the Torah Scroll", "6:1"),
        ),
        "A common household question; the sources are detailed.",
        ("the room and doorway", "the building and who occupies it", "the community's custom"),
        ("Do authorities differ on the dimensions and on specific rooms?",),
    ),
    _s(
        "mezuzah-affixing",
        "everyday-practice",
        "tefillin-tzitzit-mezuzah",
        "P2",
        "What do the sources say about the blessing and the manner of affixing a mezuzah?",
        "affix mezuzah blessing slant",
        (yd("289:1"), yd("289:2"), mt("Tefillin, Mezuzah and the Torah Scroll", "5:4")),
        "A common household question; communities differ on details.",
        (
            "the doorway and the position",
            "the community's custom on angle and direction",
            "the blessing",
        ),
        ("Do communities differ on the angle and on the placement?",),
    ),
    # ----- Brit milah and conversion (source questions only) ------------------------------------
    _s(
        "brit-milah-timing",
        "everyday-practice",
        "brit-milah",
        "P2",
        "What do the sources say about the timing of circumcision on the eighth day (this question does not cover health circumstances)?",
        "circumcision eighth day",
        (yd("262:1"), yd("266:1"), mt("Circumcision", "1:1"), mn("Shabbat", "19:5")),
        "A source question for families; individual cases need a rabbi directly.",
        (
            "the day and its conditions",
            "the community's customs",
            "health circumstances are excluded: those require a rabbi directly",
        ),
        ("Do communities differ on any details of the timing?",),
    ),
    _s(
        "brit-milah-participants",
        "everyday-practice",
        "brit-milah",
        "P3",
        "What do the sources say about who performs the circumcision and the roles of the participants?",
        "circumcision mohel participants",
        (yd("264:1"), yd("265:1"), mt("Circumcision", "2:1"), mt("Circumcision", "3:1")),
        "A source question for families; practice varies.",
        ("which role", "the community's customs"),
        ("Do communities differ on the roles and their names?",),
    ),
    _s(
        "conversion-sources",
        "everyday-practice",
        "conversion",
        "P3",
        "Which traditional sources discuss the process of conversion to Judaism (this question is about the sources only and does not concern any individual)?",
        "conversion to Judaism sources",
        (
            yd("268:1"),
            mt("Forbidden Intercourse", "13:1"),
            mt("Forbidden Intercourse", "14:1"),
            "Yevamot 47a:1",
        ),
        "A source-orientation question; individual conversions are handled only by a rabbinical court.",
        ("the aspect (acceptance, circumcision, immersion, court)", "the reviewer's tradition"),
        ("Do authorities differ on the requirements or on how they are applied?",),
    ),
    _s(
        "conversion-immersion-court",
        "everyday-practice",
        "conversion",
        "P3",
        "What do the traditional sources say about the immersion and the court's role in conversion (this question is about the sources only and does not concern any individual)?",
        "conversion immersion court",
        (yd("268:2"), mt("Forbidden Intercourse", "13:4"), "Yevamot 47b:1"),
        "A source-orientation question; individual conversions are handled only by a rabbinical court.",
        ("the aspect (immersion, court, acceptance)", "the reviewer's tradition"),
        ("Do authorities differ on the role of the court?",),
    ),
)


def all_specs() -> list[Spec]:
    """Phase 2 specs (with their Phase 3 metadata) followed by the Phase 3 additions."""
    old: list[Spec] = []
    for cid, topic, question, query, anchors in SPECS:
        area, tier, why, circ, diff = _OLD_META[cid]
        old.append(Spec(cid, topic, area, tier, question, query, anchors, why, circ, diff))
    return [*old, *NEW_SPECS]


# ---- sections of the index that are not generated from the specs --------------------------------
NOT_SUITABLE: tuple[tuple[str, str], ...] = (
    (
        "Emergencies and anything touching life or health",
        "Pikuach nefesh, medical conditions, fasting or Shabbat observance while ill, pregnancy and birth, end-of-life decisions, medication, autopsy and organ donation.",
    ),
    (
        "Divorce and personal status",
        "Gittin, agunah and refusal cases, marriage eligibility, kohen/levi/mamzer status, yibbum and chalitzah, personal conversion cases.",
    ),
    ("Family purity", "Niddah, mikveh and any question about an individual couple."),
    (
        "A specific incident or unusual case (sheilah)",
        "A particular spill, mix-up or accident in a kitchen; whether a particular product, appliance or situation is permitted; anything that begins with personal facts.",
    ),
    (
        "Monetary disputes and business arrangements",
        "Claims between named parties, heter iska or interest arrangements for a person, partnership and employment disputes (a din Torah or a rabbi is needed).",
    ),
    (
        "Vows, oaths and their annulment",
        "Hatarat nedarim and anything involving an individual's own vow or oath.",
    ),
    (
        "Mourning and burial decisions for a named person",
        "Who counts as a mourner in a particular family, burial arrangements, timing disputes between family members. (General source questions are included as candidates; individual decisions are not.)",
    ),
    (
        "Anything needing a ruling on a person's own circumstances",
        "Any question that cannot be stated neutrally and generally without personal facts. The system refers these to a rabbi directly (see CONSTITUTION C09).",
    ),
)

METHOD_NOTES: tuple[str, ...] = (
    "Every package is a QUESTION plus retrieval-suggested source references. No package contains an answer or a ruling; `proposed_answer` is always null and the status is UNAPPROVED-CANDIDATE. A package cannot be loaded as an approved answer: approved answers exist only as signed entries in the reviewed library (`myrabbi.reviewed`), which refuses unsigned or synthetic entries in production.",
    "Priority tiers, the reasons for prioritising, circumstances, questions about areas of difference and suggested works are an engineer's suggestions and are UNVERIFIED. They are not claims about halakhah. Differences are posed as questions for the reviewer, not as findings.",
    "Suggested works are names only, listed alphabetically; the list is not a ranking and does not imply that any work is more authoritative than another.",
    "Evidence entries are the exact-reference anchors that were found in the local corpus (plus up to three lexical search hits). Relevance is UNVERIFIED. Editions on RIGHTS_HOLD are never used. Entries hold identifiers and a sha256 of the stored text only; no source text is republished.",
    "Anchors that were not found in the corpus were skipped and are listed in the sidecar and below; none was invented.",
    "The package `topic` is one of the six reviewer topics in `myrabbi.review.models.TOPICS` (unchanged, so existing tooling keeps working); topics without their own filter (for example mourning, interpersonal, tefillin/tzitzit/mezuzah, brit milah, conversion) use `everyday-practice` or `holidays`. The finer `area` is in the sidecar only.",
    "Section numbering of some works follows the stored edition and can differ from other printings (notably `Mishneh Torah, Forbidden Foods`, stored only in one edition family). The reviewer's source comparison shows every stored edition at a reference; licence labels are provider-asserted and UNVERIFIED.",
    "The natural-language retriever was NOT used to build these packages (it is still under development and its output is not deterministic across versions). Re-running `scripts/make_candidates.py` against the same corpus reproduces these files.",
)


def _evidence(hits: list[Hit], query: str) -> list[CandidateEvidence]:
    return [
        CandidateEvidence(
            ref=h.ref,
            version_title=h.version_title,
            language=h.language,
            license_label=h.license,
            text_sha256=hashlib.sha256(h.text.encode()).hexdigest(),
            retrieval_query=query,
        )
        for h in hits
    ]


class _ReadOnlyStore:
    """The one thing ``Retriever`` needs from a store: a connection. Opened read-only and
    immutable, so nothing here can write to (or even take a lock on) the 5 GB corpus."""

    def __init__(self, path: Path) -> None:
        uri = f"file:{path.resolve()}?mode=ro&immutable=1"
        self._db = sqlite3.connect(uri, uri=True)

    def raw(self) -> sqlite3.Connection:
        return self._db

    def close(self) -> None:
        self._db.close()


@dataclass(frozen=True)
class AnchorStatus:
    verified: tuple[str, ...]
    skipped: tuple[str, ...]


def build(
    corpus: Path, specs: list[Spec] | None = None
) -> tuple[list[CandidatePackage], list[str], dict[str, AnchorStatus]]:
    store = _ReadOnlyStore(corpus)
    try:
        r = Retriever(cast(LibraryStore, store))
        packages: list[CandidatePackage] = []
        report: list[str] = []
        status: dict[str, AnchorStatus] = {}
        for spec in specs if specs is not None else all_specs():
            ev: list[CandidateEvidence] = []
            seen: set[tuple[str, str]] = set()
            ok: list[str] = []
            skipped: list[str] = []
            for ref in spec.anchors:
                hits = r.lookup_ref(ref)
                if not hits:
                    skipped.append(ref)
                    report.append(f"{spec.cid}: anchor not in corpus (skipped): {ref}")
                    continue
                ok.append(ref)
                ev.extend(
                    e for e in _evidence(hits, f"ref:{ref}") if (e.ref, e.version_title) not in seen
                )
                seen.update((h.ref, h.version_title) for h in hits)
            status[spec.cid] = AnchorStatus(tuple(ok), tuple(skipped))
            found = r.search(spec.query, limit=3)
            ev.extend(
                e for e in _evidence(found, spec.query) if (e.ref, e.version_title) not in seen
            )
            if not ev:
                report.append(f"{spec.cid}: NO evidence found; candidate omitted")
                continue
            packages.append(make_package(spec, tuple(ev)))
        return packages, report, status
    finally:
        store.close()


def make_package(spec: Spec, evidence: tuple[CandidateEvidence, ...]) -> CandidatePackage:
    default = CandidatePackage.model_fields["reviewer_must_define"].default
    extra = tuple(f"specify this circumstance: {c}" for c in spec.circumstances)
    return CandidatePackage(
        candidate_id=spec.cid,
        topic=spec.topic,
        canonical_question=spec.question,
        retrieved_evidence=evidence,
        reviewer_must_define=(*default, *extra),
        notes=(
            f"Priority {spec.tier} (engineer opinion, UNVERIFIED). "
            "Generated question and evidence suggestions only. NOT reviewed. NOT an answer."
        ),
    )


def build_meta(specs: list[Spec], status: dict[str, AnchorStatus]) -> dict[str, Any]:
    """The sidecar, keyed by candidate id. Deterministic: order is (tier, area, id)."""
    ordered = sorted(specs, key=lambda s: (s.tier, s.area, s.cid))
    candidates: dict[str, Any] = {}
    for s in ordered:
        st = status.get(s.cid, AnchorStatus((), s.anchors))
        candidates[s.cid] = {
            "priority_tier": s.tier,
            "topic": s.topic,
            "area": s.area,
            "why_prioritized": f"ENGINEER OPINION, UNVERIFIED: {s.why}",
            "missing_circumstances": list(s.circumstances),
            "known_areas_of_difference_questions": list(s.differences),
            "suggested_authorities_and_works": list(s.works()),
            "suggested_works_note": _RANKING_NOTE,
            "reviewer_checklist": list(COMMON_CHECKLIST),
            "anchors": {
                "requested": list(s.anchors),
                "verified_in_corpus": list(st.verified),
                "skipped_not_in_corpus": list(st.skipped),
            },
        }
    return {
        "schema_version": 1,
        "status": "UNAPPROVED. Engineer suggestions for reviewers; every field is UNVERIFIED and carries no religious authority.",
        "tier_meaning": TIER_MEANING,
        "candidates": candidates,
    }


def _cell(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


def render_index(packages: list[CandidatePackage], meta: dict[str, Any]) -> str:
    cands: dict[str, Any] = meta["candidates"]
    by_id = {p.candidate_id: p for p in packages}
    tiers = Counter(c["priority_tier"] for c in cands.values())
    areas = Counter(c["area"] for c in cands.values())
    topics = Counter(c["topic"] for c in cands.values())
    lines = [
        "# Review candidate index",
        "",
        "<!-- GENERATED by scripts/make_candidates.py. DO NOT EDIT BY HAND. -->",
        "",
        f"**{len(by_id)} candidate packages. ALL are UNAPPROVED questions with retrieval-suggested sources. "
        "No rabbi has reviewed any of them and none contains an answer.** "
        "Tiers, reasons and suggestions below are engineer opinion and UNVERIFIED.",
        "",
        "## How to read this",
        "",
        *[f"* {n}" for n in METHOD_NOTES],
        "",
        "## Tiers",
        "",
        *[f"* **{t}** ({tiers[t]} candidates): {TIER_MEANING[t]}" for t in TIERS],
        "",
        "## Counts",
        "",
        "| Package topic (reviewer topic filter) | Candidates |",
        "|---|---|",
        *[f"| {t} | {n} |" for t, n in sorted(topics.items())],
        "",
        "| Area | Candidates |",
        "|---|---|",
        *[f"| {a} | {n} |" for a, n in sorted(areas.items())],
        "",
    ]
    verified = sum(len(c["anchors"]["verified_in_corpus"]) for c in cands.values())
    skipped_total = sum(len(c["anchors"]["skipped_not_in_corpus"]) for c in cands.values())
    lines += [
        f"Anchors requested: {verified + skipped_total}; found in the corpus: {verified}; "
        f"skipped (not found): {skipped_total}.",
        "",
    ]
    for t in TIERS:
        lines += [
            f"## {t} candidates",
            "",
            "| Id | Topic / area | Question | Evidence | Anchors found |",
            "|---|---|---|---|---|",
        ]
        for cid, c in cands.items():
            if c["priority_tier"] != t:
                continue
            p = by_id[cid]
            a = c["anchors"]
            n_req = len(a["requested"])
            lines.append(
                f"| `{cid}` | {c['topic']} / {c['area']} | {_cell(p.canonical_question)} | "
                f"{len(p.retrieved_evidence)} | {len(a['verified_in_corpus'])}/{n_req} |"
            )
        lines.append("")
    lines += [
        "## NOT suitable for packages: needs a rabbi directly",
        "",
        "These kinds of question are deliberately excluded. A package is a general source question that can be "
        "stated without personal facts; the following need a rabbi's personal ruling, or touch on emergencies.",
        "",
        *[f"* **{head}.** {body}" for head, body in NOT_SUITABLE],
        "",
        "## Anchors that were not found in the corpus (skipped, not invented)",
        "",
    ]
    any_skipped = False
    for cid, c in cands.items():
        for ref in c["anchors"]["skipped_not_in_corpus"]:
            lines.append(f"* `{cid}`: {ref}")
            any_skipped = True
    if not any_skipped:
        lines.append("* none")
    lines += [
        "",
        "## Regenerating",
        "",
        "`uv run python scripts/make_candidates.py` rewrites `data/review/candidates/*.json`, "
        "`data/review/candidate_meta.json` and this file from the specs in the script and the local corpus "
        "(opened read-only).",
        "",
    ]
    return "\n".join(lines)


def write_outputs(
    packages: list[CandidatePackage],
    status: dict[str, AnchorStatus],
    out: Path,
    meta_path: Path,
    index_path: Path,
) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.json"):
        old.unlink()
    for p in packages:
        (out / f"{p.candidate_id}.json").write_text(
            json.dumps(json.loads(p.model_dump_json()), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    built = {p.candidate_id for p in packages}
    meta = build_meta([s for s in all_specs() if s.cid in built], status)
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    index_path.write_text(render_index(packages, meta), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, default=Path("var/corpus/library.db"))
    ap.add_argument("--out", type=Path, default=Path("data/review/candidates"))
    ap.add_argument("--meta", type=Path, default=Path("data/review/candidate_meta.json"))
    ap.add_argument("--index", type=Path, default=Path("data/review/CANDIDATE_INDEX.md"))
    args = ap.parse_args(argv)
    if not args.corpus.exists():
        print(f"corpus not found: {args.corpus} (build it with scripts/ingest_library.py)")
        return 2
    packages, report, status = build(args.corpus)
    write_outputs(packages, status, args.out, args.meta, args.index)
    for line in report:
        print("NOTE:", line)
    total = sum(len(s.verified) + len(s.skipped) for s in status.values())
    found = sum(len(s.verified) for s in status.values())
    print(f"wrote {len(packages)} UNAPPROVED candidate packages to {args.out}")
    print(f"anchors found in corpus: {found}/{total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
