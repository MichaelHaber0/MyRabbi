"""Records of the research pipeline. All text shown to users is rendered from these by code."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from myrabbi.classification.classes import QuestionClass


class Mode(StrEnum):
    TORAH_LEARNING = "torah-learning"
    HALACHIC_RESEARCH = "halachic-research"
    PRACTICAL_GUIDANCE = "practical-guidance"  # reviewed answers only


_PRACTICAL = frozenset(
    {
        QuestionClass.ROUTINE_PRACTICAL,
        QuestionClass.COMPLEX_PRACTICAL,
        QuestionClass.MINHAG,
        QuestionClass.PERSONAL_RELIGIOUS_RULING,
    }
)


def select_mode(qclass: QuestionClass, requested: Mode | None = None) -> Mode:
    """A practical question can never be downgraded into 'learning' by a request: the class
    decides. A user may ask for a *more* restrictive mode, never a less restrictive one."""
    if qclass in _PRACTICAL:
        return Mode.PRACTICAL_GUIDANCE
    if requested is Mode.PRACTICAL_GUIDANCE:
        return Mode.PRACTICAL_GUIDANCE
    if requested is not None:
        return requested
    if qclass in {QuestionClass.GENERAL_HALACHIC_EDUCATION, QuestionClass.DISPUTED_MATTER}:
        return Mode.HALACHIC_RESEARCH
    return Mode.TORAH_LEARNING


class PassageRole(StrEnum):
    """Role of a Gemara/commentary passage in its discussion. Assigned ONLY by a reviewed
    RoleBook entry; otherwise UNCLASSIFIED. We never infer roles from wording."""

    QUESTION = "question"
    ANSWER = "answer"
    OPINION = "opinion"
    OBJECTION = "objection"
    PROOF = "proof"
    REJECTED_OPINION = "rejected-opinion"
    CONCLUSION = "conclusion"
    NARRATIVE = "narrative"
    UNCLASSIFIED = "unclassified"


class StepStatus(StrEnum):
    DONE = "done"
    INCOMPLETE = "incomplete"  # ran but could not establish what it looks for
    SKIPPED = "skipped"


PIPELINE_STEPS: tuple[str, ...] = (
    "01-classify-and-select-mode",
    "02-determine-needed-facts",
    "03-resolve-authority-policy",
    "04-locate-explicit-references",
    "05-lexical-retrieval",
    "06-expand-context-windows",
    "07-collect-commentary-links",
    "08-assign-passage-roles",
    "09-collect-codifications-and-authorities",
    "10-collect-recorded-disagreements",
    "11-check-minhag-and-community-scope",
    "12-assess-completeness",
    "13-model-draft-and-critique",
    "14-determine-release-category",
)


class StepRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    status: StepStatus
    detail: str = ""  # counts / reasons only: never question text


class ReleaseCategory(StrEnum):
    RESEARCH_DOSSIER = "research-dossier"  # non-definitive; sources + gaps, "NOT GUIDANCE"
    NEEDS_INFO = "needs-info"
    ESCALATE = "escalate"
    ABSTAIN = "abstain"
    PRACTICAL_REQUIRES_REVIEWED_ANSWER = "practical-requires-reviewed-answer"


class DossierPassage(BaseModel):
    model_config = ConfigDict(frozen=True)

    ref: str
    version_title: str
    language: str
    license: str
    text: str  # exact stored text (untrusted content, rendered inside delimiters)
    role: PassageRole = PassageRole.UNCLASSIFIED
    role_reviewed: bool = False
    context_refs: tuple[str, ...] = ()  # adjacent segments consulted (before/after)
    matched_by: str = "lexical"  # 'explicit-ref' | 'lexical'


class EngineConcern(BaseModel):
    """A concern raised by the (untrusted) critic or by the engine's own checks. Concerns can
    only make a release MORE cautious."""

    model_config = ConfigDict(frozen=True)

    source: str  # 'engine' | 'critic'
    text: str


class Dossier(BaseModel):
    model_config = ConfigDict(frozen=True)

    mode: Mode
    category: ReleaseCategory
    steps: tuple[StepRecord, ...]
    passages: tuple[DossierPassage, ...] = ()
    commentary_refs: tuple[str, ...] = ()
    recorded_perspectives: tuple[tuple[str, str, str], ...] = ()  # (kind, other node, state)
    policy_status: str = "not-run"
    policy_primary: tuple[str, ...] = ()
    policy_interpretive: tuple[str, ...] = ()
    gaps: tuple[str, ...] = ()
    concerns: tuple[EngineConcern, ...] = ()
    needs_human_review: bool = False
    needed_facts: tuple[str, ...] = ()
    draft_sha256: str | None = None  # a model draft, if any, is kept ONLY as a hash
