"""Scripted fakes for the research agent tests. SYNTHETIC text only; no corpus, no network.

``FakeSearcher`` plays the role of ``NLRetriever.search`` (returns NLResult-like objects) and
``FakeSource`` the role of ``Retriever`` (lookup_ref / context_window / commentary_on).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from myrabbi.authority.policy import PolicyBook
from myrabbi.authority.scope import ProfileSnapshot
from myrabbi.classification.classes import QuestionClass
from myrabbi.graph import Edge, EdgeKind, Node, NodeKind, Origin, SupportRef, TorahGraph
from myrabbi.research import (
    AgentConfig,
    ModelSet,
    ResearchAgent,
    ResearchBudget,
    ResearchDossierV2,
)
from myrabbi.research.claims import QuoteVerifier
from myrabbi.research.roles import RoleBook
from myrabbi.research.sufficiency import Thresholds
from myrabbi.retrieval.engine import Hit
from myrabbi.retrieval.lexicon import Lexicon
from myrabbi.reviewed import ReviewerDirectory

VT = "Synthetic Ed"
PROFILE = ProfileSnapshot.build(version="v")


@dataclass(frozen=True)
class FCand:
    ref: str
    score: float = 0.9
    coverage: float = 0.8
    work_id: str = "Synth"
    language: str = "en"
    matched: tuple[str, ...] = ("synthetic", "widgets")
    via: str = "direct"
    scope: str = ""


@dataclass(frozen=True)
class FEvidence:
    top_coverage: float = 0.8
    top_score: float = 0.9
    n_concepts: int = 2
    n_matched_top: int = 2
    margin: float = 0.1


@dataclass(frozen=True)
class FAnalysis:
    authority_prefixes: tuple[str, ...] = ()
    is_followup: bool = False


@dataclass(frozen=True)
class FResult:
    candidates: tuple[FCand, ...]
    evidence: FEvidence = field(default_factory=FEvidence)
    analysis: FAnalysis = field(default_factory=FAnalysis)


def result(*cands: FCand, coverage: float | None = None) -> FResult:
    cov = coverage if coverage is not None else max((c.coverage for c in cands), default=0.0)
    top = max((c.score for c in cands), default=0.0)
    return FResult(
        candidates=tuple(cands),
        evidence=FEvidence(top_coverage=cov, top_score=top),
    )


EMPTY = FResult(candidates=(), evidence=FEvidence(0.0, 0.0, 2, 0, 0.0))


class FakeSearcher:
    """``responder(query) -> FResult``; records every call."""

    def __init__(self, responder: Callable[[str], FResult] | None = None) -> None:
        self.responder = responder or (lambda q: EMPTY)
        self.calls: list[str] = []
        self.contexts: list[tuple[str, ...]] = []

    def search(self, query: str, context: tuple[str, ...] = ()) -> FResult:
        self.calls.append(query)
        self.contexts.append(context)
        return self.responder(query)


def hit(
    ref: str,
    text: str,
    *,
    work: str = "Synth",
    edition: str = "ed1",
    version: str = VT,
    lang: str = "en",
    license: str = "Public Domain",
) -> Hit:
    return Hit(
        ref=ref,
        work_id=work,
        edition_id=edition,
        version_title=version,
        language=lang,
        license=license,
        text=text,
    )


class FakeSource:
    """In-memory TextSource. ``segments`` keep order for context windows."""

    def __init__(self, hits: Sequence[Hit] = (), commentary: dict[str, list[Hit]] | None = None):
        self.hits = list(hits)
        self.commentary = commentary or {}
        self.lookups: list[str] = []
        self.windows: list[str] = []
        self.commentary_calls: list[str] = []
        self.raise_on_lookup: set[str] = set()

    def lookup_ref(self, canonical_ref: str, /) -> list[Hit]:
        self.lookups.append(canonical_ref)
        if canonical_ref in self.raise_on_lookup:
            raise RuntimeError("boom")
        return [h for h in self.hits if h.ref == canonical_ref]

    def context_window(self, hit: Hit, before: int = 1, after: int = 1) -> list[Hit]:
        self.windows.append(hit.ref)
        same = [h for h in self.hits if h.edition_id == hit.edition_id]
        idx = next((i for i, h in enumerate(same) if h.ref == hit.ref), None)
        if idx is None:
            return []
        return same[max(0, idx - before) : idx + after + 1]

    def commentary_on(self, ref: str, /) -> list[Hit]:
        self.commentary_calls.append(ref)
        return list(self.commentary.get(ref, []))


class FakeClock:
    """Injected clock: starts at 0; each read advances by ``step``."""

    def __init__(self, step: float = 0.0) -> None:
        self.t = 0.0
        self.step = step
        self.reads = 0

    def __call__(self) -> float:
        self.reads += 1
        now = self.t
        self.t += self.step
        return now


# ---- the standard synthetic corpus ---------------------------------------------------------

T1 = "synthetic widgets are discussed here first"
T2 = "synthetic widgets are permitted says the second passage"
T3 = "synthetic widgets conclusion appears in the third passage"
G1 = "gloss on the first synthetic widgets passage"
G2 = "another gloss mentions synthetic widgets"

H1 = hit("Synth 1:1", T1)
H2 = hit("Synth 1:2", T2)
H3 = hit("Synth 1:3", T3)
C1 = hit("Gloss on Synth 1:1:1", G1, work="Gloss on Synth", edition="ed2")
C2 = hit("Gloss on Synth 1:2:1", G2, work="Gloss on Synth", edition="ed2")

QUESTION = "synthetic widgets"


def standard_source() -> FakeSource:
    return FakeSource([H1, H2, H3, C1, C2], commentary={"Synth 1:1": [C1]})


def standard_responder(query: str) -> FResult:
    if "synthetic" in query or "widgets" in query:
        return result(
            FCand("Synth 1:1", 0.9, 0.8),
            FCand("Synth 1:2", 0.7, 0.8),
            FCand("Gloss on Synth 1:1:1", 0.6, 0.7, work_id="Gloss on Synth"),
        )
    return EMPTY


def standard_searcher() -> FakeSearcher:
    return FakeSearcher(standard_responder)


class Env:
    """Agent + graph + policy book + role book over a fresh in-memory reviewer directory."""

    def __init__(
        self,
        searcher: FakeSearcher | None = None,
        source: FakeSource | None = None,
        *,
        budget: ResearchBudget | None = None,
        thresholds: Thresholds | None = None,
        config: AgentConfig | None = None,
        clock: Callable[[], float] | None = None,
        models: ModelSet | None = None,
        lexicon: Lexicon | None = None,
        citation_verifier: QuoteVerifier | None = None,
        authority_query_names: dict[str, str] | None = None,
    ) -> None:
        self.dir = ReviewerDirectory(production=False)
        self.graph = TorahGraph(self.dir)
        self.policies = PolicyBook(self.dir)
        self.roles = RoleBook(self.dir)
        self.searcher = searcher or standard_searcher()
        self.source = source or standard_source()
        self.agent = ResearchAgent(
            self.searcher,
            self.source,
            graph=self.graph,
            policies=self.policies,
            roles=self.roles,
            lexicon=lexicon if lexicon is not None else Lexicon([]),
            budget=budget,
            thresholds=thresholds,
            config=config,
            models=models,
            clock=clock if clock is not None else time.monotonic,
            citation_verifier=citation_verifier,
            authority_query_names=authority_query_names,
        )

    def add_edge(self, kind: EdgeKind, src: str, dst: str, edge_id: str) -> None:
        for ref in (src, dst):
            nid = "ref:" + ref
            if self.graph.node(nid) is None:
                self.graph.add_node(Node(node_id=nid, kind=NodeKind.OTHER, ref=ref))
        origin = (
            Origin.IMPORTED_STRUCTURAL
            if kind in (EdgeKind.COMMENTS_ON, EdgeKind.CITES)
            else Origin.PROPOSED_BY_HUMAN
        )
        self.graph.add_edge(
            Edge(
                edge_id=edge_id,
                kind=kind,
                src="ref:" + src,
                dst="ref:" + dst,
                origin=origin,
                support=(SupportRef(ref=src, version_title=VT, slice_sha256="a" * 64),),
            )
        )

    def run(
        self,
        question: str = QUESTION,
        *,
        qclass: QuestionClass = QuestionClass.TORAH_LEARNING,
        profile: ProfileSnapshot = PROFILE,
        topic: str | None = None,
        required_facts: Sequence[str] = (),
        context: Sequence[str] = (),
        explicit_refs: Callable[[str], Sequence[str]] | None = None,
    ) -> ResearchDossierV2:
        return self.agent.run(
            question,
            qclass=qclass,
            profile=profile,
            topic=topic,
            required_facts=required_facts,
            context=context,
            explicit_refs=explicit_refs,
        )
