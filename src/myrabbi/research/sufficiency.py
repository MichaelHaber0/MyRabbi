"""Deterministic sufficiency and abstention thresholds for the research agent.

STATUS: the numeric defaults are ENGINEERING DEFAULTS, UNCALIBRATED (D-060 found no usable
abstention signal in raw retrieval scores; these are conservative guesses, not measurements).
They can only be made STRICTER by configuration in this module's callers; they are never
loosened to raise an answer rate.

* ``Sufficiency``  decides whether another retrieval round is worth running.
* ``abstain_min_coverage`` / ``blocking_concept_fraction`` decide the final ABSTAIN. Passing
  them does not make an answer correct; it only means the dossier is worth showing to a human.
"""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict, Field


class Thresholds(BaseModel):
    model_config = ConfigDict(frozen=True)

    # --- sufficiency (stops the loop) ---
    min_top_coverage: float = Field(default=0.5, ge=0.0, le=1.0)
    min_independent_works: int = Field(default=2, ge=1)
    require_primary: bool = True
    require_commentary: bool = True
    # --- abstention (final) ---
    abstain_min_coverage: float = Field(default=0.25, ge=0.0, le=1.0)
    blocking_concept_fraction: float = Field(default=0.34, ge=0.0, le=1.0)


def assess(
    *,
    top_coverage: float,
    n_independent_works: int,
    n_primary: int,
    n_commentary: int,
    n_codified: int,
    thresholds: Thresholds,
) -> tuple[bool, tuple[str, ...]]:
    """(sufficient, unmet-condition codes). Codified halacha counts as 'a text that is not just a
    base text' only for the commentary condition when no commentary exists."""
    unmet: list[str] = []
    if top_coverage < thresholds.min_top_coverage:
        unmet.append("coverage-below-min")
    if n_independent_works < thresholds.min_independent_works:
        unmet.append("too-few-independent-works")
    if thresholds.require_primary and n_primary + n_codified == 0:
        unmet.append("no-primary-text")
    if thresholds.require_commentary and n_commentary == 0:
        unmet.append("no-commentary")
    return (not unmet), tuple(unmet)


def concept_cover(concepts: Iterable[frozenset[str]], doc_tokens: set[str]) -> tuple[int, int]:
    """(covered, total) for ``concepts`` (each a set of acceptable tokens) over passage tokens.

    A concept is covered when any of its tokens occurs in some passage, exactly or as a light
    inflection (Hebrew one-/two-letter clitic prefix; English shared stem of >= 4 letters)."""
    total = covered = 0
    for c in concepts:
        total += 1
        if any(_covers(t, doc_tokens) for t in c):
            covered += 1
    return covered, total


_HE_PREFIX = set("והבלמכש")


def _covers(term: str, doc: set[str]) -> bool:
    if term in doc:
        return True
    if "א" <= term[:1] <= "ת":
        return any(
            len(d) > len(term)
            and len(d) - len(term) <= 2
            and d.endswith(term)
            and d[0] in _HE_PREFIX
            for d in doc
        )
    stem = term[: max(4, len(term) - 2)]
    return len(term) >= 4 and any(d.startswith(stem) and len(d) <= len(term) + 3 for d in doc)
