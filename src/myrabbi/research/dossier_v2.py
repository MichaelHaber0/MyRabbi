"""``ResearchDossierV2``: the record produced by the iterative research agent.

It COMPOSES the existing :class:`~myrabbi.research.model.Dossier` (every Dossier field is present,
and :meth:`ResearchDossierV2.to_dossier` yields one for the existing code-rendered text) and adds
per-stage records, rounds, hashed queries, evidence features and budget usage.

What it never holds: the question text, a query text, a model draft's text, or any rabbinic
ruling. Queries are 16-hex-digit hashes. Passage order is RETRIEVAL RELEVANCE ONLY
(``ordering_basis``); it is not a ranking of authorities.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from myrabbi.research.budget import BudgetUsage, Limit, ResearchBudget
from myrabbi.research.model import (
    Dossier,
    DossierPassage,
    EngineConcern,
    Mode,
    ReleaseCategory,
    StepRecord,
)
from myrabbi.research.model_roles import ConcernSeverity

SCHEMA_VERSION = "research-dossier/v2"
ORDERING_BASIS = "retrieval-relevance-only"  # NOT a ranking of authorities

AGENT_STEPS: tuple[str, ...] = (
    "01-understand-question",
    "02-identify-subject",
    "03-identify-requested-authority",
    "04-apply-profile-and-preferences",
    "05-identify-missing-circumstances",
    "06-generate-queries",
    "07-retrieve-primary-sources",
    "08-retrieve-commentaries",
    "09-retrieve-codified-halacha",
    "10-identify-recorded-disagreements",
    "11-gather-context-windows",
    "12-flag-exceptions-and-conditions",
    "13-search-contradictory-evidence",
    "14-assemble-dossier",
    "15-optional-model-draft",
    "16-adversarial-challenge",
    "17-claim-verification",
    "18-release-category",
)


class SourceKind(StrEnum):
    """What kind of text a passage is (a descriptive label, never a rank)."""

    PRIMARY = "primary"
    COMMENTARY = "commentary"
    CODIFIED = "codified"


class FoundVia(StrEnum):
    SEARCH = "search"
    EXPLICIT_REF = "explicit-ref"
    COMMENTARY_LINK = "commentary-link"
    BASE_LINK = "base-link"
    CODIFICATION_LINK = "codification-link"
    DISPUTE_COUNTERPART = "recorded-dispute-counterpart"
    CONTRADICTION_SEARCH = "contradiction-search"


class QueryKind(StrEnum):
    BASE = "base"
    SUB_QUESTION = "sub-question"
    AUTHORITY = "authority-specific"
    VARIANT_HEBREW = "variant-hebrew"
    VARIANT_LATIN = "variant-latin"  # English spelling / transliteration members of a group
    FOLLOWUP_REWRITE = "followup-rewrite"
    MODEL_SUGGESTED = "model-suggested"
    EXPANDED = "expanded"
    RELAXED = "relaxed"
    TIGHTENED = "tightened"
    CONTRADICTION = "contradiction"


class Strategy(StrEnum):
    INITIAL = "initial"
    EXPAND_CONCEPTS = "expand-concepts"
    COMMENTARY_OF_BASE = "commentary-of-best-base"
    BASE_OF_COMMENTARY = "base-of-best-commentary"
    RELAX = "relax"
    TIGHTEN = "tighten"


class StopReason(StrEnum):
    SUFFICIENT = "sufficient"
    NO_NEW_EVIDENCE = "no-new-evidence"
    NO_REFORMULATION = "no-reformulation-left"
    RESOURCE_LIMIT = "resource-limit"
    RETRIEVAL_ERROR = "retrieval-error"
    NOT_STARTED = "not-started"  # the question never reached retrieval


class QueryRecord(BaseModel):
    """A query that was issued. The query text is NOT kept, only a hash of it."""

    model_config = ConfigDict(frozen=True)

    query_sha16: str
    kind: QueryKind
    origin: Literal["deterministic", "model", "profile", "policy"] = "deterministic"
    round_no: int
    n_candidates: int
    top_coverage: float
    n_new_candidates: int
    error: bool = False


class RoundRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    round_no: int  # 1 = initial pass
    strategies: tuple[Strategy, ...]  # every strategy applied in this round
    n_queries: int
    n_direct_lookups: int
    n_new_passages: int
    sufficient: bool


class EvidenceFeatures(BaseModel):
    """Deterministic sufficiency inputs after a round. Retrieval features are as reported by the
    retriever (``NLResult.evidence``); the rest are counted from the gathered passages."""

    model_config = ConfigDict(frozen=True)

    round_no: int
    top_coverage: float
    top_score: float
    n_concepts: int
    n_matched_top: int
    margin: float
    n_passages: int
    n_independent_works: int
    n_primary: int
    n_commentary: int
    n_codified: int
    sufficient: bool
    unmet: tuple[str, ...] = ()  # codes of the sufficiency conditions not met


class PassageMeta(BaseModel):
    """Per-passage bookkeeping, aligned index-for-index with ``passages``."""

    model_config = ConfigDict(frozen=True)

    ref: str
    version_title: str
    work_id: str
    kind: SourceKind
    found_via: FoundVia
    found_round: int
    score: float | None = None  # retrieval score (relevance only); None = found by link/lookup
    coverage: float | None = None
    injection_flags: tuple[str, ...] = ()  # instruction-like content flagged (data, not command)


class CueFlag(BaseModel):
    """A cue phrase that MAY signal an exception/condition. A pointer for a human reviewer, never
    a conclusion. Offsets index the stored original text of ``ref``."""

    model_config = ConfigDict(frozen=True)

    ref: str
    version_title: str
    cue_id: str
    kind: str  # 'exception' | 'condition' | 'qualification' | 'other'
    start: int
    end: int
    in_context: bool = False  # found in a neighbouring segment, not in the passage itself
    origin: Literal["cue-table", "model-verified-span"] = "cue-table"


class ContradictionLead(BaseModel):
    """Something found by the dedicated contradiction pass. Only ``recorded-edge`` leads come
    from recorded graph edges; ``cue-search`` leads are retrieved by negation/alternative cues
    and are NOT evidence that any disagreement exists."""

    model_config = ConfigDict(frozen=True)

    ref: str
    how: Literal["recorded-edge", "cue-search"]


class UnverifiedComparison(BaseModel):
    """A model-suggested relation between two gathered passages. UNVERIFIED; the relation text
    is discarded and the pair never enters ``recorded_perspectives``."""

    model_config = ConfigDict(frozen=True)

    ref_a: str
    ref_b: str
    model_id: str


class Finding(BaseModel):
    """A result of the adversarial challenge. ``text`` is rendered by code from ``code``."""

    model_config = ConfigDict(frozen=True)

    code: str
    severity: ConcernSeverity
    source: Literal["engine", "critic"] = "engine"
    text: str = ""


class DraftVerification(BaseModel):
    """Claim verification of ONE internal model draft (the draft text is never stored)."""

    model_config = ConfigDict(frozen=True)

    model_id: str
    verified: bool
    dropped: bool
    reasons: tuple[str, ...] = ()
    n_quotes_checked: int = 0
    n_refs_checked: int = 0
    draft_sha256: str | None = None  # set only for a verified draft


class ModelAgreement(BaseModel):
    """Observation only. ``effect_on_release`` is always 'none' (ModelAgreementIsNotCorrectness)."""

    model_config = ConfigDict(frozen=True)

    role: Literal["explainer", "critic"]
    n_models: int
    agree: bool
    effect_on_release: Literal["none"] = "none"


class ResearchDossierV2(BaseModel):
    model_config = ConfigDict(frozen=True)

    schema_version: str = SCHEMA_VERSION
    # ---- Dossier-compatible fields -------------------------------------------------------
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
    needs_human_review: bool = True
    needed_facts: tuple[str, ...] = ()
    draft_sha256: str | None = None
    # ---- agent additions -----------------------------------------------------------------
    passage_meta: tuple[PassageMeta, ...] = ()
    ordering_basis: str = ORDERING_BASIS
    codified_refs: tuple[str, ...] = ()
    recorded_disputes: tuple[str, ...] = ()  # refs at the other end of recorded dispute edges
    requested_authorities: tuple[str, ...] = ()  # closed vocabulary keys, e.g. 'rashi'
    profile_digest: str = ""
    complete: bool = False  # True only when the sufficiency check passed
    stop_reason: StopReason = StopReason.NOT_STARTED
    rounds: tuple[RoundRecord, ...] = ()
    queries: tuple[QueryRecord, ...] = ()
    evidence: tuple[EvidenceFeatures, ...] = ()
    budget: ResearchBudget = ResearchBudget()
    usage: BudgetUsage = BudgetUsage()
    review_flags: tuple[CueFlag, ...] = ()
    contradiction_leads: tuple[ContradictionLead, ...] = ()
    unverified_comparisons: tuple[UnverifiedComparison, ...] = ()
    findings: tuple[Finding, ...] = ()
    draft_verifications: tuple[DraftVerification, ...] = ()
    agreements: tuple[ModelAgreement, ...] = ()

    @property
    def limit_hit(self) -> Limit | None:
        return self.usage.limit_hit

    def to_dossier(self) -> Dossier:
        """The existing Dossier view (rendered by ``research.engine.render_dossier``)."""
        return Dossier(
            mode=self.mode,
            category=self.category,
            steps=self.steps,
            passages=self.passages,
            commentary_refs=self.commentary_refs,
            recorded_perspectives=self.recorded_perspectives,
            policy_status=self.policy_status,
            policy_primary=self.policy_primary,
            policy_interpretive=self.policy_interpretive,
            gaps=self.gaps,
            concerns=self.concerns,
            needs_human_review=self.needs_human_review,
            needed_facts=self.needed_facts,
            draft_sha256=self.draft_sha256,
        )

    def release_view(self) -> dict[str, object]:
        """Everything release logic may depend on, and nothing a model's agreement can touch.
        Used to show that model agreement changes nothing (see ModelAgreementIsNotCorrectness)."""
        return {
            "category": self.category.value,
            "needs_human_review": self.needs_human_review,
            "gaps": self.gaps,
            "passages": [(p.ref, p.version_title) for p in self.passages],
            "findings": [(f.code, f.severity.value) for f in self.findings if f.source == "engine"],
            "complete": self.complete,
            "stop_reason": self.stop_reason.value,
        }
