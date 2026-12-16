"""Reference shapes per track and purely arithmetic section navigation.

Refs are the library's canonical strings (``Genesis 1:1``, ``Mishnah Berakhot 1:1``,
``Berakhot 2a:1``, ``Shulchan Arukh, Orach Chayim 1:1``). Parsing is by strict regular expression;
anything else is not a valid ref for that track (fail closed). Which segment follows a segment is
NOT computed here (the stored order decides, via ``SourcePort.neighbours``); only the first segment
of the adjacent *section* is derived, and existence is then checked by the port.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

from myrabbi.learning.models import Track

CHUMASH_WORKS = ("Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy")
# "Mishnah Berurah" matches the Mishnah ref shape but is a halachic commentary, not a tractate.
NOT_A_TRACTATE = frozenset({"Mishnah Berurah"})

_CHUMASH = re.compile(
    r"^(?P<work>" + "|".join(CHUMASH_WORKS) + r") (?P<a>[1-9]\d{0,2}):(?P<b>[1-9]\d{0,2})$"
)
_MISHNAH = re.compile(r"^(?P<work>Mishnah [A-Z][A-Za-z' ]{1,60}) (?P<a>[1-9]\d?):(?P<b>[1-9]\d?)$")
_GEMARA = re.compile(
    r"^(?P<work>[A-Z][A-Za-z' ]{1,60}?) (?P<daf>[1-9]\d{0,2})(?P<amud>[ab])"
    r"(?::(?P<b>[1-9]\d{0,2}))?$"
)
_HALACHA = re.compile(
    r"^(?P<work>[A-Z][A-Za-z' ,]{1,80}?) (?P<a>[1-9]\d{0,3}):(?P<b>[1-9]\d{0,3})$"
)

EXAMPLES: dict[Track, str] = {
    Track.CHUMASH: "Genesis 1:1",
    Track.MISHNAH: "Mishnah Berakhot 1:1",
    Track.GEMARA: "Berakhot 2a:1",
    Track.HALACHA: "Shulchan Arukh, Orach Chayim 1:1",
}


class ParsedRef(BaseModel):
    """``major`` = chapter / daf / siman; ``amud`` only for Gemara; ``minor`` = verse / mishnah /
    segment / seif."""

    model_config = ConfigDict(frozen=True)

    track: Track
    work: str
    major: int
    amud: Literal["a", "b"] | None = None
    minor: int

    def canonical(self) -> str:
        if self.track is Track.GEMARA:
            return f"{self.work} {self.major}{self.amud}:{self.minor}"
        return f"{self.work} {self.major}:{self.minor}"

    def section_ref(self) -> str:
        if self.track is Track.GEMARA:
            return f"{self.work} {self.major}{self.amud}"
        return f"{self.work} {self.major}"

    def section_start(self) -> str:
        return self.model_copy(update={"minor": 1}).canonical()

    def next_section_start(self) -> str:
        if self.track is Track.GEMARA:
            if self.amud == "a":
                return f"{self.work} {self.major}b:1"
            return f"{self.work} {self.major + 1}a:1"
        return f"{self.work} {self.major + 1}:1"


def parse_ref(track: Track, ref: str, *, works: frozenset[str] | None = None) -> ParsedRef | None:
    """The parsed ref if ``ref`` is a valid, canonical reference for ``track``; else None.
    ``works`` optionally restricts the work/tractate/code."""
    ref = ref.strip()
    if len(ref) > 300 or not ref.isprintable():
        return None
    parsed: ParsedRef | None = None
    if track is Track.CHUMASH and (m := _CHUMASH.match(ref)):
        parsed = ParsedRef(track=track, work=m["work"], major=int(m["a"]), minor=int(m["b"]))
    elif track is Track.MISHNAH and (m := _MISHNAH.match(ref)):
        if m["work"] not in NOT_A_TRACTATE:
            parsed = ParsedRef(track=track, work=m["work"], major=int(m["a"]), minor=int(m["b"]))
    elif track is Track.GEMARA and (m := _GEMARA.match(ref)):
        parsed = ParsedRef(
            track=track,
            work=m["work"],
            major=int(m["daf"]),
            amud="a" if m["amud"] == "a" else "b",
            minor=int(m["b"] or 1),
        )
    elif track is Track.HALACHA and (m := _HALACHA.match(ref)):
        work = m["work"]
        if (
            work not in CHUMASH_WORKS and not work.startswith("Mishnah ")
        ) or work in NOT_A_TRACTATE:
            parsed = ParsedRef(track=track, work=work, major=int(m["a"]), minor=int(m["b"]))
    if parsed is None:
        return None
    if works is not None and parsed.work not in works:
        return None
    return parsed
