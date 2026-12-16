"""Structural interfaces (Protocols) the research agent needs from retrieval.

The agent depends on these, not on the 5 GB corpus: ``NLRetriever.search`` and ``Retriever``
satisfy them, and tests supply scripted fakes. Only attributes the agent really reads are listed,
so retrieval can evolve without breaking the agent.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from myrabbi.retrieval.engine import Hit


class CandidateLike(Protocol):
    @property
    def ref(self) -> str: ...
    @property
    def score(self) -> float: ...
    @property
    def coverage(self) -> float: ...
    @property
    def work_id(self) -> str: ...
    @property
    def language(self) -> str: ...
    @property
    def matched(self) -> Sequence[str]: ...
    @property
    def via(self) -> str: ...


class EvidenceLike(Protocol):
    @property
    def top_coverage(self) -> float: ...
    @property
    def top_score(self) -> float: ...
    @property
    def n_concepts(self) -> int: ...
    @property
    def n_matched_top(self) -> int: ...
    @property
    def margin(self) -> float: ...


class AnalysisLike(Protocol):
    @property
    def authority_prefixes(self) -> Sequence[str]: ...
    @property
    def is_followup(self) -> bool: ...


class NLResultLike(Protocol):
    @property
    def candidates(self) -> Sequence[CandidateLike]: ...
    @property
    def evidence(self) -> EvidenceLike: ...
    @property
    def analysis(self) -> AnalysisLike: ...


class NLSearcher(Protocol):
    """``myrabbi.retrieval.nl.NLRetriever`` satisfies this."""

    def search(self, query: str, context: tuple[str, ...] = ()) -> NLResultLike: ...


class TextSource(Protocol):
    """The subset of ``myrabbi.retrieval.engine.Retriever`` the agent calls."""

    def lookup_ref(self, canonical_ref: str, /) -> list[Hit]: ...

    def context_window(self, hit: Hit, before: int = 1, after: int = 1) -> list[Hit]: ...

    def commentary_on(self, ref: str, /) -> list[Hit]: ...
