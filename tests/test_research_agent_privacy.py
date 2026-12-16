"""Privacy, determinism and code-rendered output of the research agent."""

from __future__ import annotations

import logging
import re
import socket
from collections.abc import Callable
from typing import NoReturn

import pytest
from pydantic import ValidationError

from myrabbi.classification.classes import QuestionClass as Q
from myrabbi.research import (
    ModelSet,
    ReleaseCategory,
    ResearchDossierV2,
    dialog_replies,
    render_text,
)
from myrabbi.research.agent import _kv
from myrabbi.research.model import Dossier
from myrabbi.research.model_roles import (
    DraftOutput,
    FakeCritic,
    FakeDraftExplainer,
    FakeQueryGenerator,
)
from myrabbi.research.queries import DEFAULT_HASH_KEY, hash_query
from myrabbi.validation.dialog import TEMPLATES, render
from tests.research_agent_helpers import (
    EMPTY,
    PROFILE,
    Env,
    FakeClock,
    FakeSearcher,
    FCand,
    FResult,
    result,
    standard_responder,
)

SENTINEL = "sentinelqx"
ID16 = re.compile(r"^[0-9a-f]{16}$")


def _leaks(d: ResearchDossierV2) -> bool:
    return SENTINEL in d.model_dump_json() or SENTINEL in repr(d)


def test_no_question_text_appears_anywhere_in_a_full_dossier() -> None:
    d = Env().run(f"synthetic widgets {SENTINEL} and synthetic {SENTINEL}two")
    assert d.queries and not _leaks(d)


def test_no_question_text_in_early_exit_dossiers() -> None:
    for kw in (
        {"qclass": Q.ROUTINE_PRACTICAL},
        {"qclass": Q.MEDICAL_EMERGENCY},
        {"required_facts": ("k",)},
    ):
        assert not _leaks(Env().run(f"{SENTINEL} widgets", **kw))


def test_no_question_text_in_an_abstaining_dossier() -> None:
    d = Env(FakeSearcher(lambda q: EMPTY)).run(f"{SENTINEL} unfindable")
    assert d.category is ReleaseCategory.ABSTAIN and not _leaks(d)


def test_follow_up_context_is_never_stored() -> None:
    d = Env().run("what about gadgets", context=(f"earlier {SENTINEL} turn about synthetic",))
    assert not _leaks(d)


def test_model_suggested_query_text_is_not_stored_either() -> None:
    gen = FakeQueryGenerator(queries=(f"synthetic {SENTINEL}three",))
    d = Env(models=ModelSet(query_generator=gen)).run()
    assert not _leaks(d) and any(q.origin == "model" for q in d.queries)


def test_queries_are_recorded_as_sixteen_hex_digit_hashes_only() -> None:
    env = Env()
    d = env.run()
    assert d.queries and all(ID16.match(q.query_sha16) for q in d.queries)
    assert d.queries[0].query_sha16 == hash_query(env.searcher.calls[0])
    assert {q.query_sha16 for q in d.queries} == {hash_query(c) for c in env.searcher.calls}


def test_query_hash_is_keyed_and_normalised() -> None:
    assert hash_query("Synthetic  WIDGETS!") == hash_query("synthetic widgets")
    assert hash_query("synthetic widgets", b"other-key") != hash_query("synthetic widgets")
    assert hash_query("synthetic widgets", DEFAULT_HASH_KEY) == hash_query("synthetic widgets")


def test_step_details_refuse_free_strings() -> None:
    assert _kv(a=1, b=True, c="research-dossier") == "a=1 b=1 c=research-dossier"
    with pytest.raises(ValueError, match="closed-vocabulary"):
        _kv(q="what is the law about widgets")  # a sentence could carry question text
    with pytest.raises(ValueError, match="closed-vocabulary"):
        _kv(q="UPPER")


def test_the_agent_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        Env().run(f"synthetic widgets {SENTINEL}")
    assert [r for r in caplog.records if "myrabbi.research" in r.name] == []
    assert SENTINEL not in caplog.text


def test_no_network_is_touched(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(*a: object, **k: object) -> NoReturn:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    assert Env(models=ModelSet(critics=(FakeCritic(),))).run().passages


def test_an_emergency_never_reaches_a_model_or_the_retriever() -> None:
    crit, expl = FakeCritic(), FakeDraftExplainer()
    env = Env(models=ModelSet(critics=(crit,), explainers=(expl,)))
    d = env.run(qclass=Q.MEDICAL_EMERGENCY)
    assert d.category is ReleaseCategory.ESCALATE
    assert crit.calls == 0 and expl.calls == 0 and env.searcher.calls == []


# ---- determinism ----------------------------------------------------------------------------


def test_same_inputs_give_the_same_dossier() -> None:
    a = Env(clock=FakeClock(0.01)).run()
    b = Env(clock=FakeClock(0.01)).run()
    assert a == b and a.model_dump_json() == b.model_dump_json()


def test_candidate_order_from_the_retriever_does_not_change_the_dossier() -> None:
    def shuffled(q: str) -> FResult:
        base = standard_responder(q)
        return FResult(tuple(reversed(base.candidates)), base.evidence, base.analysis)

    a = Env().run()
    b = Env(FakeSearcher(shuffled)).run()
    assert a.passages == b.passages and a.category == b.category
    assert [m.ref for m in a.passage_meta] == [m.ref for m in b.passage_meta]


def test_the_dossier_round_trips_through_json() -> None:
    d = Env().run()
    assert ResearchDossierV2.model_validate_json(d.model_dump_json()) == d


def test_the_dossier_is_immutable() -> None:
    d = Env().run()
    with pytest.raises(ValidationError):
        d.category = ReleaseCategory.ABSTAIN  # type: ignore[misc]


# ---- rendering by code ------------------------------------------------------------------------


def test_text_is_rendered_by_the_existing_code_renderer() -> None:
    d = Env().run()
    out = render_text(d)
    assert out.startswith("RESEARCH RESULTS - NOT GUIDANCE.")
    assert "synthetic widgets are discussed here first" in out and "not a ruling" in out
    assert isinstance(d.to_dossier(), Dossier)


def test_nothing_is_rendered_unless_the_category_is_a_research_dossier() -> None:
    assert render_text(Env().run(qclass=Q.ROUTINE_PRACTICAL)) == ""
    assert render_text(Env(FakeSearcher(lambda q: EMPTY)).run()) == ""


def test_model_draft_and_critic_notes_never_reach_rendered_text() -> None:
    expl = FakeDraftExplainer(output=DraftOutput("DRAFTSENTINEL “synthetic widgets are discussed”"))
    crit = FakeCritic()
    d = Env(models=ModelSet(explainers=(expl,), critics=(crit,))).run()
    assert "DRAFTSENTINEL" not in render_text(d)
    assert all("DRAFTSENTINEL" not in r.text for r in dialog_replies(d))


def test_dialog_replies_use_registered_templates_and_render() -> None:
    d = Env().run()
    replies = dialog_replies(d)
    assert replies and all(r.template in TEMPLATES for r in replies)
    for r in replies:
        assert render(r.template, r.params)  # the template engine accepts every slot
    assert replies[0].template == "catalog.commentary"
    assert "Gloss on Synth 1:1:1" in replies[0].text


def test_dialog_replies_for_each_category() -> None:
    practical = Env().run(qclass=Q.COMPLEX_PRACTICAL)
    assert [r.template for r in dialog_replies(practical)] == ["clarify.hand_to_rabbi"]
    needs = Env().run(required_facts=("meat-eaten-recently",))
    assert [r.template for r in dialog_replies(needs)] == ["clarify.hand_to_rabbi"]
    asked = dialog_replies(needs, trusted_prompts={"meat-eaten-recently": "Did you eat meat?"})
    assert asked[0].template == "clarify.ask" and asked[0].params == {"prompt": "Did you eat meat?"}
    assert dialog_replies(Env(FakeSearcher(lambda q: EMPTY)).run()) == ()


def test_unused_names_are_importable() -> None:
    f: Callable[[str], FResult] = standard_responder
    assert f("zzz") == EMPTY and FCand("x").ref == "x" and result().candidates == ()
    assert PROFILE.version == "v"
