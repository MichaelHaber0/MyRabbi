"""Work-name aliases, abbreviations and a coarse transliteration skeleton.

Alias entries map user spellings to a Sefaria *index title* (``work_id``). They are
conservative and unambiguous; entries are only usable if the work exists in the library
(callers check). The transliteration skeleton is a **suggestion generator only**: a match
must be confirmed with the user (clarification) and can never feed a verification layer.
"""

from __future__ import annotations

import re

from myrabbi.hebrew.normalize import search_form

# canonical Sefaria title -> accepted spellings (English variants + Hebrew + abbreviations)
_ALIASES: dict[str, tuple[str, ...]] = {
    "Genesis": ("Bereishit", "Bereshit", "Beresheet", "בראשית"),
    "Exodus": ("Shemot", "Shemos", "שמות"),
    "Leviticus": ("Vayikra", "ויקרא"),
    "Numbers": ("Bamidbar", "במדבר"),
    "Deuteronomy": ("Devarim", "דברים"),
    "Berakhot": ("Berachot", "Berachos", "Brachos", "Brakhot", "ברכות"),
    "Shabbat": ("Shabbos", "Shabbath", "שבת"),
    "Eruvin": ("Eiruvin", "Erubin", "עירובין"),
    "Pesachim": ("Pesochim", "פסחים"),
    "Yoma": ("יומא",),
    "Sukkah": ("Succah", "Sukkos", "סוכה"),
    "Beitzah": ("Beitza", "Betzah", "ביצה"),
    "Rosh Hashanah": ("Rosh Hashana", "ראש השנה"),
    "Taanit": ("Taanis", "Taanith", "תענית"),
    "Megillah": ("Megilla", "מגילה"),
    "Chagigah": ("Chagiga", "Hagigah", "חגיגה"),
    "Yevamot": ("Yevamos", "יבמות"),
    "Ketubot": ("Kesubos", "Ketuvot", "כתובות"),
    "Nedarim": ("נדרים",),
    "Nazir": ("נזיר",),
    "Sotah": ("Sota", "סוטה"),
    "Gittin": ("Gitin", "גיטין"),
    "Kiddushin": ("Kidushin", "קידושין"),
    "Bava Kamma": ("Bava Kama", "Baba Kama", "בבא קמא"),
    "Bava Metzia": ("Bava Metziah", "Baba Metzia", "בבא מציעא"),
    "Bava Batra": ("Bava Basra", "Baba Batra", "בבא בתרא"),
    "Sanhedrin": ("סנהדרין",),
    "Makkot": ("Makkos", "מכות"),
    "Shevuot": ("Shavuos", "Shevuos", "שבועות"),
    "Avodah Zarah": ("Avoda Zara", "Avodah Zara", "עבודה זרה"),
    "Horayot": ("Horayos", "הוריות"),
    "Zevachim": ("Zevachim", "זבחים"),
    "Menachot": ("Menachos", "מנחות"),
    "Chullin": ("Chulin", "Hullin", "חולין"),
    "Bekhorot": ("Bechoros", "Bechorot", "בכורות"),
    "Arakhin": ("Erachin", "Arachin", "ערכין"),
    "Temurah": ("Temura", "תמורה"),
    "Keritot": ("Kerisos", "Kereitot", "כריתות"),
    "Meilah": ("Me'ilah", "מעילה"),
    "Niddah": ("Nidda", "נדה", "נידה"),
    "Pirkei Avot": ("Pirkei Avos", "Avot", "Avos", "Ethics of the Fathers", "פרקי אבות", "אבות"),
    "Shulchan Arukh": (
        "Shulchan Aruch",
        "Shulkhan Arukh",
        "Shulchan Oruch",
        "Shulchan Arukh",
        "SA",
        "שולחן ערוך",
        "שלחן ערוך",
        'שו"ע',
    ),
    "Mishneh Torah": ("Rambam", "Yad HaChazakah", "Yad Hachazaka", "משנה תורה", 'רמב"ם'),
    "Mishnah Berurah": ("Mishna Berura", "Mishnah Brurah", "משנה ברורה", 'מ"ב'),
    "Arukh HaShulchan": ("Aruch Hashulchan", "Aruch HaShulchan", "ערוך השולחן"),
    "Magen Avraham": ("Magen Avrohom", "מגן אברהם", 'מג"א'),
    "Rashi": ('רש"י', "רשי"),
    "Tosafot": ("Tosfos", "Tosafos", "תוספות"),
}
# commentary prefix aliases (author -> Sefaria prefix used in "X on Y")
AUTHOR_ALIASES: dict[str, tuple[str, ...]] = {
    "Rashi": ('רש"י', "רשי", "Rashi"),
    "Ramban": ('רמב"ן', "Nachmanides", "Ramban"),
    "Rashba": ('רשב"א', "Rashba"),
    "Ritva": ('ריטב"א', "Ritva"),
    "Rosh": ('רא"ש', "Rosh"),
    "Rif": ('רי"ף', "Rif", "Alfasi"),
    "Tur": ("טור", "Tur", "Arba'ah Turim"),
    "Beit Yosef": ("בית יוסף", "Beit Yosef", "Beis Yosef"),
}

_INDEX: dict[str, str] = {}
for canon, names in _ALIASES.items():
    for n in (canon, *names):
        _INDEX[search_form(n)] = canon


def resolve_work_alias(name: str) -> str | None:
    """Exact (normalised) alias -> canonical title, or None. No fuzziness."""
    return _INDEX.get(search_form(name))


def alias_keys() -> list[str]:
    """Normalised aliases, longest first (for longest-prefix matching)."""
    return sorted(_INDEX, key=len, reverse=True)


# --- coarse transliteration skeleton (suggestions only) ----------------------------------

_HEB_SKEL = {
    "א": "",
    "ע": "",
    "ב": "b",
    "ג": "g",
    "ד": "d",
    "ה": "",
    "ו": "",
    "ז": "z",
    "ח": "x",
    "ט": "t",
    "י": "",
    "כ": "x",
    "ל": "l",
    "מ": "m",
    "נ": "n",
    "ס": "s",
    "פ": "p",
    "צ": "z",
    "ק": "k",
    "ר": "r",
    "ש": "s",
    "ת": "t",
}
_LAT_RULES = (
    (re.compile(r"(?<=[aeiou])s\b"), "t"),  # Ashkenazi -os / Sephardi -ot endings
    (re.compile(r"ch|kh|h"), "x"),
    (re.compile(r"[aeiouy']"), ""),
    (re.compile(r"ck|c|q"), "k"),
    (re.compile(r"ph|f"), "p"),
    (re.compile(r"[wv]"), "b"),
    (re.compile(r"tz|ts|tsa|z"), "z"),
    (re.compile(r"th"), "t"),
    (re.compile(r"(.)\1+"), r"\1"),
)


def skeleton(text: str) -> str:
    """Consonant skeleton of Hebrew or Latin-transliterated text. Lossy by design."""
    s = search_form(text)
    if any("א" <= c <= "ת" for c in s):
        s = "".join(_HEB_SKEL.get(c, c) for c in s)
        s = re.sub(r"(.)\1+", r"\1", s)
        return s.replace(" ", "")
    for pat, rep in _LAT_RULES:
        s = pat.sub(rep, s)
    return s.replace(" ", "")


def suggest_works(query: str, works: list[str]) -> list[str]:
    """Works whose skeleton equals the query skeleton. A *suggestion to confirm*, nothing more."""
    q = skeleton(query)
    if len(q) < 3:
        return []
    return [w for w in works if skeleton(w) == q]
