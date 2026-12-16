"""Synthetic fixtures for the learning tests. All text below is SYNTHETIC (not a real source)."""

from __future__ import annotations

from datetime import UTC, datetime

from myrabbi.learning.port import CommentaryRef, EditionInfo, Neighbours
from myrabbi.sources.license import LicensePolicy
from myrabbi.sources.models import Edition, Provenance, SourceSegment, sha256_text

ED_A = "Synthetic Ed A"
ED_B = "Synthetic Ed B"


def seg(
    ref: str,
    text: str,
    *,
    version_title: str = ED_A,
    license: str = "Public Domain",
    language: str = "en",
    work: str = "SynthWork",
) -> SourceSegment:
    return SourceSegment(
        ref=ref,
        work=work,
        text=text,
        edition=Edition(
            provider="test",
            version_title=version_title,
            version_source="synthetic://fixture",
            license=license,
            language=language,
        ),
        provenance=Provenance(
            fetched_at=datetime(2026, 1, 1, tzinfo=UTC),
            url="https://example.invalid/fixture",
            snapshot="fixture-v1",
            content_sha256=sha256_text(text),
        ),
    )


class FakePort:
    """In-memory ``SourcePort``. Editions are ordered lists of segments (stored order)."""

    def __init__(self, policy: LicensePolicy | None = None) -> None:
        self._policy = policy or LicensePolicy()
        self._eds: dict[str, list[SourceSegment]] = {}
        self._commentary: dict[str, list[CommentaryRef]] = {}
        self.fail = False
        self.calls = 0

    @property
    def policy(self) -> LicensePolicy:
        return self._policy

    def add(
        self,
        rows: list[tuple[str, str]],
        *,
        version_title: str = ED_A,
        license: str = "Public Domain",
        language: str = "en",
        work: str = "SynthWork",
    ) -> None:
        self._eds.setdefault(version_title, []).extend(
            seg(r, t, version_title=version_title, license=license, language=language, work=work)
            for r, t in rows
        )

    def add_commentary(self, ref: str, c: CommentaryRef) -> None:
        self._commentary.setdefault(ref, []).append(c)

    def editions(self, ref: str) -> tuple[EditionInfo, ...]:
        self.calls += 1
        if self.fail:
            raise RuntimeError("port down")
        out = []
        for title, segs in self._eds.items():
            for s in segs:
                if s.ref == ref:
                    out.append(
                        EditionInfo(
                            version_title=title,
                            language=s.edition.language,
                            license=s.edition.license,
                        )
                    )
        return tuple(out)

    def fetch(self, ref: str, version_title: str) -> SourceSegment | None:
        self.calls += 1
        if self.fail:
            raise RuntimeError("port down")
        return next((s for s in self._eds.get(version_title, []) if s.ref == ref), None)

    def neighbours(self, ref: str, version_title: str) -> Neighbours:
        refs = [s.ref for s in self._eds.get(version_title, [])]
        if ref not in refs:
            return Neighbours()
        i = refs.index(ref)
        return Neighbours(
            previous=refs[i - 1] if i > 0 else None,
            next=refs[i + 1] if i + 1 < len(refs) else None,
        )

    def commentary_refs(self, ref: str) -> tuple[CommentaryRef, ...]:
        return tuple(self._commentary.get(ref, ()))


CHUMASH_ROWS = [
    ("Genesis 1:1", "synthetic alpha beta gamma delta"),
    ("Genesis 1:2", "second synthetic sentence about widgets"),
    ("Genesis 1:3", "third synthetic sentence of this fixture"),
    ("Genesis 2:1", "fourth synthetic segment in a new chapter"),
    ("Genesis 2:2", "fifth synthetic segment ends here"),
]
MISHNAH_ROWS = [
    ("Mishnah Berakhot 1:1", "synthetic mishnah first paragraph words"),
    ("Mishnah Berakhot 1:2", "synthetic mishnah second paragraph words"),
    ("Mishnah Berakhot 2:1", "synthetic mishnah chapter two words"),
]
GEMARA_ROWS = [
    ("Berakhot 2a:1", "synthetic gemara segment one on the first amud"),
    ("Berakhot 2a:2", "synthetic gemara segment two on the first amud"),
    ("Berakhot 2b:1", "synthetic gemara segment one on the second amud"),
    ("Berakhot 3a:1", "synthetic gemara segment one on the next daf"),
]
HALACHA_ROWS = [
    ("Synthetic Code, Part One 1:1", "synthetic code first seif of first siman"),
    ("Synthetic Code, Part One 1:2", "synthetic code second seif of first siman"),
    ("Synthetic Code, Part One 2:1", "synthetic code first seif of second siman"),
]


def full_port() -> FakePort:
    p = FakePort()
    p.add(CHUMASH_ROWS)
    p.add(MISHNAH_ROWS)
    p.add(GEMARA_ROWS)
    p.add(HALACHA_ROWS)
    return p
