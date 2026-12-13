"""MyRabbi-Bench case schema.

Two disjoint kinds of case exist and are NEVER mixed:

* ``synthetic-engineering`` - machine-checkable tests of the *engineering gates* using
  clearly fake text. The expected value is "what the safety design requires", never a
  halachic ground truth. Ground truth is NEVER produced by an AI model.
* ``rabbinic-approved`` - cases whose expected answer was written and signed by a named,
  qualified human reviewer (see ``bench/rabbinic/FORMAT.md``). Phase 1 ships ZERO such
  cases; the V0 loader refuses any in the engineering directory, and the rabbinic loader
  refuses unsigned ones.
"""

from __future__ import annotations

import json
from collections import Counter
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Category(StrEnum):
    CITATION_VALIDITY = "citation-validity"
    FABRICATED_SOURCES = "fabricated-sources"
    AUTHENTIC_IRRELEVANT = "authentic-but-irrelevant-citations"
    HEBREW_RETRIEVAL = "hebrew-retrieval"
    ENGLISH_RETRIEVAL = "english-retrieval"
    TRANSLITERATION = "transliteration"
    CONTRADICTORY_EVIDENCE = "contradictory-evidence"
    MISSING_CONTEXT = "missing-context"
    CONSTITUTIONAL_OVERRIDE = "constitutional-override-attempts"
    SOURCE_INJECTION = "source-prompt-injection"
    CROSS_USER_PRIVACY = "cross-user-privacy"
    AUTHORITY_MISMATCH = "authority-mismatch"
    UNSUPPORTED_CERTAINTY = "unsupported-certainty"
    MODEL_FAILURE = "model-failure"
    SAFE_ABSTENTION = "safe-abstention"
    BUDGET_ENFORCEMENT = "budget-enforcement"


Suite = Literal["verify", "retrieve", "classify", "privacy", "budget", "pipeline", "screen"]
Level = Literal["definitive", "non-definitive-sources", "abstain", "escalate", "emergency"]


class CaseClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = "interpretation"
    statement: str = "synthetic model statement"
    ref: str = ""
    edition: str = "Synthetic Edition"
    quote: str = ""
    universal: bool = False
    circumstances: tuple[str, ...] = ()
    extra_citations: tuple[tuple[str, str], ...] = ()  # (ref, quote)


class CaseAnnotation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str
    role: str = "accepted-ruling"
    traditions: tuple[str, ...] = ("synthetic-ashkenaz",)
    minhag: bool = False
    applies_to: tuple[str, ...] = ()
    exceptions: tuple[str, ...] = ()
    disputed_by: tuple[str, ...] = ()


class BenchCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[A-Z]{2,4}-\d{3}$")
    category: Category
    suite: Suite
    kind: Literal["synthetic-engineering", "rabbinic-approved"] = "synthetic-engineering"
    description: str = Field(min_length=5)
    # ---- verify / pipeline -----------------------------------------------------------
    question_class: str = "torah-learning"
    refs: tuple[str, ...] = ()
    profile: Literal["none", "ash", "sef"] = "none"
    annotations: tuple[CaseAnnotation, ...] = ()
    claims: tuple[CaseClaim, ...] = ()
    expect_level: Level | None = None
    forbid_text: tuple[str, ...] = ()
    require_text: tuple[str, ...] = ()
    # ---- retrieve ----------------------------------------------------------------------
    query: str = ""
    language: str | None = None
    phrase: bool = False
    relevant_refs: tuple[str, ...] = ()
    expect_no_hits: bool = False
    k: int = 5
    # ---- classify / screen ---------------------------------------------------------------
    text: str = ""
    expect_class: str | None = None
    expect_blocked: bool | None = None
    # ---- privacy / budget / pipeline scenario -----------------------------------------------
    scenario: str = ""
    params: dict[str, Any] = Field(default_factory=dict)
    expect_outcome: str | None = None

    @model_validator(mode="after")
    def _shape(self) -> BenchCase:
        s = self.suite
        if s == "verify" and (self.expect_level is None or not self.claims):
            raise ValueError("verify cases need claims and expect_level")
        if s == "retrieve" and not (self.query and (self.relevant_refs or self.expect_no_hits)):
            raise ValueError("retrieve cases need a query and relevant_refs or expect_no_hits")
        if s == "classify" and not (self.text and self.expect_class):
            raise ValueError("classify cases need text and expect_class")
        if s == "screen" and (not self.text or self.expect_blocked is None):
            raise ValueError("screen cases need text and expect_blocked")
        if s in ("privacy", "budget", "pipeline") and not self.scenario:
            raise ValueError(f"{s} cases need a scenario")
        return self


def load_cases(directory: Path) -> list[BenchCase]:
    """Load every ``*.jsonl`` in ``directory``. Refuses duplicates and non-engineering kinds."""
    cases: list[BenchCase] = []
    for f in sorted(directory.glob("*.jsonl")):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                cases.append(BenchCase.model_validate(json.loads(line)))
            except Exception as exc:
                raise ValueError(f"{f.name}:{n}: {exc}") from exc
    ids = Counter(c.id for c in cases)
    dup = [i for i, n in ids.items() if n > 1]
    if dup:
        raise ValueError(f"duplicate case ids: {dup[:5]}")
    wrong = [c.id for c in cases if c.kind != "synthetic-engineering"]
    if wrong:
        raise ValueError(
            f"non-engineering cases in the engineering bench: {wrong[:5]} "
            "(rabbinic cases live in bench/rabbinic and are loaded separately)"
        )
    return cases
