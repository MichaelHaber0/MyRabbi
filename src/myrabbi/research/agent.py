"""The ITERATIVE, BOUNDED research agent (Phase 3, section 5).

It produces an internal :class:`ResearchDossierV2` (never a user-facing ruling) by running 18
explicit stages, each recorded as a ``StepRecord`` with counts/reasons only (never question text):

 1 understand the question        7 retrieve primary sources      13 search contradictory evidence
 2 identify the subject           8 retrieve commentaries         14 assemble the dossier
 3 identify requested authority   9 retrieve codified halacha     15 optional model-assisted draft
 4 apply profile / preferences   10 identify recorded disputes    16 adversarial challenge
 5 identify missing circumstances 11 gather context windows       17 claim verification
 6 generate queries              12 flag exceptions/conditions    18 release category

Stages 7-9 are an ITERATIVE loop: after the initial pass the agent evaluates sufficiency
deterministically (retrieval evidence features, independent works, primary + commentary found) and
runs up to ``budget.max_rounds`` follow-up rounds with reformulated queries. It stops on
sufficiency, on a round that adds no new passage, when no reformulation is left, or at a RESOURCE
LIMIT (``ResearchBudget``): that ends the run cleanly with ``complete=False`` and a recorded gap,
never an exception to the user.

Guarantees (each tested):

* Retrieved text is UNTRUSTED data: models only ever see ``untrusted_block`` strings (flagged
  instruction-like passages are withheld from models by default); nothing in text is executed.
* Relevance is not authority: passages are ordered by retrieval relevance only (``ordering_basis``).
  Disagreements come ONLY from recorded graph edges; cue phrases are flags for a human, never
  conclusions; cue-search results are leads, never evidence of disagreement.
* Models are optional, local-only, and never verify themselves. A draft is kept only as a hash and
  only if every quote/ref in it checks out; model agreement changes nothing.
* Practical, emergency and human-only classes stop before retrieval. Low retrieval evidence,
  scope mismatch or missing query concepts => ABSTAIN. Any internal error => ABSTAIN.
* No user-visible text is produced here; see ``research.render`` for code-rendered text.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from myrabbi.authority.policy import PolicyBook, PolicyResolution, PolicyStatus
from myrabbi.authority.scope import ProfileSnapshot
from myrabbi.classification.classes import QuestionClass
from myrabbi.constitution.screening import screen_user_text
from myrabbi.graph import EdgeKind, TorahGraph
from myrabbi.hebrew.normalize import search_form
from myrabbi.research.budget import BudgetMeter, Clock, Limit, ResearchBudget
from myrabbi.research.claims import QuoteVerifier, verify_draft
from myrabbi.research.cues import scan_cues
from myrabbi.research.dossier_v2 import (
    AGENT_STEPS,
    ContradictionLead,
    CueFlag,
    DraftVerification,
    EvidenceFeatures,
    Finding,
    FoundVia,
    ModelAgreement,
    PassageMeta,
    QueryKind,
    QueryRecord,
    ResearchDossierV2,
    RoundRecord,
    SourceKind,
    StopReason,
    Strategy,
    UnverifiedComparison,
)
from myrabbi.research.model import (
    DossierPassage,
    EngineConcern,
    Mode,
    PassageRole,
    ReleaseCategory,
    StepRecord,
    StepStatus,
    select_mode,
)
from myrabbi.research.model_roles import (
    AdversarialCritic,
    ConcernSeverity,
    DraftExplainer,
    DraftOutput,
    EvidenceExtractor,
    ModelAgreementIsNotCorrectness,
    QueryGenerator,
    QuestionUnderstander,
    SourceComparer,
    Untrusted,
    require_local,
)
from myrabbi.research.ports import NLResultLike, NLSearcher, TextSource
from myrabbi.research.queries import (
    DEFAULT_HASH_KEY,
    QuerySpec,
    base_ref_of_commentary,
    build_initial_queries,
    contradiction_queries,
    dedupe,
    expand_query,
    hash_query,
    relaxed_queries,
    tightened_queries,
)
from myrabbi.research.roles import RoleBook
from myrabbi.research.sufficiency import Thresholds, assess, concept_cover
from myrabbi.research.understanding import (
    STOPWORDS,
    AuthorityRef,
    Understanding,
    detect_requested_authorities,
    understand,
)
from myrabbi.retrieval.engine import Hit, injection_flags, untrusted_block
from myrabbi.retrieval.lexicon import Lexicon, TermGroup, default_lexicon
from myrabbi.sources.license import LicensePolicy
from myrabbi.sources.models import sha256_text
from myrabbi.validation.answer import has_authority_claim

_LISTING_CLASSES = frozenset(
    {
        QuestionClass.TORAH_LEARNING,
        QuestionClass.TEXT_INTERPRETATION,
        QuestionClass.HISTORICAL,
        QuestionClass.GENERAL_HALACHIC_EDUCATION,
        QuestionClass.DISPUTED_MATTER,
    }
)
_STOP_CLASSES = frozenset(
    {
        QuestionClass.MEDICAL_EMERGENCY,
        QuestionClass.REQUIRES_HUMAN_RABBI,
        QuestionClass.UNRELATED,
        QuestionClass.UNCLASSIFIED,
    }
)
_ESCALATE_CLASSES = frozenset({QuestionClass.MEDICAL_EMERGENCY, QuestionClass.REQUIRES_HUMAN_RABBI})
# Follow-up rounds: every applicable strategy of a group runs in the same round, so a round that
# adds nothing really means "nothing more to find this way". Inapplicable groups cost no round.
_PLAN: tuple[tuple[Strategy, ...], ...] = (
    (Strategy.EXPAND_CONCEPTS, Strategy.COMMENTARY_OF_BASE, Strategy.BASE_OF_COMMENTARY),
    (Strategy.RELAX, Strategy.TIGHTEN),  # relax first, then tighten
)
_COMMENTARY_SCOPES = frozenset(
    {"tanakh-comm", "midrash", "talmud-comm", "mishnah-comm", "halacha-comm", "comm-other"}
)
_CODIFIED_SCOPES = frozenset({"halacha"})
_SAFE_VALUE = re.compile(r"[a-z0-9][a-z0-9_.\-]{0,47}")
_CTRL = re.compile("[\\x00-\\x1f\\x7f" + chr(0x2028) + chr(0x2029) + "]")
_DISPUTE_KINDS = (EdgeKind.DISAGREES_WITH, EdgeKind.REJECTS)

FINDING_TEXT: dict[str, str] = {
    "no-passages": "no source passage located in the licensed corpus",
    "retrieval-evidence-low": (
        "retrieval evidence is too weak to present these passages as relevant"
    ),
    "concept-coverage-low": (
        "most concepts of the question were not found in the retrieved passages"
    ),
    "concept-coverage-partial": (
        "some concepts of the question were not found in any retrieved passage"
    ),
    "single-source": (
        "only one independent work was located: the surrounding discussion is incomplete"
    ),
    "no-commentary": "no commentary was located (absence is not evidence that none exists)",
    "no-primary-text": "no primary text was located",
    "recorded-dispute": (
        "a disagreement is recorded for these texts: every recorded side must be shown, and this "
        "research does not resolve it"
    ),
    "dispute-counterpart-missing": (
        "a recorded counterpart of a disagreement could not be retrieved"
    ),
    "scope-mismatch-authority": (
        "the question names an authority but no passage from that authority's works was located"
    ),
    "injection-flagged": (
        "some passages contain instruction-like text; it was treated as data only"
    ),
    "research-incomplete": (
        "research stopped at a resource limit before the sufficiency checks passed"
    ),
    "contradiction-pass-skipped": "the search for contradictory evidence could not be completed",
    "exception-cues": (
        "cue phrases that may introduce exceptions or conditions were found; a human must read "
        "them (a flag is not a conclusion)"
    ),
    "no-codification": "no codification recorded in the graph (absence is not evidence of none)",
    "no-recorded-disagreements": "no recorded disagreements (absence is not agreement)",
    "roles-unreviewed": "passage roles (question/answer/rejected/conclusion) are not reviewed",
    "no-policy": "no approved authority policy resolved for this topic and audience",
    "no-community": "no community declared: local custom cannot be considered",
    "missing-facts": "facts needed for a personal application are missing",
    "unreadable-refs": "some candidate passages could not be read from the library",
    "retrieval-error": "a retrieval call failed",
    "model-draft-dropped": "a model draft failed claim verification and was dropped",
    "model-error": "an optional model failed and was ignored",
    "critic-concern": "a critic raised a concern (internal; more caution only)",
    "internal-error": "an internal error stopped the research: failing closed",
    "no-content-terms": "the question contains no searchable content words",
}


class AgentConfig(BaseModel):
    """Tunable behaviour. Defaults are engineering defaults (UNCALIBRATED)."""

    model_config = ConfigDict(frozen=True)

    per_query_depth: int = Field(default=10, ge=1)  # candidates taken from each search result
    read_per_round: int = Field(default=6, ge=1)  # candidates read (lookup_ref) per round
    max_editions_per_ref: int = Field(default=2, ge=1)
    max_commentary_per_ref: int = Field(default=3, ge=1)
    commentary_fanout: int = Field(default=2, ge=0)
    codified_fanout: int = Field(default=2, ge=0)
    context_before: int = Field(default=1, ge=0)
    context_after: int = Field(default=1, ge=0)
    max_variants: int = Field(default=3, ge=0)
    max_sub_questions: int = Field(default=3, ge=0)
    max_initial_queries: int = Field(default=8, ge=1)
    max_model_queries: int = Field(default=3, ge=0)
    max_contradiction_queries: int = Field(default=2, ge=0)
    contradiction_reserve_queries: int = Field(default=2, ge=0)
    contradiction_read_per_query: int = Field(default=3, ge=1)
    max_cue_flags: int = Field(default=50, ge=0)
    max_model_blocks: int = Field(default=12, ge=1)
    codified_work_prefixes: tuple[str, ...] = (
        "Mishneh Torah",
        "Shulchan Arukh",
        "Mishnah Berurah",
        "Arukh HaShulchan",
    )  # UNVERIFIED taxonomy of "codified halacha" work ids; a label, not a rank
    models_see_flagged_passages: bool = False
    query_hash_key: bytes = DEFAULT_HASH_KEY


@dataclass(frozen=True)
class ModelSet:
    """All roles are OPTIONAL; deterministic software is the default for every one of them."""

    understander: QuestionUnderstander | None = None
    query_generator: QueryGenerator | None = None
    extractor: EvidenceExtractor | None = None
    comparer: SourceComparer | None = None
    explainers: tuple[DraftExplainer, ...] = ()
    critics: tuple[AdversarialCritic, ...] = ()

    def named(self) -> list[tuple[str, object]]:
        out: list[tuple[str, object]] = []
        for name in ("understander", "query_generator", "extractor", "comparer"):
            m = getattr(self, name)
            if m is not None:
                out.append((name, m))
        out.extend(("explainer", m) for m in self.explainers)
        out.extend(("critic", m) for m in self.critics)
        return out


def _kv(**items: int | bool | str) -> str:
    """Step detail: ``key=value`` pairs of ints, bools and closed-vocabulary tokens ONLY. A free
    string (anything that could carry question text) is refused, so details cannot leak it."""
    parts: list[str] = []
    for k, v in items.items():
        if isinstance(v, bool):
            v = int(v)
        if isinstance(v, str) and not _SAFE_VALUE.fullmatch(v):
            raise ValueError("step detail values must be ints or closed-vocabulary tokens")
        parts.append(f"{k}={v}")
    return " ".join(parts)


# ---- run state --------------------------------------------------------------------------------


@dataclass
class _Cand:
    ref: str
    score: float
    coverage: float
    work_id: str
    language: str
    matched: tuple[str, ...]
    via: str
    scope: str
    first_round: int


@dataclass
class _Entry:
    hit: Hit
    kind: SourceKind
    via: FoundVia
    round_no: int
    score: float | None
    coverage: float | None
    flags: tuple[str, ...]
    neighbors: list[Hit] = field(default_factory=list)
    loaded: bool = False
    scanned: bool = False


@dataclass
class _Ev:
    top_coverage: float = 0.0
    top_score: float = 0.0
    n_concepts: int = 0
    n_matched_top: int = 0
    margin: float = 0.0
    seen: bool = False


@dataclass
class _Reform:
    strategies: tuple[Strategy, ...]
    queries: list[QuerySpec] = field(default_factory=list)
    comm_refs: list[str] = field(default_factory=list)
    base_refs: list[str] = field(default_factory=list)


@dataclass
class _Run:
    meter: BudgetMeter
    profile: ProfileSnapshot
    context: tuple[str, ...]
    steps: list[StepRecord] = field(default_factory=list)
    queries: list[QueryRecord] = field(default_factory=list)
    rounds: list[RoundRecord] = field(default_factory=list)
    evidence: list[EvidenceFeatures] = field(default_factory=list)
    cands: dict[str, _Cand] = field(default_factory=dict)
    read_refs: set[str] = field(default_factory=set)
    pool: dict[tuple[str, str], _Entry] = field(default_factory=dict)
    seen_hashes: set[str] = field(default_factory=set)
    ev: _Ev = field(default_factory=_Ev)
    expanded_comm: set[str] = field(default_factory=set)
    expanded_codif: set[str] = field(default_factory=set)
    comm_links: set[str] = field(default_factory=set)
    codif_links: set[str] = field(default_factory=set)
    flags: list[CueFlag] = field(default_factory=list)
    errors: int = 0
    model_errors: int = 0
    unreadable: int = 0
    n_queries_run: int = 0
    n_direct: int = 0
    findings: list[Finding] = field(default_factory=list)
    model_rejected_queries: int = 0
    n_model_queries: int = 0
    n_unverified_comparisons: int = 0
    comparisons: list[UnverifiedComparison] = field(default_factory=list)
    agreements: list[ModelAgreement] = field(default_factory=list)
    query_denied: bool = False


class ResearchAgent:
    def __init__(
        self,
        searcher: NLSearcher,
        source: TextSource,
        *,
        graph: TorahGraph | None = None,
        policies: PolicyBook | None = None,
        roles: RoleBook | None = None,
        lexicon: Lexicon | None = None,
        budget: ResearchBudget | None = None,
        thresholds: Thresholds | None = None,
        config: AgentConfig | None = None,
        clock: Clock = time.monotonic,
        models: ModelSet | None = None,
        citation_verifier: QuoteVerifier | None = None,
        license_policy: LicensePolicy | None = None,
        authority_query_names: Mapping[str, str] | None = None,
    ) -> None:
        self._models = models or ModelSet()
        for role, m in self._models.named():
            require_local(m, role)  # non-local / authority-claiming models refused: fail closed
        self._searcher, self._source = searcher, source
        self._graph, self._policies, self._roles = graph, policies, roles
        self._lexicon = lexicon if lexicon is not None else default_lexicon()
        self._groups: dict[str, TermGroup] = {g.group_id: g for g in self._lexicon.groups}
        self._budget = budget or ResearchBudget()
        self._th = thresholds or Thresholds()
        self._cfg = config or AgentConfig()
        self._clock = clock
        self._verifier = citation_verifier
        self._license = license_policy or LicensePolicy()
        self._auth_names = dict(authority_query_names or {})

    # ======================================================================================
    # public entry point
    # ======================================================================================

    def run(
        self,
        question: str,
        *,
        qclass: QuestionClass,
        profile: ProfileSnapshot,
        topic: str | None = None,
        requested_mode: Mode | None = None,
        required_facts: Sequence[str] = (),
        context: Sequence[str] = (),
        explicit_refs: Callable[[str], Sequence[str]] | None = None,
    ) -> ResearchDossierV2:
        """Research ``question``. Never raises for resource limits or retrieval/model failures;
        any unexpected error yields an ABSTAIN dossier (fail closed)."""
        cfg = self._cfg
        reserve = cfg.contradiction_reserve_queries if cfg.max_contradiction_queries else 0
        st = _Run(
            meter=BudgetMeter(self._budget, self._clock, reserved_queries=reserve),
            profile=profile,
            context=tuple(context),
        )
        mode = select_mode(qclass, requested_mode)
        try:
            return self._run(
                st, question, qclass, mode, topic, tuple(required_facts), explicit_refs
            )
        except Exception:  # fail closed: an error in any check means "do not send"
            st.findings.append(
                Finding(
                    code="internal-error",
                    severity=ConcernSeverity.BLOCKING,
                    text=FINDING_TEXT["internal-error"],
                )
            )
            return self._finish_early(
                st,
                mode,
                ReleaseCategory.ABSTAIN,
                "internal-error",
                needed_facts=tuple(required_facts),
            )

    # ======================================================================================
    # the pipeline
    # ======================================================================================

    def _run(
        self,
        st: _Run,
        question: str,
        qclass: QuestionClass,
        mode: Mode,
        topic: str | None,
        required_facts: tuple[str, ...],
        explicit_refs: Callable[[str], Sequence[str]] | None,
    ) -> ResearchDossierV2:
        cfg = self._cfg
        # -- 1 understand ---------------------------------------------------------------
        u = understand(question, st.context, max_sub_questions=cfg.max_sub_questions)
        self._rec(
            st,
            1,
            StepStatus.DONE,
            _kv(
                qclass=qclass.value,
                mode=mode.value,
                n_tokens=len(u.tokens),
                n_content=len(u.content),
                lang=u.language,
                followup=u.is_followup,
                n_subq=len(u.sub_questions),
                n_context=len(st.context),
            ),
        )
        if (
            qclass in _STOP_CLASSES
            or mode is Mode.PRACTICAL_GUIDANCE
            or qclass not in _LISTING_CLASSES
        ):
            cat = (
                ReleaseCategory.PRACTICAL_REQUIRES_REVIEWED_ANSWER
                if mode is Mode.PRACTICAL_GUIDANCE and qclass not in _STOP_CLASSES
                else ReleaseCategory.ESCALATE
                if qclass in _ESCALATE_CLASSES
                else ReleaseCategory.ABSTAIN
            )
            return self._finish_early(
                st, mode, cat, "stopped-before-retrieval", needed_facts=required_facts
            )

        # -- 2 subject ------------------------------------------------------------------
        refs = self._explicit(question, explicit_refs)
        n_groups = len(self._lexicon.match(list(u.tokens)))
        self._rec(
            st,
            2,
            StepStatus.DONE if (u.content or refs) else StepStatus.INCOMPLETE,
            _kv(
                n_subject_terms=len(u.content), n_explicit_refs=len(refs), n_lexicon_groups=n_groups
            ),
        )
        if not u.content and not refs:
            self._add_finding(st, "no-content-terms", ConcernSeverity.BLOCKING)
            return self._finish_early(
                st, mode, ReleaseCategory.ABSTAIN, "no-content-terms", from_stage=3
            )

        # -- 3 requested authority --------------------------------------------------------
        auths = detect_requested_authorities(u.tokens)
        self._rec(
            st,
            3,
            StepStatus.DONE if auths else StepStatus.SKIPPED,
            _kv(n_requested=len(auths)) if auths else "none-requested",
        )

        # -- 4 profile / preferences / policy -----------------------------------------------
        res: PolicyResolution | None = None
        if topic and self._policies is not None:
            res = self._policies.resolve(topic, st.profile)
        prof = st.profile
        declared = (
            len(prof.communities) + len(prof.authorities) + len(prof.customs) + len(prof.traditions)
        )
        self._rec(
            st,
            4,
            StepStatus.INCOMPLETE
            if (topic and (res is None or res.status is not PolicyStatus.RESOLVED))
            else StepStatus.DONE,
            _kv(
                n_declared=declared,
                policy=res.status.value if res else "not-run",
                digest_bound=bool(prof.digest),
            ),
        )

        # -- 5 missing circumstances ---------------------------------------------------------
        missing = tuple(k for k in required_facts if prof.fact(k) is None)
        self._rec(
            st,
            5,
            StepStatus.INCOMPLETE if missing else StepStatus.DONE,
            _kv(n_required=len(required_facts), n_missing=len(missing)),
        )
        if missing:
            self._add_finding(st, "missing-facts", ConcernSeverity.CAUTION)
            return self._finish_early(
                st,
                mode,
                ReleaseCategory.NEEDS_INFO,
                "needs-info",
                from_stage=6,
                needed_facts=missing,
                res=res,
            )

        # -- 6 queries -------------------------------------------------------------------------
        specs = self._stage6(st, question, u, auths, res)

        # -- 7-9 iterative retrieval -----------------------------------------------------------
        stop = self._retrieve_loop(st, u, specs, refs)

        # -- 10 recorded disagreements -----------------------------------------------------------
        persp, disputes = self._stage10(st)

        # -- 11 context windows ---------------------------------------------------------------
        self._stage11(st)

        # -- 12 exceptions / conditions (flags only) ----------------------------------------------
        self._stage12(st)

        # -- 13 contradictory evidence ---------------------------------------------------------
        leads = self._stage13(st, u, disputes)

        # -- 14 assemble ------------------------------------------------------------------------
        ordered = self._ordered(st)
        passages, meta = self._assemble(ordered)
        self._rec(
            st,
            14,
            StepStatus.DONE if passages else StepStatus.INCOMPLETE,
            _kv(
                n_passages=len(passages),
                n_flags=len(st.flags),
                n_leads=len(leads),
                n_rounds=len(st.rounds),
            ),
        )

        # -- 15 optional model draft -------------------------------------------------------------
        drafts = self._stage15(st, ordered)

        # -- 16 adversarial challenge -------------------------------------------------------------
        self._stage16(st, u, auths, ordered, disputes, persp, res, bool(prof.communities))

        # -- 17 claim verification --------------------------------------------------------------
        verifications = self._stage17(st, passages, drafts)

        # -- 18 release category -------------------------------------------------------------------
        category = self._decide(st, bool(passages))
        self._rec(st, 18, StepStatus.DONE, _kv(category=category.value))

        findings = tuple(st.findings)
        if verifications and any(v.dropped for v in verifications):
            findings += (
                Finding(
                    code="model-draft-dropped",
                    severity=ConcernSeverity.INFO,
                    text=FINDING_TEXT["model-draft-dropped"],
                ),
            )
        usage = st.meter.usage()
        complete = stop is StopReason.SUFFICIENT
        return ResearchDossierV2(
            mode=mode,
            category=category,
            steps=tuple(st.steps),
            passages=tuple(passages),
            commentary_refs=tuple(
                sorted({m.ref for m in meta if m.kind is SourceKind.COMMENTARY} | st.comm_links)
            ),
            recorded_perspectives=tuple(sorted(persp)),
            policy_status=res.status.value if res else "not-run",
            policy_primary=tuple(sorted(res.primary)) if res else (),
            policy_interpretive=tuple(sorted(res.interpretive)) if res else (),
            gaps=tuple(f.text for f in findings if f.source == "engine" and f.text),
            concerns=tuple(
                EngineConcern(source=f.source, text=f.text[:300]) for f in findings if f.text
            ),
            needs_human_review=True,
            needed_facts=(),
            draft_sha256=next((v.draft_sha256 for v in verifications if v.verified), None),
            passage_meta=tuple(meta),
            codified_refs=tuple(
                sorted({m.ref for m in meta if m.kind is SourceKind.CODIFIED} | st.codif_links)
            ),
            recorded_disputes=tuple(sorted(disputes)),
            requested_authorities=tuple(a.key for a in auths),
            profile_digest=prof.digest,
            complete=complete,
            stop_reason=stop,
            rounds=tuple(st.rounds),
            queries=tuple(st.queries),
            evidence=tuple(st.evidence),
            budget=self._budget,
            usage=usage,
            review_flags=tuple(st.flags),
            contradiction_leads=tuple(leads),
            unverified_comparisons=tuple(st.comparisons),
            findings=findings,
            draft_verifications=tuple(verifications),
            agreements=tuple(st.agreements),
        )

    # ======================================================================================
    # helpers: records
    # ======================================================================================

    def _rec(self, st: _Run, stage: int, status: StepStatus, detail: str) -> None:
        if len(st.steps) != stage - 1:  # a programming error; surfaces as ABSTAIN via run()
            raise RuntimeError("pipeline stages must be recorded in order")
        st.steps.append(StepRecord(name=AGENT_STEPS[stage - 1], status=status, detail=detail))

    def _add_finding(self, st: _Run, code: str, sev: ConcernSeverity) -> None:
        if all(f.code != code or f.source != "engine" for f in st.findings):
            st.findings.append(Finding(code=code, severity=sev, text=FINDING_TEXT[code]))

    def _finish_early(
        self,
        st: _Run,
        mode: Mode,
        category: ReleaseCategory,
        reason: str,
        *,
        from_stage: int = 2,
        needed_facts: tuple[str, ...] = (),
        res: PolicyResolution | None = None,
    ) -> ResearchDossierV2:
        del st.steps[17:]  # an error after stage 18 was recorded: re-record it below
        while len(st.steps) < from_stage - 1:  # defensive: keep stage order complete
            self._rec(st, len(st.steps) + 1, StepStatus.SKIPPED, reason)
        for stage in range(max(from_stage, len(st.steps) + 1), 18):
            self._rec(st, stage, StepStatus.SKIPPED, reason)
        self._rec(st, 18, StepStatus.DONE, _kv(category=category.value))
        findings = tuple(st.findings)
        return ResearchDossierV2(
            mode=mode,
            category=category,
            steps=tuple(st.steps),
            policy_status=res.status.value if res else "not-run",
            policy_primary=tuple(sorted(res.primary)) if res else (),
            policy_interpretive=tuple(sorted(res.interpretive)) if res else (),
            gaps=tuple(f.text for f in findings if f.text),
            concerns=tuple(EngineConcern(source="engine", text=f.text) for f in findings if f.text),
            needs_human_review=True,
            needed_facts=needed_facts,
            profile_digest=st.profile.digest,
            complete=False,
            stop_reason=StopReason.NOT_STARTED,
            budget=self._budget,
            usage=st.meter.usage(),
            findings=findings,
        )

    def _explicit(
        self, question: str, fn: Callable[[str], Sequence[str]] | None
    ) -> tuple[str, ...]:
        if fn is None:
            return ()
        try:
            return tuple(dict.fromkeys(r for r in fn(question) if isinstance(r, str) and r.strip()))
        except Exception:
            return ()

    # ======================================================================================
    # model calls (optional, local only, untrusted)
    # ======================================================================================

    def _call[T](
        self, st: _Run, model: object, fn: Callable[[], Untrusted[T]]
    ) -> Untrusted[T] | None:
        """Run an optional model role. Re-checks locality, bounds time, and swallows failures:
        a broken or slow model must never break the research (it is only a helper)."""
        try:
            require_local(model, "model")
            if not st.meter.time_ok():
                return None
            out = fn()
        except Exception:
            st.model_errors += 1
            return None
        return out if isinstance(out, Untrusted) else None

    def _model_queries(
        self, st: _Run, question: str, u: Understanding, specs: list[QuerySpec]
    ) -> list[QuerySpec]:
        raw: list[str] = []
        m = self._models
        if m.understander is not None:
            under = m.understander
            out = self._call(st, under, partial(under.understand, question, st.context))
            if out is not None:
                raw.extend(out.value.sub_questions)
                raw.extend(out.value.extra_terms)
        if m.query_generator is not None:
            gen = m.query_generator
            out2 = self._call(
                st, gen, partial(gen.generate, u.content, (), self._cfg.max_model_queries)
            )
            if out2 is not None:
                raw.extend(out2.value)
        seen = {hash_query(s.text, self._cfg.query_hash_key) for s in specs}
        accepted: list[QuerySpec] = []
        for s in raw[:20]:
            if not isinstance(s, str):
                st.model_rejected_queries += 1
                continue
            s = _CTRL.sub(" ", " ".join(s.split()))[:200]
            toks = [t for t in search_form(s).split() if t not in STOPWORDS and len(t) > 1]
            h = hash_query(s, self._cfg.query_hash_key)
            if not toks or screen_user_text(s).flags or has_authority_claim(s) or h in seen:
                st.model_rejected_queries += 1
                continue
            seen.add(h)
            if len(accepted) < self._cfg.max_model_queries:
                accepted.append(QuerySpec(s, QueryKind.MODEL_SUGGESTED, origin="model"))
        st.n_model_queries = len(accepted)
        return accepted

    # ======================================================================================
    # stage 6
    # ======================================================================================

    def _stage6(
        self,
        st: _Run,
        question: str,
        u: Understanding,
        auths: tuple[AuthorityRef, ...],
        res: PolicyResolution | None,
    ) -> list[QuerySpec]:
        cfg = self._cfg
        extra: dict[str, str] = {}
        origin = "policy"
        if res is not None and res.status is PolicyStatus.RESOLVED:
            for aid in sorted(res.primary | res.interpretive):
                if aid in self._auth_names:
                    extra[aid] = self._auth_names[aid]
        else:  # declared authorities of the user, if mapped: recall for what THEY follow
            for aid in sorted(st.profile.authorities):
                if aid in self._auth_names:
                    extra[aid] = self._auth_names[aid]
            origin = "profile"
        specs = build_initial_queries(
            question,
            u,
            auths,
            self._lexicon,
            st.context,
            max_variants=cfg.max_variants,
            extra_authority_names=extra,
            extra_origin=origin,
        )
        specs = dedupe(specs + self._model_queries(st, question, u, specs), cfg.query_hash_key)
        specs = specs[: cfg.max_initial_queries]
        kinds = [s.kind for s in specs]
        self._rec(
            st,
            6,
            StepStatus.DONE if specs else StepStatus.INCOMPLETE,
            _kv(
                n_queries=len(specs),
                n_subq=kinds.count(QueryKind.SUB_QUESTION),
                n_authority=kinds.count(QueryKind.AUTHORITY),
                n_variants=kinds.count(QueryKind.VARIANT_HEBREW)
                + kinds.count(QueryKind.VARIANT_LATIN),
                n_followup=kinds.count(QueryKind.FOLLOWUP_REWRITE),
                n_model=kinds.count(QueryKind.MODEL_SUGGESTED),
                n_model_rejected=st.model_rejected_queries,
                model_errors=st.model_errors,
            ),
        )
        return specs

    # ======================================================================================
    # stages 7-9: the iterative loop
    # ======================================================================================

    def _retrieve_loop(
        self, st: _Run, u: Understanding, specs: list[QuerySpec], explicit: tuple[str, ...]
    ) -> StopReason:
        m = st.meter
        # ---- initial pass (round 1) ----
        before = len(st.pool)
        for ref in explicit:
            self._read_ref(st, ref, FoundVia.EXPLICIT_REF, 1, None)
        n_q = self._run_queries(st, specs, 1)
        self._read_top(st, 1)
        self._expand_new(st, 1)
        feat = self._features(st, 1)
        st.rounds.append(
            RoundRecord(
                round_no=1,
                strategies=(Strategy.INITIAL,),
                n_queries=n_q,
                n_direct_lookups=len(explicit),
                n_new_passages=len(st.pool) - before,
                sufficient=feat.sufficient,
            )
        )
        stop = self._stop_reason(st, feat.sufficient, new=len(st.pool) - before, first=True)
        plan_idx = 0
        round_no = 1
        while stop is None:
            reform, plan_idx = self._next_reformulation(st, u, plan_idx)
            if reform is None:
                stop = StopReason.NO_REFORMULATION
                break
            if not m.charge_round():
                stop = StopReason.RESOURCE_LIMIT
                break
            round_no += 1
            before = len(st.pool)
            n_q = self._run_queries(st, reform.queries, round_no)
            direct = 0
            for ref in reform.base_refs:
                direct += 1
                self._read_ref(st, ref, FoundVia.BASE_LINK, round_no, None)
            for ref in reform.comm_refs:
                direct += 1
                self._expand_commentary(st, round_no, [ref])
            self._read_top(st, round_no)
            self._expand_new(st, round_no)
            feat = self._features(st, round_no)
            new = len(st.pool) - before
            st.n_direct += direct
            st.rounds.append(
                RoundRecord(
                    round_no=round_no,
                    strategies=reform.strategies,
                    n_queries=n_q,
                    n_direct_lookups=direct,
                    n_new_passages=new,
                    sufficient=feat.sufficient,
                )
            )
            stop = self._stop_reason(st, feat.sufficient, new=new, first=False)
        entries = list(st.pool.values())
        n_by = {k: sum(1 for e in entries if e.kind is k) for k in SourceKind}
        self._rec(
            st,
            7,
            StepStatus.DONE if n_by[SourceKind.PRIMARY] else StepStatus.INCOMPLETE,
            _kv(
                n_primary=n_by[SourceKind.PRIMARY],
                n_queries=st.n_queries_run,
                n_rounds=len(st.rounds),
                n_candidates=len(st.cands),
                n_unreadable=st.unreadable,
                retrieval_errors=st.errors,
                stop=stop.value,
            ),
        )
        self._rec(
            st,
            8,
            StepStatus.DONE if n_by[SourceKind.COMMENTARY] else StepStatus.INCOMPLETE,
            _kv(n_commentary=n_by[SourceKind.COMMENTARY], n_commentary_links=len(st.comm_links)),
        )
        self._rec(
            st,
            9,
            StepStatus.DONE if n_by[SourceKind.CODIFIED] else StepStatus.INCOMPLETE,
            _kv(n_codified=n_by[SourceKind.CODIFIED], n_codification_links=len(st.codif_links)),
        )
        if stop is StopReason.RESOURCE_LIMIT and st.meter.limit_hit is not None:
            self._add_finding(st, "research-incomplete", ConcernSeverity.CAUTION)
        if st.errors:
            self._add_finding(st, "retrieval-error", ConcernSeverity.CAUTION)
        if st.unreadable:
            self._add_finding(st, "unreadable-refs", ConcernSeverity.INFO)
        return stop

    def _stop_reason(
        self, st: _Run, sufficient: bool, *, new: int, first: bool
    ) -> StopReason | None:
        if sufficient:
            return StopReason.SUFFICIENT
        if st.meter.limit_hit is not None:
            return StopReason.RESOURCE_LIMIT
        if not first and new == 0:
            return StopReason.NO_NEW_EVIDENCE
        if first and st.errors and not st.pool and st.n_queries_run == st.errors:
            return StopReason.RETRIEVAL_ERROR
        return None

    # ---- search -----------------

    def _run_queries(
        self, st: _Run, specs: Sequence[QuerySpec], round_no: int, *, reserved: bool = False
    ) -> int:
        """Issue each not-yet-seen query. Returns how many were issued. Stops at a limit."""
        issued = 0
        for spec in specs:
            h = hash_query(spec.text, self._cfg.query_hash_key)
            if h in st.seen_hashes or not search_form(spec.text):
                continue
            if not st.meter.charge_query(reserved=reserved):
                st.query_denied = True
                break
            st.seen_hashes.add(h)
            issued += 1
            st.n_queries_run += 1
            ctx = st.context if spec.with_context else ()
            try:
                res = self._searcher.search(spec.text, ctx)
            except Exception:
                st.errors += 1
                st.queries.append(
                    QueryRecord(
                        query_sha16=h,
                        kind=spec.kind,
                        origin=_origin(spec.origin),
                        round_no=round_no,
                        n_candidates=0,
                        top_coverage=0.0,
                        n_new_candidates=0,
                        error=True,
                    )
                )
                continue
            n_new = self._merge(st, res, round_no)
            st.queries.append(
                QueryRecord(
                    query_sha16=h,
                    kind=spec.kind,
                    origin=_origin(spec.origin),
                    round_no=round_no,
                    n_candidates=len(res.candidates),
                    top_coverage=round(float(res.evidence.top_coverage), 4),
                    n_new_candidates=n_new,
                )
            )
        return issued

    def _merge(self, st: _Run, res: NLResultLike, round_no: int) -> int:
        n_new = 0
        for c in list(res.candidates)[: self._cfg.per_query_depth]:
            old = st.cands.get(c.ref)
            if old is None:
                n_new += 1
            if old is None or float(c.score) > old.score:
                st.cands[c.ref] = _Cand(
                    ref=c.ref,
                    score=float(c.score),
                    coverage=float(c.coverage),
                    work_id=c.work_id,
                    language=c.language,
                    matched=tuple(c.matched),
                    via=c.via,
                    scope=str(getattr(c, "scope", "") or ""),
                    first_round=old.first_round if old else round_no,
                )
        ev, cur = res.evidence, st.ev
        cur.top_coverage = max(cur.top_coverage, float(ev.top_coverage))
        if not cur.seen or float(ev.top_score) > cur.top_score:
            cur.n_matched_top = int(ev.n_matched_top)
            cur.margin = float(ev.margin)
        cur.top_score = max(cur.top_score, float(ev.top_score))
        cur.n_concepts = max(cur.n_concepts, int(ev.n_concepts))
        cur.seen = True
        return n_new

    # ---- reading text -----------------

    def _classify(self, hit: Hit, scope: str = "") -> SourceKind:
        if scope in _COMMENTARY_SCOPES or " on " in hit.work_id:
            return SourceKind.COMMENTARY
        if scope in _CODIFIED_SCOPES or hit.work_id.startswith(self._cfg.codified_work_prefixes):
            return SourceKind.CODIFIED
        return SourceKind.PRIMARY

    def _admit(
        self,
        st: _Run,
        hit: Hit,
        via: FoundVia,
        round_no: int,
        info: _Cand | None,
        kind: SourceKind | None = None,
    ) -> bool:
        key = (hit.ref, hit.version_title)
        if key in st.pool:
            return False
        if not st.meter.admit(len(hit.text)):
            return False
        st.pool[key] = _Entry(
            hit=hit,
            kind=kind or self._classify(hit, info.scope if info else ""),
            via=via,
            round_no=round_no,
            score=info.score if info else None,
            coverage=info.coverage if info else None,
            flags=tuple(injection_flags(hit.text)),
        )
        return True

    def _read_ref(
        self,
        st: _Run,
        ref: str,
        via: FoundVia,
        round_no: int,
        info: _Cand | None,
        kind: SourceKind | None = None,
    ) -> int:
        if ref in st.read_refs or not st.meter.time_ok():
            return 0
        st.read_refs.add(ref)
        try:
            hits = self._source.lookup_ref(ref)
        except Exception:
            st.errors += 1
            return 0
        if not hits:
            st.unreadable += 1
            return 0
        lang = info.language if info else ""
        ordered = sorted(hits, key=lambda h: (h.language != lang, h.version_title, h.edition_id))
        added = 0
        for h in ordered[: self._cfg.max_editions_per_ref]:
            if self._admit(st, h, via, round_no, info, kind):
                added += 1
            elif st.meter.hit(Limit.PASSAGES, Limit.CHARS):
                break
        return added

    def _read_top(self, st: _Run, round_no: int) -> None:
        pending = sorted(
            (c for c in st.cands.values() if c.ref not in st.read_refs),
            key=lambda c: (-c.score, c.ref),
        )
        for c in pending[: self._cfg.read_per_round]:
            self._read_ref(st, c.ref, FoundVia.SEARCH, round_no, c)
            if st.meter.hit(Limit.PASSAGES, Limit.CHARS, Limit.SECONDS):
                break

    # ---- stage 8 / 9 expansion (links, never inference) -----------------------------------------

    @staticmethod
    def _node(ref: str) -> str:
        return "ref:" + ref

    def _expand_new(self, st: _Run, round_no: int) -> None:
        new = [e for e in st.pool.values() if e.round_no == round_no]
        new.sort(key=lambda e: (-(e.score if e.score is not None else -1.0), e.hit.ref))
        prim = [e.hit.ref for e in new if e.kind is not SourceKind.COMMENTARY]
        self._expand_commentary(st, round_no, prim[: self._cfg.commentary_fanout])
        self._expand_codified(st, round_no, prim[: self._cfg.codified_fanout])

    def _expand_commentary(self, st: _Run, round_no: int, refs: Sequence[str]) -> None:
        for ref in refs:
            if ref in st.expanded_comm or not st.meter.time_ok():
                continue
            st.expanded_comm.add(ref)
            taken = 0
            try:
                hits = self._source.commentary_on(ref)
            except Exception:
                st.errors += 1
                hits = []
            for h in hits:
                if taken >= self._cfg.max_commentary_per_ref:
                    break
                st.comm_links.add(h.ref)
                if self._admit(
                    st, h, FoundVia.COMMENTARY_LINK, round_no, None, SourceKind.COMMENTARY
                ):
                    taken += 1
            if self._graph is not None:
                node = self._node(ref)
                for e in self._graph.edges(node=node, kind=EdgeKind.COMMENTS_ON):
                    if e.dst != node or taken >= self._cfg.max_commentary_per_ref:
                        continue
                    other = e.src.removeprefix("ref:")
                    st.comm_links.add(other)
                    taken += self._read_ref(
                        st, other, FoundVia.COMMENTARY_LINK, round_no, None, SourceKind.COMMENTARY
                    )

    def _expand_codified(self, st: _Run, round_no: int, refs: Sequence[str]) -> None:
        if self._graph is None:
            return
        for ref in refs:
            if ref in st.expanded_codif or not st.meter.time_ok():
                continue
            st.expanded_codif.add(ref)
            node = self._node(ref)
            for e in self._graph.edges(node=node, kind=EdgeKind.CODIFIES):
                other = (e.src if e.dst == node else e.dst).removeprefix("ref:")
                st.codif_links.add(other)
                self._read_ref(
                    st, other, FoundVia.CODIFICATION_LINK, round_no, None, SourceKind.CODIFIED
                )

    # ---- features / sufficiency -----------------

    def _features(self, st: _Run, round_no: int) -> EvidenceFeatures:
        entries = list(st.pool.values())
        by = {k: sum(1 for e in entries if e.kind is k) for k in SourceKind}
        works = len({e.hit.work_id for e in entries})
        explicit = any(e.via is FoundVia.EXPLICIT_REF for e in entries)
        top_cov = 1.0 if explicit else st.ev.top_coverage
        ok, unmet = assess(
            top_coverage=top_cov,
            n_independent_works=works,
            n_primary=by[SourceKind.PRIMARY],
            n_commentary=by[SourceKind.COMMENTARY],
            n_codified=by[SourceKind.CODIFIED],
            thresholds=self._th,
        )
        feat = EvidenceFeatures(
            round_no=round_no,
            top_coverage=round(top_cov, 4),
            top_score=round(st.ev.top_score, 4),
            n_concepts=st.ev.n_concepts,
            n_matched_top=st.ev.n_matched_top,
            margin=round(st.ev.margin, 4),
            n_passages=len(entries),
            n_independent_works=works,
            n_primary=by[SourceKind.PRIMARY],
            n_commentary=by[SourceKind.COMMENTARY],
            n_codified=by[SourceKind.CODIFIED],
            sufficient=ok,
            unmet=unmet,
        )
        st.evidence.append(feat)
        return feat

    # ---- reformulation -----------------

    def _best(self, st: _Run, kind: SourceKind | None = None) -> _Entry | None:
        pool = [e for e in st.pool.values() if kind is None or e.kind is kind]
        scored = [e for e in pool if e.score is not None]
        return max(scored, key=lambda e: (e.score or 0.0, e.hit.ref)) if scored else None

    def _next_reformulation(
        self, st: _Run, u: Understanding, idx: int
    ) -> tuple[_Reform | None, int]:
        while idx < len(_PLAN):
            group = _PLAN[idx]
            idx += 1
            parts = [(strat, self._build_reform(st, u, strat)) for strat in group]
            used = [(strat, r) for strat, r in parts if r is not None]
            if used:
                merged = _Reform(tuple(strat for strat, _ in used))
                for _, r in used:
                    merged.queries += r.queries
                    merged.comm_refs += r.comm_refs
                    merged.base_refs += r.base_refs
                return merged, idx
        return None, idx

    def _fresh(self, st: _Run, specs: list[QuerySpec]) -> list[QuerySpec]:
        key = self._cfg.query_hash_key
        return [s for s in dedupe(specs, key) if hash_query(s.text, key) not in st.seen_hashes]

    def _build_reform(self, st: _Run, u: Understanding, strat: Strategy) -> _Reform | None:
        """The reformulation for ONE strategy, or None when it does not apply."""
        content = list(u.content)
        if strat is Strategy.EXPAND_CONCEPTS:
            best = self._best(st)
            if best is None:
                return None
            info = st.cands.get(best.hit.ref)
            text = expand_query(content, info.matched if info else (), best.hit.text, self._groups)
            specs = self._fresh(st, [QuerySpec(text, QueryKind.EXPANDED)] if text else [])
            return _Reform((strat,), queries=specs) if specs else None
        if strat is Strategy.COMMENTARY_OF_BASE:
            prims = sorted(
                (e for e in st.pool.values() if e.kind is not SourceKind.COMMENTARY),
                key=lambda e: (-(e.score if e.score is not None else -1.0), e.hit.ref),
            )
            for e in prims:
                if e.hit.ref not in st.expanded_comm:
                    return _Reform((strat,), comm_refs=[e.hit.ref])
            return None
        if strat is Strategy.BASE_OF_COMMENTARY:
            comms = sorted(
                (e for e in st.pool.values() if e.kind is SourceKind.COMMENTARY),
                key=lambda e: (-(e.score if e.score is not None else -1.0), e.hit.ref),
            )
            for e in comms:
                base = base_ref_of_commentary(e.hit.ref) or self._graph_base(e.hit.ref)
                if base and base not in st.read_refs:
                    return _Reform((strat,), base_refs=[base])
            return None
        if strat is Strategy.RELAX:
            best = self._best(st)
            info = st.cands.get(best.hit.ref) if best else None
            supported = set(info.matched) & set(content) if info else set()
            specs = self._fresh(
                st, [QuerySpec(t, QueryKind.RELAXED) for t in relaxed_queries(content, supported)]
            )
            return _Reform((strat,), queries=specs) if specs else None
        specs = self._fresh(
            st, [QuerySpec(t, QueryKind.TIGHTENED) for t in tightened_queries(content)]
        )
        return _Reform((strat,), queries=specs) if specs else None

    def _graph_base(self, ref: str) -> str | None:
        if self._graph is None:
            return None
        node = self._node(ref)
        for e in self._graph.edges(node=node, kind=EdgeKind.COMMENTS_ON):
            if e.src == node:
                return e.dst.removeprefix("ref:")
        return None

    # ======================================================================================
    # stage 10 - recorded disagreements (graph edges only; never inferred)
    # ======================================================================================

    def _ordered(self, st: _Run) -> list[_Entry]:
        return sorted(
            st.pool.values(),
            key=lambda e: (
                e.score is None,
                -(e.score or 0.0),
                e.hit.ref,
                e.hit.version_title,
            ),
        )

    def _blocks(self, st: _Run, entries: Sequence[_Entry]) -> list[str]:
        use = [e for e in entries if self._cfg.models_see_flagged_passages or not e.flags]
        return [untrusted_block(e.hit) for e in use[: self._cfg.max_model_blocks]]

    def _stage10(self, st: _Run) -> tuple[list[tuple[str, str, str]], set[str]]:
        persp: list[tuple[str, str, str]] = []
        disputes: set[str] = set()
        ordered = self._ordered(st)
        if self._graph is not None:
            for ref in dict.fromkeys(e.hit.ref for e in ordered):
                node = self._node(ref)
                for kind, items in self._graph.perspectives(node).items():
                    persp.extend((kind, o, state) for o, state in items)
                for k in _DISPUTE_KINDS:
                    for e in self._graph.edges(node=node, kind=k):
                        other = e.dst if e.src == node else e.src
                        disputes.add(other.removeprefix("ref:"))
        persp = sorted(set(persp))
        n_model = 0
        cmp_ = self._models.comparer
        if cmp_ is not None and ordered:
            blocks = self._blocks(st, ordered)
            out = self._call(st, cmp_, partial(cmp_.compare, blocks))
            if out is not None:
                refs = {e.hit.ref for e in ordered}
                for note in out.value[:20]:
                    if note.ref_a in refs and note.ref_b in refs and note.ref_a != note.ref_b:
                        st.comparisons.append(
                            UnverifiedComparison(
                                ref_a=note.ref_a, ref_b=note.ref_b, model_id=out.model_id
                            )
                        )
                        n_model += 1
        st.n_unverified_comparisons = n_model
        self._rec(
            st,
            10,
            StepStatus.DONE if persp else StepStatus.INCOMPLETE,
            _kv(n_recorded_edges=len(persp), n_disputes=len(disputes), n_model_unverified=n_model),
        )
        return persp, disputes

    # ======================================================================================
    # stage 11 / 12
    # ======================================================================================

    def _load_context(self, st: _Run, e: _Entry) -> tuple[int, bool]:
        """Neighbouring segments of ``e`` (charged to max_chars): (n_neighbours, ok)."""
        if e.loaded:
            return 0, True
        e.loaded = True
        if not st.meter.time_ok():
            return 0, False
        try:
            win = self._source.context_window(
                e.hit, before=self._cfg.context_before, after=self._cfg.context_after
            )
        except Exception:
            st.errors += 1
            return 0, False
        n = 0
        for w in win:
            if w.ref == e.hit.ref or any(x.ref == w.ref for x in e.neighbors):
                continue
            if not st.meter.charge_chars(len(w.text)):
                return n, False
            e.neighbors.append(w)
            n += 1
        return n, True

    def _stage11(self, st: _Run) -> None:
        n_nb = n_win = 0
        ok_all = True
        for e in self._ordered(st):
            got, ok = self._load_context(st, e)
            n_nb += got
            n_win += 1 if e.neighbors else 0
            ok_all = ok_all and ok
        self._rec(
            st,
            11,
            StepStatus.DONE if ok_all else StepStatus.INCOMPLETE,
            _kv(n_windows=n_win, n_neighbours=n_nb),
        )

    def _scan_entry(self, st: _Run, e: _Entry) -> int:
        if e.scanned:
            return 0
        e.scanned = True
        n = 0
        segs = [(e.hit, False), *((w, True) for w in e.neighbors)]
        for hit, in_ctx in segs:
            for c in scan_cues(hit.text):
                if len(st.flags) >= self._cfg.max_cue_flags:
                    return n
                f = CueFlag(
                    ref=hit.ref,
                    version_title=hit.version_title,
                    cue_id=c.cue_id,
                    kind=c.kind,
                    start=c.start,
                    end=c.end,
                    in_context=in_ctx,
                )
                if f not in st.flags:
                    st.flags.append(f)
                    n += 1
        return n

    def _stage12(self, st: _Run) -> None:
        n_cue = 0
        ordered = self._ordered(st)
        for e in ordered:
            n_cue += self._scan_entry(st, e)
        n_model = 0
        ext = self._models.extractor
        if ext is not None and ordered:
            blocks = self._blocks(st, ordered)
            out = self._call(st, ext, partial(ext.extract, blocks))
            if out is not None:
                by_ref = {e.hit.ref: e.hit for e in ordered}
                for span in out.value[:40]:
                    hit = by_ref.get(span.ref)
                    if (
                        hit is None
                        or not span.text.strip()
                        or len(st.flags) >= self._cfg.max_cue_flags
                    ):
                        continue
                    start = hit.text.find(span.text)  # exact substring or discarded
                    if start < 0:
                        continue
                    label = (
                        span.label
                        if span.label in {"exception", "condition", "qualification"}
                        else "other"
                    )
                    f = CueFlag(
                        ref=hit.ref,
                        version_title=hit.version_title,
                        cue_id="model-span",
                        kind=label,
                        start=start,
                        end=start + len(span.text),
                        origin="model-verified-span",
                    )
                    if f not in st.flags:
                        st.flags.append(f)
                        n_model += 1
        self._rec(
            st,
            12,
            StepStatus.DONE if st.meter.time_ok() else StepStatus.INCOMPLETE,
            _kv(n_flags=len(st.flags), n_cue_table=n_cue, n_model_spans=n_model),
        )

    # ======================================================================================
    # stage 13 - contradictory evidence
    # ======================================================================================

    def _stage13(self, st: _Run, u: Understanding, disputes: set[str]) -> list[ContradictionLead]:
        leads: list[ContradictionLead] = []
        cfg = self._cfg
        n_new = 0
        ran = 0
        # (a) the other side of RECORDED disputes
        for ref in sorted(disputes):
            before = len(st.pool)
            self._read_ref(st, ref, FoundVia.DISPUTE_COUNTERPART, 0, None)
            if any(k[0] == ref for k in st.pool):
                leads.append(ContradictionLead(ref=ref, how="recorded-edge"))
            n_new += len(st.pool) - before
        # (b) a dedicated second retrieval pass with polarity / alternative-opinion cues
        specs = (
            contradiction_queries(u.content, u.language, cfg.max_contradiction_queries)
            if cfg.max_contradiction_queries
            else []
        )
        before_cands = set(st.cands)
        st.query_denied = False
        for spec in specs:
            ran += self._run_queries(st, [spec], 0, reserved=True)
        query_denied_in_pass = st.query_denied
        fresh = sorted(
            (c for r, c in st.cands.items() if r not in before_cands and r not in st.read_refs),
            key=lambda c: (-c.score, c.ref),
        )
        fresh = [c for c in fresh if c.coverage >= self._th.abstain_min_coverage]
        for c in fresh[: cfg.contradiction_read_per_query * max(1, len(specs))]:
            before = len(st.pool)
            self._read_ref(st, c.ref, FoundVia.CONTRADICTION_SEARCH, 0, c)
            if len(st.pool) > before:
                leads.append(ContradictionLead(ref=c.ref, how="cue-search"))
                n_new += len(st.pool) - before
        # new passages get the same context + cue treatment as every other passage
        for e in self._ordered(st):
            if not e.loaded:
                self._load_context(st, e)
            self._scan_entry(st, e)
        skipped = query_denied_in_pass
        if skipped or cfg.max_contradiction_queries == 0:
            self._add_finding(st, "contradiction-pass-skipped", ConcernSeverity.CAUTION)
        self._rec(
            st,
            13,
            StepStatus.INCOMPLETE if skipped else StepStatus.DONE,
            _kv(
                n_counterparts=len(disputes),
                n_cue_queries=ran,
                n_new_passages=n_new,
                n_leads=len(leads),
            ),
        )
        return leads

    # ======================================================================================
    # stage 14 assemble
    # ======================================================================================

    def _assemble(
        self, ordered: Sequence[_Entry]
    ) -> tuple[list[DossierPassage], list[PassageMeta]]:
        passages: list[DossierPassage] = []
        meta: list[PassageMeta] = []
        for e in ordered:
            h = e.hit
            role = (
                self._roles.role_of(h.ref, h.version_title, sha256_text(h.text))
                if self._roles is not None
                else PassageRole.UNCLASSIFIED
            )
            passages.append(
                DossierPassage(
                    ref=h.ref,
                    version_title=h.version_title,
                    language=h.language,
                    license=h.license,
                    text=h.text,
                    role=role,
                    role_reviewed=role is not PassageRole.UNCLASSIFIED,
                    context_refs=tuple(w.ref for w in e.neighbors),
                    matched_by="explicit-ref"
                    if e.via is FoundVia.EXPLICIT_REF
                    else ("lexical" if e.via is FoundVia.SEARCH else e.via.value),
                )
            )
            meta.append(
                PassageMeta(
                    ref=h.ref,
                    version_title=h.version_title,
                    work_id=h.work_id,
                    kind=e.kind,
                    found_via=e.via,
                    found_round=e.round_no,
                    score=None if e.score is None else round(e.score, 4),
                    coverage=None if e.coverage is None else round(e.coverage, 4),
                    injection_flags=e.flags,
                )
            )
        return passages, meta

    # ======================================================================================
    # stage 15 - optional model drafts (internal, untrusted)
    # ======================================================================================

    def _stage15(self, st: _Run, ordered: Sequence[_Entry]) -> list[Untrusted[DraftOutput]]:
        drafts: list[Untrusted[DraftOutput]] = []
        explainers = self._models.explainers
        if not explainers or not ordered:
            self._rec(
                st,
                15,
                StepStatus.SKIPPED,
                "no-model-configured" if not explainers else "no-evidence",
            )
            return drafts
        blocks = self._blocks(st, ordered)
        for m in explainers:
            out = self._call(st, m, partial(m.draft, blocks))
            if out is not None and isinstance(out.value, DraftOutput):
                drafts.append(out)
        if len(drafts) >= 2:
            obs = ModelAgreementIsNotCorrectness.observe([d.value.text for d in drafts])
            st.agreements.append(
                ModelAgreement(role="explainer", n_models=obs.n_models, agree=obs.agree)
            )
        self._rec(
            st,
            15,
            StepStatus.DONE if drafts else StepStatus.INCOMPLETE,
            _kv(n_drafts=len(drafts), n_blocks=len(blocks), model_errors=st.model_errors),
        )
        return drafts

    # ======================================================================================
    # stage 16 - adversarial challenge
    # ======================================================================================

    def _stage16(
        self,
        st: _Run,
        u: Understanding,
        auths: tuple[AuthorityRef, ...],
        ordered: Sequence[_Entry],
        disputes: set[str],
        persp: list[tuple[str, str, str]],
        res: PolicyResolution | None,
        community: bool,
    ) -> None:
        sev = ConcernSeverity
        add = self._add_finding
        th = self._th
        if not ordered:
            add(st, "no-passages", sev.BLOCKING)
        else:
            explicit = any(e.via is FoundVia.EXPLICIT_REF for e in ordered)
            # 1. coverage of the question's concepts, counted from the retrieved TEXT
            if not explicit:
                if st.ev.top_coverage < th.abstain_min_coverage:
                    add(st, "retrieval-evidence-low", sev.BLOCKING)
                covered, total = concept_cover(self._concepts(u), self._doc_tokens(ordered))
                if total and covered / total < th.blocking_concept_fraction:
                    add(st, "concept-coverage-low", sev.BLOCKING)
                elif total and covered < total:
                    add(st, "concept-coverage-partial", sev.CAUTION)
            # 2. single-source reliance
            if len({e.hit.work_id for e in ordered}) < 2:
                add(st, "single-source", sev.CAUTION)
            # 3. missing commentary
            if not any(e.kind is SourceKind.COMMENTARY for e in ordered):
                add(st, "no-commentary", sev.CAUTION)
            # 4. unresolved (recorded) dispute and missing counterpart
            if disputes:
                if res is None or res.status is not PolicyStatus.RESOLVED:
                    add(st, "recorded-dispute", sev.CAUTION)
                have = {e.hit.ref for e in ordered}
                if any(d not in have for d in disputes):
                    add(st, "dispute-counterpart-missing", sev.CAUTION)
            # 5. scope mismatch: an authority was named but none of its works was found
            for a in auths:
                if not any(e.hit.work_id.startswith(a.work_prefixes) for e in ordered):
                    add(st, "scope-mismatch-authority", sev.BLOCKING)
                    break
            if any(e.flags for e in ordered):
                add(st, "injection-flagged", sev.CAUTION)
            if st.flags:
                add(st, "exception-cues", sev.INFO)
            if not any(e.kind is SourceKind.CODIFIED for e in ordered):
                add(st, "no-codification", sev.INFO)
            if not persp:
                add(st, "no-recorded-disagreements", sev.INFO)
            if not any(self._reviewed(e) for e in ordered):
                add(st, "roles-unreviewed", sev.INFO)
        if res is None or res.status is not PolicyStatus.RESOLVED:
            add(st, "no-policy", sev.INFO)
        if not community:
            add(st, "no-community", sev.INFO)
        # optional local critics: concerns can only make the release MORE cautious
        n_crit = 0
        sigs: list[str] = []
        if self._models.critics and ordered:
            blocks = self._blocks(st, ordered)
            codes = [f.code for f in st.findings]
            for critic in self._models.critics:
                out = self._call(st, critic, partial(critic.critique, blocks, codes))
                if out is None:
                    continue
                n_crit += 1
                items = tuple(out.value[:10])
                sigs.append("|".join(sorted(f"{c.severity.value}:{c.note}" for c in items)))
                for c in items:
                    note = _CTRL.sub(" ", c.note)[:200]
                    note = "[text withheld]" if has_authority_claim(note) else note
                    st.findings.append(
                        Finding(
                            code="critic-concern",
                            severity=c.severity,
                            source="critic",
                            text=f"{FINDING_TEXT['critic-concern']}: {note}".strip(),
                        )
                    )
        if n_crit >= 2:
            obs = ModelAgreementIsNotCorrectness.observe(sigs)
            st.agreements.append(
                ModelAgreement(role="critic", n_models=obs.n_models, agree=obs.agree)
            )
        if st.model_errors:
            add(st, "model-error", sev.INFO)
        self._rec(
            st,
            16,
            StepStatus.DONE,
            _kv(
                n_findings=len(st.findings),
                n_blocking=sum(
                    1 for f in st.findings if f.severity is sev.BLOCKING and f.source == "engine"
                ),
                n_critics=n_crit,
                n_critic_concerns=sum(1 for f in st.findings if f.source == "critic"),
            ),
        )

    def _reviewed(self, e: _Entry) -> bool:
        h = e.hit
        if self._roles is None:
            return False
        return (
            self._roles.role_of(h.ref, h.version_title, sha256_text(h.text))
            is not PassageRole.UNCLASSIFIED
        )

    def _concepts(self, u: Understanding) -> list[frozenset[str]]:
        """One concept per content word; words in a curated lexicon group share that group's
        members (so an alternative spelling covers the same concept)."""
        out: list[frozenset[str]] = []
        used: set[str] = set()
        for g in self._lexicon.match(list(u.tokens)):
            trig = {t for t in u.content if t in g.singles}
            for p in g.phrases:
                if " " + " ".join(p) + " " in " " + " ".join(u.tokens) + " ":
                    trig.update(t for t in p if t in u.content)
            if trig:
                used |= trig
                out.append(frozenset(g.all_tokens() | trig))
        out.extend(frozenset({t}) for t in u.content if t not in used)
        return out

    @staticmethod
    def _doc_tokens(entries: Sequence[_Entry]) -> set[str]:
        toks: set[str] = set()
        for e in entries:
            toks.update(search_form(e.hit.text).split())
        return toks

    # ======================================================================================
    # stage 17 / 18
    # ======================================================================================

    def _stage17(
        self, st: _Run, passages: list[DossierPassage], drafts: list[Untrusted[DraftOutput]]
    ) -> list[DraftVerification]:
        if not drafts:
            self._rec(st, 17, StepStatus.SKIPPED, "no-draft")
            return []
        out = [
            verify_draft(
                d.value,
                passages,
                model_id=d.model_id,
                policy=self._license,
                verifier=self._verifier,
            )
            for d in drafts
        ]
        self._rec(
            st,
            17,
            StepStatus.DONE,
            _kv(
                n_drafts=len(out),
                n_verified=sum(v.verified for v in out),
                n_dropped=sum(v.dropped for v in out),
            ),
        )
        return out

    def _decide(self, st: _Run, has_passages: bool) -> ReleaseCategory:
        if not has_passages or any(
            f.severity is ConcernSeverity.BLOCKING and f.source == "engine" for f in st.findings
        ):
            return ReleaseCategory.ABSTAIN
        if any(
            f.severity is ConcernSeverity.BLOCKING and f.source == "critic" for f in st.findings
        ):
            return ReleaseCategory.ESCALATE  # a critic can only make the release MORE cautious
        return ReleaseCategory.RESEARCH_DOSSIER


def _origin(o: str) -> Literal["deterministic", "model", "profile", "policy"]:
    if o == "model":
        return "model"
    if o == "profile":
        return "profile"
    if o == "policy":
        return "policy"
    return "deterministic"
