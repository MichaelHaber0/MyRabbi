"""Transliteration "skeleton" keys: match Latin-script Hebrew/Aramaic to Hebrew-script words.

A key is the consonant skeleton of a word under a deliberately lossy sound-class map, so that
``halacha``, ``halakha``, ``halakhah`` and the Hebrew word for it all share one key. The map is a
*recall* device only: it conflates many distinct words, therefore the retrieval layer uses its
output as low-weight candidate expansion and never as evidence of meaning (see DECISIONS D-065).

The Hebrew side expects *search-normalised* text (final letters folded, points removed), i.e. the
output of ``myrabbi.hebrew.normalize.search_form``.
"""

from __future__ import annotations

from itertools import product

# Hebrew letter -> sound class. "" = dropped (matres lectionis / gutturals). Two classes in a
# tuple mean the letter may be romanised either way (e.g. chet as kh or h).
_HE: dict[str, str | tuple[str, ...]] = {
    "א": "",  # alef
    "ב": "B",  # bet / vet
    "ג": "G",
    "ד": "D",
    "ה": "H",  # he (dropped when word-final, see below)
    "ו": "",  # vav (consonantal only when word-initial, see below)
    "ז": "Z",
    "ח": ("K", "H"),  # chet
    "ט": "T",
    "י": "",  # yod (consonantal only when word-initial)
    "כ": "K",
    "ל": "L",
    "מ": "M",
    "נ": "N",
    "ס": "S",
    "ע": "",  # ayin
    "פ": "P",
    "צ": "Z",  # tsadi (tz / ts / z)
    "ק": "K",
    "ר": "R",
    "ש": "S",
    "ת": "T",
}
_FINAL_FOLD = str.maketrans({"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"})
_VOWELS = set("aeiou")
_MIN_KEY = 2


def _collapse(parts: list[tuple[str, ...]]) -> set[str]:
    keys: set[str] = set()
    for combo in product(*parts):
        out: list[str] = []
        for c in combo:
            if not out or out[-1] != c:
                out.append(c)
        keys.add("".join(out))
    return keys


def hebrew_keys(word: str) -> set[str]:
    """Skeleton keys for one Hebrew-script word (several when a letter is ambiguous)."""
    w = word.translate(_FINAL_FOLD)
    letters = [ch for ch in w if "א" <= ch <= "ת"]
    if not letters:
        return set()
    parts: list[tuple[str, ...]] = []
    last = len(letters) - 1
    for i, ch in enumerate(letters):
        if ch == "ו" and i == 0:  # initial vav: "va-", "ve-"
            parts.append(("B",))
        elif ch == "י" and i == 0:  # initial yod: "Yisrael"
            parts.append(("Y",))
        elif ch == "ה" and i == last and last > 0:
            continue  # final he is silent
        else:
            m = _HE.get(ch, "")
            if m == "":
                continue
            parts.append((m,) if isinstance(m, str) else m)
    keys = _collapse(parts) if parts else set()
    return {k for k in keys if len(k) >= _MIN_KEY}


_DIGRAPHS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("sch", ("S",)),
    ("tsch", ("S",)),
    ("sh", ("S",)),
    ("ch", ("K", "H")),
    ("kh", ("K", "H")),
    ("th", ("T",)),
    ("ts", ("Z",)),
    ("tz", ("Z",)),
    ("zh", ("Z",)),
    ("ph", ("P",)),
    ("ck", ("K",)),
    ("qu", ("K",)),
    ("gu", ("G",)),  # "guemara"
)
_SINGLE: dict[str, tuple[str, ...]] = {
    "b": ("B",),
    "v": ("B",),
    "w": ("B",),
    "f": ("P",),
    "p": ("P",),
    "d": ("D",),
    "g": ("G",),
    "j": ("Y",),
    "k": ("K",),
    "c": ("K",),
    "q": ("K",),
    "l": ("L",),
    "m": ("M",),
    "n": ("N",),
    "r": ("R",),
    "s": ("S",),
    "t": ("T",),
    "x": ("K",),
    "z": ("Z",),
    "h": ("H",),
}


def latin_keys(word: str) -> set[str]:
    """Skeleton keys for one Latin-script (romanised Hebrew/Aramaic or English) word."""
    w = "".join(ch for ch in word.casefold() if "a" <= ch <= "z")
    if not w:
        return set()
    parts: list[tuple[str, ...]] = []
    i = 0
    n = len(w)
    while i < n:
        ch = w[i]
        if ch in _VOWELS:
            i += 1
            continue
        matched = False
        for dg, cls in _DIGRAPHS:
            if w.startswith(dg, i):
                # "gu" only counts before e/i (guemara), otherwise 'g' then vowel 'u'
                if dg == "gu" and not (i + 2 < n and w[i + 2] in "ei"):
                    continue
                parts.append(cls)
                i += len(dg)
                matched = True
                break
        if matched:
            continue
        if ch == "y":
            if i == 0:
                parts.append(("Y",))
            i += 1
            continue
        if ch == "h" and i == n - 1 and i > 0:
            i += 1  # final h is silent (-ah, -ach handled by the 'ch' digraph above)
            continue
        if ch == "c" and i + 1 < n and w[i + 1] in "ei":
            parts.append(("S",))
            i += 1
            continue
        if ch == "s" and i == n - 1 and i > 0 and w[i - 1] in _VOWELS:
            parts.append(("S", "T"))  # Ashkenazi "-os" / "-us" for final tav
            i += 1
            continue
        parts.append(_SINGLE.get(ch, ()))
        i += 1
    parts = [p for p in parts if p]
    keys = _collapse(parts) if parts else set()
    return {k for k in keys if len(k) >= _MIN_KEY}
