"""The iterative loop: sufficiency, follow-up strategies, stop reasons, and the abstention gates."""

from __future__ import annotations

from myrabbi.authority.policy import TopicPolicy
from myrabbi.graph import EdgeKind
from myrabbi.research import AgentConfig, ReleaseCategory, ResearchBudget, StopReason
from myrabbi.research.dossier_v2 import FoundVia, QueryKind, Strategy
from myrabbi.research.model_roles import ConcernSeverity
from myrabbi.research.sufficiency import Thresholds
from tests.research_agent_helpers import (
    C1,
    EMPTY,
    H1,
    H2,
    H3,
    Env,
    FakeSearcher,
    FakeSource,
    FCand,
    FResult,
    hit,
    result,
    standard_searcher,
    standard_source,
)

NO_FANOUT = AgentConfig(commentary_fanout=0, codified_fanout=0)


def _two_primaries(q: str) -> FResult:
    return result(FCand("Synth 1:1"), FCand("Synth 1:2", 0.7, 0.8))


def test_sufficient_evidence_stops_after_the_first_pass() -> None:
    d = Env().run()
    assert d.stop_reason is StopReason.SUFFICIENT and d.complete is True
    assert len(d.rounds) == 1 and d.rounds[0].sufficient is True
    assert d.evidence[-1].sufficient and d.evidence[-1].unmet == ()


def test_insufficient_first_pass_triggers_a_follow_up_round() -> None:
    env = Env(FakeSearcher(_two_primaries), standard_source(), config=NO_FANOUT)
    d = env.run()
    assert d.rounds[0].sufficient is False
    assert len(d.rounds) >= 2 and d.rounds[1].round_no == 2
    assert Strategy.COMMENTARY_OF_BASE in d.rounds[1].strategies
    # the commentary of the best base verse arrived by lookup, and that made the dossier sufficient
    meta = {m.ref: m for m in d.passage_meta}
    assert meta["Gloss on Synth 1:1:1"].found_via is FoundVia.COMMENTARY_LINK
    assert d.stop_reason is StopReason.SUFFICIENT and d.complete is True


def test_expansion_round_adds_a_new_query_from_the_best_passage() -> None:
    env = Env(FakeSearcher(_two_primaries), standard_source(), config=NO_FANOUT)
    d = env.run()
    assert QueryKind.EXPANDED in {q.kind for q in d.queries}
    assert any("first" in c or "discussed" in c for c in env.searcher.calls[1:])


def test_base_of_the_best_commentary_is_searched_when_only_commentary_was_found() -> None:
    def only_commentary(q: str) -> FResult:
        return result(FCand("Gloss on Synth 1:1:1", 0.8, 0.8, work_id="Gloss on Synth"))

    src = FakeSource([H1, C1])
    d = Env(FakeSearcher(only_commentary), src).run()
    meta = {m.ref: m for m in d.passage_meta}
    assert meta["Synth 1:1"].found_via is FoundVia.BASE_LINK
    assert Strategy.BASE_OF_COMMENTARY in d.rounds[1].strategies
    assert d.stop_reason is StopReason.SUFFICIENT


def test_graph_edges_supply_the_base_of_a_commentary_without_ref_structure() -> None:
    odd = hit("Odd gloss 7", "synthetic widgets gloss", work="Odd gloss", edition="e3")
    src = FakeSource([H1, odd])

    def only_odd(q: str) -> FResult:
        return result(FCand("Odd gloss 7", 0.8, 0.8, work_id="Odd gloss", scope="tanakh-comm"))

    env = Env(FakeSearcher(only_odd), src)
    env.add_edge(EdgeKind.COMMENTS_ON, "Odd gloss 7", "Synth 1:1", "e-b")
    d = env.run()
    assert "Synth 1:1" in {m.ref for m in d.passage_meta}


def test_a_round_without_new_passages_stops_the_loop() -> None:
    src = FakeSource([H2])
    env = Env(FakeSearcher(lambda q: result(FCand("Synth 1:2"))), src)
    d = env.run()
    assert d.stop_reason is StopReason.NO_NEW_EVIDENCE
    assert d.complete is False
    assert d.rounds[-1].n_new_passages == 0
    assert len(d.rounds) == 2  # one follow-up, which found nothing, then stop


def test_no_reformulation_left_stops_cleanly() -> None:
    env = Env(FakeSearcher(lambda q: EMPTY), FakeSource([]))
    d = env.run("widgets")
    assert d.stop_reason is StopReason.NO_REFORMULATION
    assert d.category is ReleaseCategory.ABSTAIN and d.passages == ()
    assert len(d.rounds) == 1


def test_relaxed_queries_recover_when_the_full_wording_finds_nothing() -> None:
    def picky(q: str) -> FResult:
        if len(q.split()) <= 2 and "gamma" in q and "beta" in q:
            return result(
                FCand("Synth 1:1"),
                FCand("Synth 1:2"),
                FCand("Gloss on Synth 1:1:1", work_id="Gloss on Synth"),
            )
        return EMPTY

    env = Env(FakeSearcher(picky), standard_source())
    d = env.run("alpha beta gamma")
    assert QueryKind.RELAXED in {q.kind for q in d.queries}
    assert Strategy.RELAX in d.rounds[1].strategies
    assert d.passages


def test_tightened_adjacent_pair_queries_are_tried_after_relaxing() -> None:
    def picky(q: str) -> FResult:
        if q.split() == ["alpha", "beta"]:
            return result(
                FCand("Synth 1:1"),
                FCand("Synth 1:2"),
                FCand("Gloss on Synth 1:1:1", work_id="Gloss on Synth"),
            )
        return EMPTY

    env = Env(FakeSearcher(picky), standard_source())
    d = env.run("alpha beta gamma delta")
    assert QueryKind.TIGHTENED in {q.kind for q in d.queries}
    assert Strategy.TIGHTEN in d.rounds[1].strategies and d.passages


def test_evidence_features_are_recorded_for_every_round() -> None:
    env = Env(FakeSearcher(_two_primaries), standard_source(), config=NO_FANOUT)
    d = env.run()
    assert [e.round_no for e in d.evidence] == [r.round_no for r in d.rounds]
    counts = [e.n_passages for e in d.evidence]
    assert counts == sorted(counts)
    assert "no-commentary" in d.evidence[0].unmet


def test_no_query_is_ever_issued_twice_across_rounds() -> None:
    env = Env(FakeSearcher(lambda q: result(FCand("Synth 1:1", 0.5, 0.3))), FakeSource([H1]))
    d = env.run("synthetic widgets gadgets")
    hashes = [q.query_sha16 for q in d.queries]
    assert len(hashes) == len(set(hashes))


def test_stricter_thresholds_keep_the_loop_going() -> None:
    env = Env(thresholds=Thresholds(min_independent_works=5))
    d = env.run()
    assert d.complete is False
    assert len(d.rounds) >= 2


def test_a_failing_retriever_never_raises_and_abstains() -> None:
    def boom(q: str) -> FResult:
        raise RuntimeError("index offline")

    d = Env(FakeSearcher(boom)).run()
    assert d.category is ReleaseCategory.ABSTAIN and d.passages == ()
    assert d.stop_reason is StopReason.RETRIEVAL_ERROR
    assert any("retrieval call failed" in g for g in d.gaps)
    assert all(q.error for q in d.queries)


def test_a_failing_lookup_is_recorded_and_skipped() -> None:
    src = standard_source()
    src.raise_on_lookup.add("Synth 1:1")
    d = Env(standard_searcher(), src).run()
    assert "Synth 1:1" not in {p.ref for p in d.passages}
    assert any("retrieval call failed" in g for g in d.gaps)


def test_unreadable_candidates_are_reported() -> None:
    src = FakeSource([H1])  # 'Synth 1:2' is a candidate with no readable text
    d = Env(FakeSearcher(_two_primaries), src).run()
    assert any("could not be read" in g for g in d.gaps)


def test_low_retrieval_evidence_abstains() -> None:
    weak = FakeSearcher(lambda q: result(FCand("Synth 1:1", 0.5, 0.1), coverage=0.1))
    d = Env(weak, standard_source()).run()
    assert d.category is ReleaseCategory.ABSTAIN
    assert any("retrieval evidence is too weak" in g for g in d.gaps)


def test_concepts_missing_from_the_retrieved_text_abstain() -> None:
    d = Env().run("quantum zeppelin gizmos synthetic")  # 3 of 4 concepts appear nowhere
    assert d.category is ReleaseCategory.ABSTAIN
    assert any("most concepts" in g for g in d.gaps)


def test_a_partially_covered_question_is_flagged_but_not_abstained() -> None:
    d = Env().run("synthetic widgets zeppelin")  # 2 of 3 concepts present
    assert d.category is ReleaseCategory.RESEARCH_DOSSIER
    assert any("some concepts" in g for g in d.gaps)


def test_single_source_and_missing_commentary_are_cautions() -> None:
    d = Env(FakeSearcher(lambda q: result(FCand("Synth 1:1"))), FakeSource([H1, H2, H3])).run()
    codes = {f.code: f.severity for f in d.findings}
    assert codes["single-source"] is ConcernSeverity.CAUTION
    assert codes["no-commentary"] is ConcernSeverity.CAUTION
    assert d.category is ReleaseCategory.RESEARCH_DOSSIER and d.needs_human_review


def test_an_unresolved_recorded_dispute_is_a_caution_not_a_resolution() -> None:
    env = Env(
        FakeSearcher(_two_primaries),
        FakeSource([H1, H2, H3]),
    )
    env.add_edge(EdgeKind.DISAGREES_WITH, "Synth 1:1", "Synth 1:2", "e-d")
    d = env.run()
    assert any(f.code == "recorded-dispute" for f in d.findings)
    assert d.category is ReleaseCategory.RESEARCH_DOSSIER  # reported, never resolved by us


def test_a_resolved_policy_still_does_not_resolve_a_dispute_by_ranking() -> None:
    env = Env(FakeSearcher(_two_primaries), FakeSource([H1, H2, H3]))
    env.add_edge(EdgeKind.DISAGREES_WITH, "Synth 1:1", "Synth 1:2", "e-d")
    d = env.run(topic="t-none")
    assert d.policy_status == "no-approved-policy"
    assert "recorded-dispute" in {f.code for f in d.findings}


def test_authority_policy_names_never_reorder_passages() -> None:
    assert TopicPolicy.model_fields  # the policy type exists; no ranking field is used by the agent
    d = Env().run()
    assert d.ordering_basis == "retrieval-relevance-only"
    scores = [m.score for m in d.passage_meta if m.score is not None]
    assert scores == sorted(scores, reverse=True)


def test_budget_incomplete_dossier_still_lists_what_was_found() -> None:
    d = Env(budget=ResearchBudget(max_passages=1)).run()
    assert len(d.passages) == 1 and d.complete is False
    assert d.category is ReleaseCategory.RESEARCH_DOSSIER
    assert any("resource limit" in g for g in d.gaps)
