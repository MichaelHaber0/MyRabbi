"""The research pipeline: 14 recorded steps from question to evidence dossier.

Guarantees (each tested):
* No step can produce a ruling. The strongest output is ``RESEARCH_DOSSIER`` ("NOT GUIDANCE").
* A practical-class question stops at ``PRACTICAL_REQUIRES_REVIEWED_ANSWER`` / ``ESCALATE``
  before any retrieval result can be shown.
* The first retrieved passage is never presented as the answer: every passage is expanded with
  its neighbouring segments, carries its (reviewed or UNCLASSIFIED) role, and the dossier lists
  explicit gaps (single passage, no codification recorded, policy unresolved, roles unreviewed).
* Model draft/critique are optional, LOCAL-only, untrusted. The draft is kept only as a hash;
  critique can only add concerns (more caution). Agreement between models is not verification.
* Output text is rendered by code from the structured dossier, quoting stored text verbatim.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Protocol, runtime_checkable

from myrabbi.authority.policy import PolicyBook, PolicyResolution, PolicyStatus
from myrabbi.authority.scope import ProfileSnapshot
from myrabbi.classification.classes import QuestionClass
from myrabbi.errors import FailClosedError
from myrabbi.graph import EdgeKind, TorahGraph
from myrabbi.research.model import (
    PIPELINE_STEPS,
    Dossier,
    DossierPassage,
    EngineConcern,
    Mode,
    PassageRole,
    ReleaseCategory,
    StepRecord,
    StepStatus,
    select_mode,
)
from myrabbi.research.roles import RoleBook
from myrabbi.retrieval.engine import Hit, Retriever, untrusted_block
from myrabbi.sources.models import sha256_text

_LISTING_CLASSES = frozenset(
    {
        QuestionClass.TORAH_LEARNING,
        QuestionClass.TEXT_INTERPRETATION,
        QuestionClass.HISTORICAL,
        QuestionClass.GENERAL_HALACHIC_EDUCATION,
        QuestionClass.DISPUTED_MATTER,
    }
)
_STOP = frozenset(
    {
        QuestionClass.MEDICAL_EMERGENCY,
        QuestionClass.REQUIRES_HUMAN_RABBI,
        QuestionClass.UNRELATED,
        QuestionClass.UNCLASSIFIED,
    }
)


_EN_STOP = (
    "a an the of on in at to for from by with about and or is are was were be been it this that "
    "these those what which who whom how why when where does do did can could should would may "
    "might must show me tell give find passages passage text texts source sources please i my "
    "we our you your there their they them as if not no yes"
)
_HE_STOP = "של על את זה זו הוא היא מה מי איך למה האם עם אל או גם לא כן"
_STOPWORDS = frozenset((_EN_STOP + " " + _HE_STOP).split())


def content_words(question: str) -> str:
    """Question -> content words (stopwords dropped). Heuristic recall aid, never a relevance
    or authority judgement."""
    words = [w for w in question.replace("?", " ").replace(",", " ").split() if w]
    kept = [w for w in words if w.casefold().strip(".!:;") not in _STOPWORDS]
    return " ".join(kept)


class ResearchError(FailClosedError):
    """Engine misuse (e.g. a non-local model supplied)."""


@runtime_checkable
class DraftGenerator(Protocol):
    is_local: bool

    def draft(self, facts: list[str]) -> str: ...


@runtime_checkable
class Critic(Protocol):
    is_local: bool

    def critique(self, facts: list[str], draft: str) -> list[str]: ...


def node_id(ref: str) -> str:
    return "ref:" + ref


class ResearchEngine:
    def __init__(
        self,
        retriever: Retriever,
        graph: TorahGraph,
        policies: PolicyBook,
        roles: RoleBook,
        *,
        generator: DraftGenerator | None = None,
        critic: Critic | None = None,
        max_passages: int = 6,
        context: int = 1,
    ) -> None:
        for m in (generator, critic):
            if m is not None and not m.is_local:
                # Source text may be under licences that forbid external processing.
                raise ResearchError("only local models may see source text (no hosted inference)")
        self._r, self._g, self._p, self._roles = retriever, graph, policies, roles
        self._gen, self._crit = generator, critic
        self._max, self._ctx = max_passages, context

    def run(
        self,
        question: str,
        *,
        qclass: QuestionClass,
        profile: ProfileSnapshot,
        topic: str | None = None,
        requested_mode: Mode | None = None,
        needed_facts: tuple[str, ...] = (),
        explicit_refs: Callable[[str], tuple[str, ...]] | None = None,
    ) -> Dossier:
        steps: list[StepRecord] = []

        def rec(i: int, status: StepStatus, detail: str = "") -> None:
            steps.append(StepRecord(name=PIPELINE_STEPS[i], status=status, detail=detail))

        # 01 classify / mode ---------------------------------------------------------------
        mode = select_mode(qclass, requested_mode)
        rec(0, StepStatus.DONE, f"class={qclass.value} mode={mode.value}")
        if qclass in _STOP or mode is Mode.PRACTICAL_GUIDANCE or qclass not in _LISTING_CLASSES:
            cat = (
                ReleaseCategory.PRACTICAL_REQUIRES_REVIEWED_ANSWER
                if mode is Mode.PRACTICAL_GUIDANCE and qclass not in _STOP
                else ReleaseCategory.ESCALATE
                if qclass in (QuestionClass.REQUIRES_HUMAN_RABBI, QuestionClass.MEDICAL_EMERGENCY)
                else ReleaseCategory.ABSTAIN
            )
            for i in range(1, 13):
                rec(i, StepStatus.SKIPPED, "stopped before retrieval")
            rec(13, StepStatus.DONE, f"category={cat.value}")
            return Dossier(mode=mode, category=cat, steps=tuple(steps), needs_human_review=True)

        # 02 needed facts ------------------------------------------------------------------
        rec(
            1,
            StepStatus.DONE if not needed_facts else StepStatus.INCOMPLETE,
            f"{len(needed_facts)} unmet",
        )

        # 03 authority policy --------------------------------------------------------------
        res: PolicyResolution | None = None
        if topic:
            res = self._p.resolve(topic, profile)
            rec(
                2,
                StepStatus.DONE if res.status is PolicyStatus.RESOLVED else StepStatus.INCOMPLETE,
                res.status.value,
            )
        else:
            rec(2, StepStatus.SKIPPED, "no topic identified")

        # 04 explicit references -------------------------------------------------------------
        hits: list[tuple[Hit, str]] = []
        seen: set[tuple[str, str]] = set()
        refs = explicit_refs(question) if explicit_refs else ()
        for ref in refs:
            for h in self._r.lookup_ref(ref):
                if (h.ref, h.version_title) not in seen:
                    seen.add((h.ref, h.version_title))
                    hits.append((h, "explicit-ref"))
        rec(3, StepStatus.DONE if hits else StepStatus.INCOMPLETE, f"{len(hits)} passages")

        # 05 lexical retrieval ---------------------------------------------------------------
        before = len(hits)
        query = content_words(question) or question
        found = self._r.search(query, limit=self._max)
        how = "lexical"
        if not found and len(query.split()) > 1:
            found = self._r.search(query, limit=self._max, any_term=True)
            how = "lexical-any-term"  # weaker: any content word matched; flagged in the dossier
        for h in found:
            if (h.ref, h.version_title) not in seen and len(hits) < self._max:
                seen.add((h.ref, h.version_title))
                hits.append((h, how))
        rec(
            4,
            StepStatus.DONE if len(hits) > before else StepStatus.INCOMPLETE,
            f"{len(hits) - before} added",
        )

        if not hits:
            for i in range(5, 12):
                rec(i, StepStatus.SKIPPED, "nothing retrieved")
            rec(12, StepStatus.SKIPPED, "no model run without evidence")
            rec(13, StepStatus.DONE, "category=abstain")
            return Dossier(
                mode=mode,
                category=ReleaseCategory.ABSTAIN,
                steps=tuple(steps),
                policy_status=res.status.value if res else "not-run",
                gaps=("no source passage located in the licensed corpus",),
                needs_human_review=True,
                needed_facts=needed_facts,
            )

        # 06 context windows -------------------------------------------------------------------
        passages: list[DossierPassage] = []
        ctx_total = 0
        for h, how in hits:
            win = self._r.context_window(h, before=self._ctx, after=self._ctx)
            ctx = tuple(w.ref for w in win if w.ref != h.ref)
            ctx_total += len(ctx)
            sha = sha256_text(h.text)
            role = self._roles.role_of(h.ref, h.version_title, sha)
            passages.append(
                DossierPassage(
                    ref=h.ref,
                    version_title=h.version_title,
                    language=h.language,
                    license=h.license,
                    text=h.text,
                    role=role,
                    role_reviewed=role is not PassageRole.UNCLASSIFIED,
                    context_refs=ctx,
                    matched_by=how,
                )
            )
        rec(5, StepStatus.DONE, f"{ctx_total} neighbouring segments consulted")

        # 07 commentary ---------------------------------------------------------------------
        commentary: set[str] = set()
        for p in passages:
            for other, kind in self._r.related(p.ref):
                if kind == "commentary":
                    commentary.add(other)
            for e in self._g.edges(node=node_id(p.ref), kind=EdgeKind.COMMENTS_ON):
                commentary.add(
                    e.src.removeprefix("ref:")
                    if e.dst == node_id(p.ref)
                    else e.dst.removeprefix("ref:")
                )
        rec(
            6,
            StepStatus.DONE if commentary else StepStatus.INCOMPLETE,
            f"{len(commentary)} commentary refs",
        )

        # 08 roles -------------------------------------------------------------------------
        n_roles = sum(p.role_reviewed for p in passages)
        rec(
            7,
            StepStatus.DONE if n_roles == len(passages) else StepStatus.INCOMPLETE,
            f"{n_roles}/{len(passages)} roles reviewed",
        )

        # 09 codifications ------------------------------------------------------------------
        codif = [
            e for p in passages for e in self._g.edges(node=node_id(p.ref), kind=EdgeKind.CODIFIES)
        ]
        rec(
            8,
            StepStatus.DONE if codif else StepStatus.INCOMPLETE,
            f"{len(codif)} codification edges",
        )

        # 10 disagreements -------------------------------------------------------------------
        persp: list[tuple[str, str, str]] = []
        for p in passages:
            for kind, items in self._g.perspectives(node_id(p.ref)).items():
                persp.extend((kind, o, st) for o, st in items)
        rec(9, StepStatus.DONE if persp else StepStatus.INCOMPLETE, f"{len(persp)} recorded edges")

        # 11 minhag / community --------------------------------------------------------------
        community_known = bool(profile.communities)
        rec(
            10,
            StepStatus.DONE if community_known else StepStatus.INCOMPLETE,
            "community declared" if community_known else "no community declared",
        )

        # 12 completeness ------------------------------------------------------------------
        gaps: list[str] = []
        concerns: list[EngineConcern] = []
        if len({p.ref for p in passages}) < 2:
            gaps.append("only one passage located: the surrounding discussion is incomplete")
        if any(p.matched_by == "lexical-any-term" for p in passages):
            gaps.append("some passages matched only some of your words: relevance is uncertain")
        if not codif:
            gaps.append("no codification recorded in the graph (absence is not evidence of none)")
        if not persp:
            gaps.append("no recorded disagreements (absence is not agreement)")
        if n_roles < len(passages):
            gaps.append("passage roles (question/answer/rejected/conclusion) are not reviewed")
        if res is None or res.status is not PolicyStatus.RESOLVED:
            gaps.append("no approved authority policy resolved for this topic and audience")
        if not community_known:
            gaps.append("no community declared: local custom cannot be considered")
        if needed_facts:
            gaps.append("facts needed for a personal application are missing")
        concerns.extend(EngineConcern(source="engine", text=g) for g in gaps)
        rec(11, StepStatus.DONE, f"{len(gaps)} gaps")

        # 13 optional local draft + critique ----------------------------------------------------
        draft_hash: str | None = None
        facts = [untrusted_block(h) for h, _ in hits]
        if self._gen is not None:
            draft = self._gen.draft(facts)
            draft_hash = hashlib.sha256(draft.encode()).hexdigest()
            if self._crit is not None:
                for c in self._crit.critique(facts, draft):
                    concerns.append(EngineConcern(source="critic", text=c[:300]))
            rec(12, StepStatus.DONE, "draft kept as hash only; never shown")
        else:
            rec(12, StepStatus.SKIPPED, "no model configured")

        # 14 release category ----------------------------------------------------------------
        cat = ReleaseCategory.RESEARCH_DOSSIER
        if needed_facts and qclass is QuestionClass.DISPUTED_MATTER:
            cat = ReleaseCategory.NEEDS_INFO
        rec(13, StepStatus.DONE, f"category={cat.value}")
        return Dossier(
            mode=mode,
            category=cat,
            steps=tuple(steps),
            passages=tuple(passages),
            commentary_refs=tuple(sorted(commentary)),
            recorded_perspectives=tuple(sorted(persp)),
            policy_status=res.status.value if res else "not-run",
            policy_primary=tuple(sorted(res.primary)) if res else (),
            policy_interpretive=tuple(sorted(res.interpretive)) if res else (),
            gaps=tuple(gaps),
            concerns=tuple(concerns),
            needs_human_review=True,
            needed_facts=needed_facts,
            draft_sha256=draft_hash,
        )


def render_dossier(d: Dossier) -> str:
    """User-facing text rendered by CODE. Quotes are verbatim; no model prose is ever included."""
    if d.category is not ReleaseCategory.RESEARCH_DOSSIER:
        return ""
    lines = ["RESEARCH RESULTS - NOT GUIDANCE.", ""]
    for p in d.passages:
        role = p.role.value if p.role_reviewed else "role not reviewed"
        lines.append(f"• {p.ref} ({p.version_title}; {role}): “{p.text}”")
        if p.context_refs:
            lines.append("  also consulted nearby: " + ", ".join(p.context_refs))
    if d.commentary_refs:
        lines.append("")
        lines.append("Commentary catalogued on these texts: " + ", ".join(d.commentary_refs[:8]))
    if d.gaps:
        lines += ["", "What this does NOT establish:"] + [f"- {g}" for g in d.gaps]
    lines += [
        "",
        "These are quotations I found, not a ruling. For a practical decision, please consult "
        "your rabbi.",
    ]
    return "\n".join(lines)
