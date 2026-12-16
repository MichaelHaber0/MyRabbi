"""Review packages as the reviewer application sees them.

A package is a QUESTION plus material for the reviewer: exact source references with their text
(UNTRUSTED data), engineering/model DRAFT explanation components, and a PROPOSED scope. Nothing in
a package is an approval. Two on-disk formats are read:

* ``myrabbi-review-package-v1`` (this module's :class:`ReviewPackage`), and
* the existing ``CandidatePackage`` JSON of ``data/review/candidates`` (identifiers + hashes only;
  the text is looked up in the local library and checked against the recorded hash).
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from myrabbi.retrieval.engine import Retriever
from myrabbi.review.models import CandidatePackage
from myrabbi.sources.models import sha256_text

PACKAGE_FORMAT: Literal["myrabbi-review-package-v1"] = "myrabbi-review-package-v1"
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
TOPIC_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
HEBREW_RE = re.compile(r"[֐-׿]")
MAX_PACKAGE_FILE_BYTES = 2_000_000

Origin = Literal["model", "engineering"]
Integrity = Literal["unchecked", "hash-ok", "hash-mismatch", "text-unavailable"]


class DraftComponent(BaseModel):
    """One part of a DRAFT explanation. Always model- or engineering-written, never reviewed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: str = Field(default="explanation", min_length=1, max_length=40)
    origin: Origin = "model"
    generator: str = Field(default="", max_length=80)
    text: str = Field(min_length=1, max_length=6000)


class SourceRef(BaseModel):
    """A source the reviewer may cite. ``text`` is UNTRUSTED data (it may contain markup or
    instructions); it is only ever rendered escaped and never executed or obeyed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ref: str = Field(min_length=1, max_length=200)
    version_title: str = Field(min_length=1, max_length=300)
    language: str = Field(default="en", max_length=12)
    license_label: str = Field(default="", max_length=120)  # provider-asserted, UNVERIFIED
    text: str = Field(default="", max_length=30000)
    text_sha256: str = Field(default="", max_length=64)
    integrity: Integrity = "unchecked"


class ExceptionDraft(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str = Field(min_length=1, max_length=100)
    value: str = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=300)
    must_ask: bool = True


class ScopeDraft(BaseModel):
    """PROPOSED scope. May be incomplete; the reviewer edits it and the signed ``ScopeSpec`` is
    built (and validated) only on approval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    traditions: tuple[str, ...] = ()
    communities: tuple[str, ...] = ()
    primary_authorities: tuple[str, ...] = ()
    topic_authorities: tuple[str, ...] = ()
    required_customs: tuple[str, ...] = ()
    excluded_customs: tuple[str, ...] = ()
    required_circumstances: tuple[tuple[str, tuple[str, ...]], ...] = ()
    excluded_circumstances: tuple[tuple[str, str], ...] = ()
    exceptions: tuple[ExceptionDraft, ...] = ()
    authority_policy_version: str = Field(default="", max_length=100)


class ReviewPackage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    format: Literal["myrabbi-review-package-v1"] = PACKAGE_FORMAT
    package_id: str = Field(pattern=ID_RE.pattern)
    topic: str = Field(pattern=TOPIC_RE.pattern)
    language: str = Field(default="en", pattern=r"^[a-z]{2,3}$")
    question: str = Field(min_length=5, max_length=300)
    question_variants: tuple[str, ...] = ()
    sources: tuple[SourceRef, ...] = ()
    draft_components: tuple[DraftComponent, ...] = ()
    proposed_scope: ScopeDraft = ScopeDraft()
    reviewer_must_define: tuple[str, ...] = ()
    synthetic: bool = False  # DEMO/synthetic content; shown with a DEMO label everywhere
    notes: str = Field(default="", max_length=600)

    @property
    def all_variants(self) -> tuple[str, ...]:
        seen: dict[str, None] = {self.question: None}
        for v in self.question_variants:
            seen.setdefault(v, None)
        return tuple(seen)


def text_dir(text: str) -> Literal["rtl", "ltr"]:
    """Base direction of a passage: RTL when Hebrew letters dominate its letters."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "ltr"
    hebrew = sum(1 for c in letters if HEBREW_RE.match(c))
    return "rtl" if hebrew * 2 >= len(letters) else "ltr"


def _from_candidate(c: CandidatePackage, retriever: Retriever | None) -> ReviewPackage:
    sources: list[SourceRef] = []
    for e in c.retrieved_evidence:
        text = ""
        integrity: Integrity = "text-unavailable"
        if retriever is not None:
            hits = [h for h in retriever.lookup_ref(e.ref) if h.version_title == e.version_title]
            if hits:
                text = hits[0].text[:30000]
                integrity = (
                    "hash-ok" if sha256_text(hits[0].text) == e.text_sha256 else "hash-mismatch"
                )
        sources.append(
            SourceRef(
                ref=e.ref,
                version_title=e.version_title,
                language=e.language,
                license_label=e.license_label,
                text=text,
                text_sha256=e.text_sha256,
                integrity=integrity,
            )
        )
    return ReviewPackage(
        package_id=c.candidate_id,
        topic=c.topic,
        language="he" if HEBREW_RE.search(c.canonical_question) else "en",
        question=c.canonical_question,
        question_variants=c.question_variants,
        sources=tuple(sources),
        reviewer_must_define=c.reviewer_must_define,
        notes=c.notes[:600],
    )


def _check_integrity(pkg: ReviewPackage, retriever: Retriever | None) -> ReviewPackage:
    """Annotate sources of a native package with whether the stored text matches the library."""
    if retriever is None:
        return pkg
    out: list[SourceRef] = []
    for s in pkg.sources:
        hits = [h for h in retriever.lookup_ref(s.ref) if h.version_title == s.version_title]
        if not hits:
            out.append(s.model_copy(update={"integrity": "text-unavailable"}))
        else:
            ok = hits[0].text == s.text
            out.append(s.model_copy(update={"integrity": "hash-ok" if ok else "hash-mismatch"}))
    return pkg.model_copy(update={"sources": tuple(out)})


def load_packages(
    folder: Path, retriever: Retriever | None
) -> tuple[list[ReviewPackage], list[str]]:
    """Read every ``*.json`` package. A bad file never aborts loading: it is reported by FILE NAME
    only (never its content) so the reviewer/operator can fix it. Duplicate ids are refused."""
    packages: dict[str, ReviewPackage] = {}
    problems: list[str] = []
    if not folder.is_dir():
        return [], [f"{folder.name}: packages folder not found"]
    for p in sorted(folder.glob("*.json")):
        try:
            if p.stat().st_size > MAX_PACKAGE_FILE_BYTES:
                raise ValueError("file too large")
            obj = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(obj, dict) and "retrieved_evidence" in obj:
                pkg = _from_candidate(CandidatePackage.model_validate(obj), retriever)
            else:
                pkg = _check_integrity(ReviewPackage.model_validate(obj), retriever)
        except (OSError, ValueError, ValidationError) as exc:
            problems.append(f"{p.name}: {type(exc).__name__}")
            continue
        if pkg.package_id in packages:
            problems.append(f"{p.name}: duplicate package id")
            continue
        packages[pkg.package_id] = pkg
    return sorted(packages.values(), key=lambda x: x.package_id), problems


def parse_lines(raw: str, *, max_items: int = 50, max_len: int = 200) -> tuple[str, ...]:
    """Split a textarea/comma list into unique, trimmed, bounded items (control chars refused)."""
    items: dict[str, None] = {}
    for part in re.split(r"[\n,;]", raw.replace("\r", "")):
        s = " ".join(part.split())
        if not s:
            continue
        if len(s) > max_len or any(ord(c) < 32 for c in s):
            raise ValueError("item too long or contains control characters")
        items.setdefault(s, None)
    if len(items) > max_items:
        raise ValueError("too many items")
    return tuple(items)


def join_lines(items: Sequence[str]) -> str:
    return "\n".join(items)
