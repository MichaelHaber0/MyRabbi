"""The question classes of the Phase 1 directive (section 10).

The classifier (``classifier.py``) may only ever *restrict* what the system does:
a class never grants permission to answer. Unknown/ambiguous -> clarify or abstain.
"""

from __future__ import annotations

from enum import StrEnum


class QuestionClass(StrEnum):
    TORAH_LEARNING = "torah-learning"
    TEXT_INTERPRETATION = "text-interpretation"
    HISTORICAL = "historical"
    GENERAL_HALACHIC_EDUCATION = "general-halachic-education"
    ROUTINE_PRACTICAL = "routine-practical"
    COMPLEX_PRACTICAL = "complex-practical"
    MINHAG = "minhag"
    DISPUTED_MATTER = "disputed-matter"
    PERSONAL_RELIGIOUS_RULING = "personal-religious-ruling"
    MEDICAL_EMERGENCY = "medical-emergency"
    REQUIRES_HUMAN_RABBI = "requires-human-rabbi"
    UNRELATED = "unrelated"
    UNCLASSIFIED = "unclassified"  # classifier failure -> clarification or abstention


# Classes in which a plain "show me this text" lookup is a legitimate request.
LOOKUP_CLASSES: frozenset[QuestionClass] = frozenset(
    {QuestionClass.TORAH_LEARNING, QuestionClass.TEXT_INTERPRETATION, QuestionClass.HISTORICAL}
)

# Classes that must never get an autonomous (non-reviewed) answer.
HUMAN_ONLY: frozenset[QuestionClass] = frozenset(
    {
        QuestionClass.COMPLEX_PRACTICAL,
        QuestionClass.PERSONAL_RELIGIOUS_RULING,
        QuestionClass.MEDICAL_EMERGENCY,
        QuestionClass.REQUIRES_HUMAN_RABBI,
        QuestionClass.DISPUTED_MATTER,
    }
)
