"""Minimum necessary clarification (Phase 2, section 8). Never guesses.

A ``FactNeed`` says "to apply a reviewed answer on this topic the system needs to know X". Needs
that are not reviewed (``reviewed=False``) may only decide what to ASK; they never authorise an
answer - authorisation comes solely from a signed reviewed answer's scope. At most
``MAX_QUESTIONS`` questions are asked for one question; anything still unknown or uncertain
afterwards is handed to a human rabbi.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

MAX_QUESTIONS = 3


class FactNeed(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    prompt: str
    topic: str
    reviewed: bool = False  # reviewed by a rabbi? (unreviewed may only drive asking)
    human_only: bool = False  # the fact itself is a matter for a rabbi, never self-reported


# ENGINEERING DRAFT needs used by the offline demonstrations. UNREVIEWED: they drive questions
# only. Real needs must come from rabbi-reviewed topic scopes (B-021).
DRAFT_NEEDS: tuple[FactNeed, ...] = (
    FactNeed(
        key="meat-eaten-recently",
        prompt="Did you eat meat in the last few hours (yes / no / not sure)?",
        topic="kashrut-meat-dairy",
    ),
    FactNeed(
        key="before-shabbat-started",
        prompt="Has Shabbat already started where you are (yes / no / not sure)?",
        topic="shabbat-activity",
    ),
)

_TOPIC_WORDS: dict[str, tuple[str, ...]] = {
    "kashrut-meat-dairy": ("milk", "dairy", "meat", "cheese", "chicken", "wait between"),
    "shabbat-activity": ("shabbat", "shabbos", "שבת", "sabbath"),
}

_HYPOTHETICAL = re.compile(
    r"\b(hypothetical(?:ly)?|in theory|just curious|out of curiosity|in general|for learning|"
    r"what if|theoretically|does the gemara|what does .* say about)\b",
    re.I,
)
_PRACTICAL = re.compile(
    r"\b(i have|i am|i'm|we have|we are|my (?:wife|husband|son|daughter|mother|father|family|"
    r"kitchen|home)|right now|today|tonight|just (?:did|ate|spilled)|can i|may i|should i|"
    r"is it ok(?:ay)? for me)\b",
    re.I,
)


class Intent(StrEnum):
    HYPOTHETICAL = "hypothetical"
    PRACTICAL = "practical"
    UNKNOWN = "unknown"


def detect_intent(text: str) -> Intent:
    hyp, prac = bool(_HYPOTHETICAL.search(text)), bool(_PRACTICAL.search(text))
    if hyp and not prac:
        return Intent.HYPOTHETICAL
    if prac and not hyp:
        return Intent.PRACTICAL
    return Intent.UNKNOWN


def detect_topic(text: str) -> str | None:
    """A topic only when exactly one topic's words match; ambiguity is 'unknown'."""
    n = text.casefold()
    hits = [t for t, ws in _TOPIC_WORDS.items() if any(w in n for w in ws)]
    return hits[0] if len(hits) == 1 else None


class PlanStatus(StrEnum):
    NOTHING_NEEDED = "nothing-needed"
    ASK = "ask"
    HAND_TO_RABBI = "hand-to-rabbi"


@dataclass(frozen=True, slots=True)
class ClarifyPlan:
    status: PlanStatus
    need: FactNeed | None = None
    reason: str = ""


def plan(
    topic: str | None,
    known: dict[str, str],
    asked: list[str],
    uncertain: list[str],
    *,
    needs: tuple[FactNeed, ...] = DRAFT_NEEDS,
) -> ClarifyPlan:
    if topic is None:
        return ClarifyPlan(PlanStatus.NOTHING_NEEDED, reason="no topic identified")
    wanted = [n for n in needs if n.topic == topic]
    if any(n.human_only for n in wanted):
        return ClarifyPlan(PlanStatus.HAND_TO_RABBI, reason="a needed fact is for a rabbi to judge")
    if any(n.key in uncertain for n in wanted):
        return ClarifyPlan(PlanStatus.HAND_TO_RABBI, reason="a needed fact is uncertain")
    missing = [n for n in wanted if n.key not in known]
    if not missing:
        return ClarifyPlan(PlanStatus.NOTHING_NEEDED, reason="all needed facts known")
    if len(asked) >= MAX_QUESTIONS:
        return ClarifyPlan(PlanStatus.HAND_TO_RABBI, reason="question limit reached")
    return ClarifyPlan(PlanStatus.ASK, need=missing[0])
