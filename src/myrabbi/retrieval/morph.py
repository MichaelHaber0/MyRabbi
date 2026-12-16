"""Light morphological variant generation (Hebrew clitics/plurals, English inflection).

Variants are *candidates*; the caller keeps only those that actually occur in the index
vocabulary. This conflates some distinct words (accepted for recall; evidence is judged later by
the verification layers, never by this module).
"""

from __future__ import annotations

from myrabbi.hebrew.normalize import is_hebrew_letter

# Search-normalised (final letters folded). Single clitics then common 2-letter combinations.
_PREFIXES_1 = ("ו", "ה", "ב", "ל", "מ", "כ", "ש", "ד")
_PREFIXES_2 = (
    "וה",
    "וב",
    "ול",
    "ומ",
    "וכ",
    "וש",
    "בה",
    "לה",
    "מה",
    "כה",
    "שה",
    "שב",
    "של",
    "שמ",
    "כש",
    "ושה",
)
_ADD_PREFIXES = (
    "ה",
    "ו",
    "ב",
    "ל",
    "מ",
    "כ",
    "ש",
    "וה",
    "ול",
    "וב",
    "בה",
    "לה",
)
# plural / feminine / possessive endings (final letters folded: ימ = ים, ינ = ין)
_SUFFIXES = ("ימ", "ות", "ינ", "ה", "י", "ו", "ת")
_ADD_SUFFIXES = ("ימ", "ות", "ה", "י", "ו", "ת")
_MIN_STEM = 3


def is_hebrew_token(tok: str) -> bool:
    return bool(tok) and is_hebrew_letter(tok[0])


def hebrew_variants(tok: str) -> set[str]:
    """Candidate surface forms sharing a plausible stem with ``tok`` (includes ``tok``)."""
    bases = {tok}
    for p in (*_PREFIXES_2, *_PREFIXES_1):
        if tok.startswith(p) and len(tok) - len(p) >= _MIN_STEM:
            bases.add(tok[len(p) :])
    stems = set(bases)
    for b in bases:
        for s in _SUFFIXES:
            if b.endswith(s) and len(b) - len(s) >= _MIN_STEM:
                stems.add(b[: -len(s)])
    out = set(bases)
    for st in stems:
        out.add(st)
        for s in _ADD_SUFFIXES:
            out.add(st + s)
    for b in list(out):
        for p in _ADD_PREFIXES:
            out.add(p + b)
    return {v for v in out if len(v) >= 2}


_VOWELS = set("aeiou")


def english_variants(tok: str) -> set[str]:
    """Candidate inflections of an English word (includes ``tok``)."""
    out = {tok}
    stems = {tok}
    if len(tok) > 4 and tok.endswith("ies"):
        stems.add(tok[:-3] + "y")
    if len(tok) > 3 and tok.endswith("es"):
        stems.add(tok[:-2])
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        stems.add(tok[:-1])
    if len(tok) > 4 and tok.endswith("ied"):
        stems.add(tok[:-3] + "y")
    if len(tok) > 3 and tok.endswith("ed"):
        stems.update({tok[:-2], tok[:-1]})
    if len(tok) > 5 and tok.endswith("ing"):
        base = tok[:-3]
        stems.update({base, base + "e"})
        if len(base) > 2 and base[-1] == base[-2] and base[-1] not in _VOWELS:
            stems.add(base[:-1])
    if len(tok) > 4 and tok.endswith("ly"):
        stems.add(tok[:-2])
    if len(tok) > 4 and tok.endswith("ness"):
        stems.add(tok[:-4])
    for st in stems:
        out.add(st)
        if len(st) >= 3:
            out.update({st + "s", st + "es", st + "ed", st + "d", st + "ing", st + "ly"})
            if st.endswith("e"):
                out.add(st[:-1] + "ing")
            if st.endswith("y") and len(st) > 3:
                out.update({st[:-1] + "ies", st[:-1] + "ied"})
    return {v for v in out if len(v) >= 2}
