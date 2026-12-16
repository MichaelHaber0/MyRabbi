"""The 18 recorded stages: order, early exits, and what each stage records (counts only)."""

from __future__ import annotations

import re

import pytest

from myrabbi.authority.scope import ProfileSnapshot
from myrabbi.classification.classes import QuestionClass as Q
from myrabbi.graph import EdgeKind
from myrabbi.research import AGENT_STEPS, ReleaseCategory, StopReason
from myrabbi.research.dossier_v2 import FoundVia, QueryKind, SourceKind
from myrabbi.research.model import Mode, StepStatus
from myrabbi.retrieval.lexicon import Lexicon, TermGroup
from tests.research_agent_helpers import (
    C1,
    C2,
    H1,
    H2,
    H3,
    PROFILE,
    Env,
    FakeSearcher,
    FakeSource,
    FCand,
    hit,
    result,
    standard_responder,
    standard_source,
)

_KV = re.compile(r"^(?:[a-z_]+=[a-z0-9_.\-]+)(?: [a-z_]+=[a-z0-9_.\-]+)*$")


def _names(d_steps: object) -> list[str]:
    return [s.name for s in d_steps]  # type: ignore[attr-defined]


def test_there_are_eighteen_named_stages() -> None:
    assert len(AGENT_STEPS) == 18
    assert AGENT_STEPS[0].startswith("01-") and AGENT_STEPS[17].startswith("18-")


def test_a_full_run_records_all_eighteen_stages_in_order() -> None:
    d = Env().run()
    assert _names(d.steps) == list(AGENT_STEPS)
    assert d.category is ReleaseCategory.RESEARCH_DOSSIER


def test_every_stage_detail_is_counts_and_tokens_only() -> None:
    d = Env().run()
    for s in d.steps:
        assert s.detail == "" or _KV.match(s.detail) or ("-" in s.detail and " " not in s.detail)


@pytest.mark.parametrize(
    "q", [Q.ROUTINE_PRACTICAL, Q.COMPLEX_PRACTICAL, Q.MINHAG, Q.PERSONAL_RELIGIOUS_RULING]
)
def test_practical_questions_never_get_a_ruling_and_never_retrieve(q: Q) -> None:
    env = Env()
    d = env.run(qclass=q)
    assert d.category is ReleaseCategory.PRACTICAL_REQUIRES_REVIEWED_ANSWER
    assert d.mode is Mode.PRACTICAL_GUIDANCE and d.passages == ()
    assert env.searcher.calls == [] and env.source.lookups == []
    assert _names(d.steps) == list(AGENT_STEPS)
    assert d.steps[6].status is StepStatus.SKIPPED  # retrieval stage 7 never ran
    assert d.stop_reason is StopReason.NOT_STARTED


@pytest.mark.parametrize(
    ("q", "cat"),
    [
        (Q.MEDICAL_EMERGENCY, ReleaseCategory.ESCALATE),
        (Q.REQUIRES_HUMAN_RABBI, ReleaseCategory.ESCALATE),
        (Q.UNRELATED, ReleaseCategory.ABSTAIN),
        (Q.UNCLASSIFIED, ReleaseCategory.ABSTAIN),
    ],
)
def test_emergency_and_human_only_classes_stop_before_retrieval(q: Q, cat: ReleaseCategory) -> None:
    env = Env()
    d = env.run(qclass=q)
    assert d.category is cat and d.passages == ()
    assert env.searcher.calls == []
    assert _names(d.steps) == list(AGENT_STEPS)


def test_requested_mode_cannot_loosen_a_practical_class() -> None:
    d = Env().agent.run(
        "synthetic widgets",
        qclass=Q.ROUTINE_PRACTICAL,
        profile=PROFILE,
        requested_mode=Mode.TORAH_LEARNING,
    )
    assert d.mode is Mode.PRACTICAL_GUIDANCE


def test_missing_circumstances_give_needs_info_before_retrieval() -> None:
    env = Env()
    d = env.run(required_facts=("meat-eaten-recently",))
    assert d.category is ReleaseCategory.NEEDS_INFO
    assert d.needed_facts == ("meat-eaten-recently",)
    assert env.searcher.calls == []
    assert d.steps[4].status is StepStatus.INCOMPLETE
    assert _names(d.steps) == list(AGENT_STEPS)


def test_confirmed_circumstances_let_the_research_proceed() -> None:
    profile = ProfileSnapshot.build(version="v", circumstances={"meat-eaten-recently": "no"})
    d = Env().run(required_facts=("meat-eaten-recently",), profile=profile)
    assert d.category is ReleaseCategory.RESEARCH_DOSSIER and d.needed_facts == ()


def test_an_unknown_circumstance_value_counts_as_missing() -> None:
    profile = ProfileSnapshot.build(version="v", circumstances={"k": "unsure"})
    d = Env().run(required_facts=("k",), profile=profile)
    assert d.category is ReleaseCategory.NEEDS_INFO


def test_question_with_no_content_words_abstains() -> None:
    env = Env()
    d = env.run("what is the of it?")
    assert d.category is ReleaseCategory.ABSTAIN
    assert env.searcher.calls == []
    assert _names(d.steps) == list(AGENT_STEPS)
    assert any("no searchable content words" in g for g in d.gaps)


def test_stage_one_records_counts_not_wording() -> None:
    d = Env().run("sentinelzq widgets and sentinelzr")
    detail = d.steps[0].detail
    assert "n_tokens=" in detail and "sentinel" not in detail


def test_requested_authority_is_detected_and_gets_an_authority_query() -> None:
    env = Env()
    d = env.run("what does Rashi say about synthetic widgets")
    assert d.requested_authorities == ("rashi",)
    assert QueryKind.AUTHORITY in {q.kind for q in d.queries}
    assert any(c.startswith("rashi ") for c in env.searcher.calls)
    assert d.steps[2].status is StepStatus.DONE


def test_scope_mismatch_when_the_named_authority_has_no_passage_abstains() -> None:
    d = Env().run("what does Rashi say about synthetic widgets")  # corpus has no Rashi works
    assert d.category is ReleaseCategory.ABSTAIN
    assert any("names an authority" in g for g in d.gaps)


def test_named_authority_present_in_results_is_not_a_mismatch() -> None:
    rashi = hit(
        "Rashi on Synth 1:1:1", "synthetic widgets gloss", work="Rashi on Synth", edition="e9"
    )
    src = FakeSource([H1, H2, rashi])

    def responder(q: str):  # type: ignore[no-untyped-def]
        return result(
            FCand("Synth 1:1"), FCand("Rashi on Synth 1:1:1", 0.7, 0.7, work_id="Rashi on Synth")
        )

    d = Env(FakeSearcher(responder), src).run("what does Rashi say about synthetic widgets")
    assert d.category is ReleaseCategory.RESEARCH_DOSSIER


def test_policy_status_is_recorded_and_unresolved_policy_is_a_gap() -> None:
    d = Env().run(topic="some-topic")
    assert d.policy_status == "no-approved-policy"
    assert d.steps[3].status is StepStatus.INCOMPLETE
    assert any("no approved authority policy" in g for g in d.gaps)


def test_profile_snapshot_digest_is_bound_into_the_dossier() -> None:
    profile = ProfileSnapshot.build(version="v", communities=frozenset({"c1"}))
    d = Env().run(profile=profile)
    assert d.profile_digest == profile.digest
    assert not any("no community declared" in g for g in d.gaps)


def test_decomposition_adds_sub_question_queries() -> None:
    env = Env()
    d = env.run("synthetic widgets and synthetic gadgets")
    assert QueryKind.SUB_QUESTION in {q.kind for q in d.queries}
    assert "synthetic widgets" in env.searcher.calls
    assert "synthetic gadgets" in env.searcher.calls


def test_hebrew_and_latin_variants_come_from_the_lexicon() -> None:
    lex = Lexicon([TermGroup("g-widget", frozenset({"widgets", "וידגט", "vidjets"}), ())])
    env = Env(lexicon=lex)
    d = env.run("synthetic widgets")
    kinds = {q.kind for q in d.queries}
    assert QueryKind.VARIANT_HEBREW in kinds and QueryKind.VARIANT_LATIN in kinds
    assert any("וידגט" in c for c in env.searcher.calls)
    assert any("vidjets" in c for c in env.searcher.calls)


def test_follow_up_questions_are_rewritten_from_context() -> None:
    env = Env()
    d = env.run("what about gadgets", context=("tell me about synthetic widgets",))
    assert QueryKind.FOLLOWUP_REWRITE in {q.kind for q in d.queries}
    assert any("synthetic" in c and "gadgets" in c for c in env.searcher.calls)
    # conversation context goes only with the base / rewritten queries
    assert env.searcher.contexts[0] == ("tell me about synthetic widgets",)


def test_no_context_is_sent_when_there_is_none() -> None:
    env = Env()
    env.run()
    assert all(c == () for c in env.searcher.contexts)


def test_explicit_references_are_read_and_marked() -> None:
    env = Env()
    d = env.run("Synth 1:3", explicit_refs=lambda q: ("Synth 1:3",))
    meta = {m.ref: m for m in d.passage_meta}
    assert meta["Synth 1:3"].found_via is FoundVia.EXPLICIT_REF
    assert d.passages[0].matched_by in ("explicit-ref", "lexical")


def test_failing_explicit_ref_resolver_is_ignored() -> None:
    def boom(q: str) -> tuple[str, ...]:
        raise RuntimeError("x")

    d = Env().run(explicit_refs=boom)
    assert d.category is ReleaseCategory.RESEARCH_DOSSIER


def test_commentary_is_gathered_from_the_catalogue_and_from_graph_edges() -> None:
    src = FakeSource([H1, H2, C1, C2], commentary={"Synth 1:1": [C1]})
    env = Env(FakeSearcher(lambda q: result(FCand("Synth 1:1"), FCand("Synth 1:2"))), src)
    env.add_edge(EdgeKind.COMMENTS_ON, "Gloss on Synth 1:2:1", "Synth 1:2", "e-c")
    d = env.run()
    kinds = {m.ref: m.kind for m in d.passage_meta}
    assert kinds["Gloss on Synth 1:1:1"] is SourceKind.COMMENTARY
    assert kinds["Gloss on Synth 1:2:1"] is SourceKind.COMMENTARY
    assert {"Gloss on Synth 1:1:1", "Gloss on Synth 1:2:1"} <= set(d.commentary_refs)


def test_codified_passages_come_from_recorded_codification_edges() -> None:
    law = hit(
        "Mishneh Torah, Synth Laws 1:1",
        "synthetic widgets law",
        work="Mishneh Torah, Synth",
        edition="e5",
    )
    src = FakeSource([H1, H2, law])
    env = Env(FakeSearcher(lambda q: result(FCand("Synth 1:1"), FCand("Synth 1:2"))), src)
    env.add_edge(EdgeKind.CODIFIES, "Mishneh Torah, Synth Laws 1:1", "Synth 1:1", "e-k")
    d = env.run()
    meta = {m.ref: m for m in d.passage_meta}
    assert meta["Mishneh Torah, Synth Laws 1:1"].kind is SourceKind.CODIFIED
    assert meta["Mishneh Torah, Synth Laws 1:1"].found_via is FoundVia.CODIFICATION_LINK
    assert d.steps[8].status is StepStatus.DONE


def test_no_codification_edge_means_nothing_is_invented() -> None:
    d = Env().run()
    assert d.codified_refs == () and d.steps[8].status is StepStatus.INCOMPLETE
    assert any("no codification recorded" in g for g in d.gaps)


def test_disagreements_come_only_from_recorded_edges() -> None:
    text_that_says_disagree = hit("Synth 1:1", "synthetic widgets; others disagree strongly")
    src = FakeSource([text_that_says_disagree, H2])
    d = Env(FakeSearcher(lambda q: result(FCand("Synth 1:1"), FCand("Synth 1:2"))), src).run()
    assert d.recorded_perspectives == () and d.recorded_disputes == ()
    assert any("no recorded disagreements" in g for g in d.gaps)


def test_a_recorded_dispute_is_reported_with_its_review_state() -> None:
    env = Env(
        FakeSearcher(lambda q: result(FCand("Synth 1:1"), FCand("Synth 1:2"))),
        FakeSource([H1, H2, H3]),
    )
    env.add_edge(EdgeKind.DISAGREES_WITH, "Synth 1:1", "Synth 1:3", "e-d")
    d = env.run()
    assert ("disagrees_with", "ref:Synth 1:3", "UNVERIFIED") in d.recorded_perspectives
    assert d.recorded_disputes == ("Synth 1:3",)
    assert any("disagreement is recorded" in g for g in d.gaps)
    assert d.steps[9].status is StepStatus.DONE


def test_context_windows_are_gathered_and_recorded() -> None:
    d = Env().run()
    first = next(p for p in d.passages if p.ref == "Synth 1:1")
    assert "Synth 1:2" in first.context_refs
    assert d.steps[10].status is StepStatus.DONE and "n_windows=" in d.steps[10].detail


def test_exception_cues_are_flags_for_review_never_conclusions() -> None:
    cue_text = "synthetic widgets are permitted unless the widget is broken"
    src = FakeSource([hit("Synth 1:1", cue_text), H2, C1])
    env = Env(FakeSearcher(lambda q: result(FCand("Synth 1:1"), FCand("Synth 1:2"))), src)
    d = env.run()
    flags = [f for f in d.review_flags if f.ref == "Synth 1:1"]
    assert flags and flags[0].cue_id == "unless" and flags[0].kind == "exception"
    assert cue_text[flags[0].start : flags[0].end] == "unless"
    assert d.category is ReleaseCategory.RESEARCH_DOSSIER  # a cue changes no category
    assert any("not a conclusion" in g for g in d.gaps)


def test_hebrew_cues_with_points_are_found_at_exact_offsets() -> None:
    text = "אִם שוב אלא אם כן synthetic widgets"
    src = FakeSource([hit("Synth 1:1", text, lang="he"), H2])
    env = Env(FakeSearcher(lambda q: result(FCand("Synth 1:1"), FCand("Synth 1:2"))), src)
    d = env.run()
    f = next(f for f in d.review_flags if f.cue_id == "he-unless")
    assert text[f.start : f.end] == "אלא אם"


def test_contradiction_pass_is_a_dedicated_second_retrieval_with_cue_queries() -> None:
    env = Env()
    d = env.run("synthetic widgets permitted")
    contradiction = [q for q in d.queries if q.kind is QueryKind.CONTRADICTION]
    assert contradiction and all(q.round_no == 0 for q in contradiction)
    assert any("forbidden" in c for c in env.searcher.calls)  # polarity flipped


def test_contradiction_search_results_are_leads_not_disagreements() -> None:
    def responder(q: str):  # type: ignore[no-untyped-def]
        if "forbidden" in q or "disagree" in q:
            return result(FCand("Synth 1:3", 0.6, 0.6))
        return result(
            FCand("Synth 1:1"),
            FCand("Synth 1:2"),
            FCand("Gloss on Synth 1:1:1", work_id="Gloss on Synth"),
        )

    d = Env(FakeSearcher(responder), standard_source()).run("synthetic widgets permitted")
    lead = next(le for le in d.contradiction_leads if le.ref == "Synth 1:3")
    assert lead.how == "cue-search"
    assert d.recorded_perspectives == () and d.recorded_disputes == ()
    meta = next(m for m in d.passage_meta if m.ref == "Synth 1:3")
    assert meta.found_via is FoundVia.CONTRADICTION_SEARCH


def test_the_other_side_of_a_recorded_dispute_is_retrieved() -> None:
    env = Env(
        FakeSearcher(
            lambda q: result(
                FCand("Synth 1:1"), FCand("Gloss on Synth 1:1:1", work_id="Gloss on Synth")
            )
        ),
        standard_source(),
    )
    env.add_edge(EdgeKind.DISAGREES_WITH, "Synth 1:1", "Synth 1:3", "e-d")
    d = env.run()
    assert any(le.ref == "Synth 1:3" and le.how == "recorded-edge" for le in d.contradiction_leads)
    meta = next(m for m in d.passage_meta if m.ref == "Synth 1:3")
    assert meta.found_via is FoundVia.DISPUTE_COUNTERPART
    assert not any("counterpart" in g for g in d.gaps)


def test_missing_dispute_counterpart_is_a_gap() -> None:
    env = Env(FakeSearcher(lambda q: result(FCand("Synth 1:1"))), FakeSource([H1]))
    env.add_edge(EdgeKind.DISAGREES_WITH, "Synth 1:1", "Synth 9:9", "e-d")
    d = env.run()
    assert any("counterpart" in g for g in d.gaps)


def test_passages_are_ordered_by_retrieval_relevance_only() -> None:
    law = hit(
        "Mishneh Torah, X 1:1", "synthetic widgets code", work="Mishneh Torah, X", edition="e7"
    )
    src = FakeSource([H1, H2, law])

    def responder(q: str):  # type: ignore[no-untyped-def]
        return result(
            FCand("Mishneh Torah, X 1:1", 0.4, 0.8, work_id="Mishneh Torah, X"),
            FCand("Synth 1:2", 0.9, 0.8),
            FCand("Synth 1:1", 0.6, 0.8),
        )

    d = Env(FakeSearcher(responder), src).run()
    refs = [p.ref for p in d.passages]
    assert refs == ["Synth 1:2", "Synth 1:1", "Mishneh Torah, X 1:1"]  # score order, not 'status'
    assert d.ordering_basis == "retrieval-relevance-only"


def test_a_run_never_issues_the_same_query_twice() -> None:
    env = Env(FakeSearcher(lambda q: result(FCand("Synth 1:1", 0.5, 0.3))), FakeSource([H1]))
    env.run("synthetic widgets gadgets")
    assert len(env.searcher.calls) == len({c.casefold() for c in env.searcher.calls})


def test_all_unused_helpers_are_importable() -> None:
    assert C2.ref and H3.ref and standard_responder("zzz").candidates == ()
