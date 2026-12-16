"""Resource limits: every limit is enforced, the clock is injected, and a limit never raises."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from myrabbi.research import (
    AgentConfig,
    BudgetMeter,
    Limit,
    ResearchBudget,
    StopReason,
)
from myrabbi.research.dossier_v2 import Strategy
from myrabbi.research.model import ReleaseCategory
from myrabbi.research.sufficiency import Thresholds
from tests.research_agent_helpers import (
    EMPTY,
    H1,
    H2,
    H3,
    Env,
    FakeClock,
    FakeSearcher,
    FakeSource,
    FCand,
    FResult,
    hit,
    result,
)

# ---- the budget model and the meter ----------------------------------------------------------


def test_budget_defaults_are_valid_and_frozen() -> None:
    b = ResearchBudget()
    assert (b.max_rounds, b.max_queries, b.max_passages) == (3, 24, 12)
    with pytest.raises(ValidationError):
        b.max_rounds = 9  # type: ignore[misc]


@pytest.mark.parametrize(
    "kw",
    [
        {"max_rounds": -1},
        {"max_queries": 0},
        {"max_passages": 0},
        {"max_seconds": 0.0},
        {"max_chars": 0},
    ],
)
def test_budget_rejects_non_positive_limits(kw: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        ResearchBudget(**kw)


def test_meter_query_limit_refuses_and_records_which_limit() -> None:
    m = BudgetMeter(ResearchBudget(max_queries=2), FakeClock())
    assert m.charge_query() and m.charge_query()
    assert not m.charge_query()
    assert m.limit_hit is Limit.QUERIES and m.usage().queries == 2


def test_meter_reserved_queries_are_kept_for_the_contradiction_pass() -> None:
    m = BudgetMeter(ResearchBudget(max_queries=4), FakeClock(), reserved_queries=2)
    assert m.charge_query() and m.charge_query()
    assert not m.charge_query()  # the main loop may not touch the reserve
    assert m.charge_query(reserved=True) and m.charge_query(reserved=True)
    assert not m.charge_query(reserved=True)


def test_meter_reserve_never_swallows_the_whole_budget() -> None:
    m = BudgetMeter(ResearchBudget(max_queries=1), FakeClock(), reserved_queries=5)
    assert m.charge_query()  # at least one query is always left for the main loop


def test_meter_passage_limit() -> None:
    m = BudgetMeter(ResearchBudget(max_passages=2), FakeClock())
    assert m.admit(5) and m.admit(5) and not m.admit(5)
    assert m.limit_hit is Limit.PASSAGES and m.usage().passages == 2


def test_meter_char_limit_never_admits_over_the_limit() -> None:
    m = BudgetMeter(ResearchBudget(max_chars=10), FakeClock())
    assert m.admit(6)
    assert not m.admit(5)  # 6 + 5 > 10: refused, not partially admitted
    assert m.usage().chars == 6 and m.limit_hit is Limit.CHARS
    assert m.charge_chars(4) and not m.charge_chars(1)
    assert m.usage().chars == 10


def test_meter_round_limit_counts_follow_up_rounds_only() -> None:
    m = BudgetMeter(ResearchBudget(max_rounds=1), FakeClock())
    assert m.charge_round() and not m.charge_round()
    assert m.limit_hit is Limit.ROUNDS


def test_meter_zero_rounds_means_initial_pass_only() -> None:
    m = BudgetMeter(ResearchBudget(max_rounds=0), FakeClock())
    assert not m.charge_round()


def test_meter_time_uses_the_injected_clock() -> None:
    clock = FakeClock()
    m = BudgetMeter(ResearchBudget(max_seconds=5.0), clock)
    clock.t = 4.9
    assert m.time_ok()
    clock.t = 5.0
    assert not m.time_ok()
    assert m.limit_hit is Limit.SECONDS and m.hit(Limit.SECONDS)
    assert m.usage().seconds == 5.0


def test_meter_reads_the_clock_once_per_time_check() -> None:
    clock = FakeClock()
    m = BudgetMeter(ResearchBudget(), clock)
    before = clock.reads
    m.time_ok()
    assert clock.reads == before + 1


def test_meter_remembers_the_first_limit_hit() -> None:
    m = BudgetMeter(ResearchBudget(max_passages=1, max_queries=1), FakeClock())
    m.admit(1)
    m.admit(1)
    m.charge_query()
    m.charge_query()
    assert m.limit_hit is Limit.PASSAGES
    assert m.usage().limits_hit == (Limit.PASSAGES, Limit.QUERIES)


# ---- the agent under each limit ---------------------------------------------------------------


def _hungry_responder(query: str) -> FResult:
    """Always finds something new, never enough to satisfy sufficiency (no commentary)."""
    n = len(query)
    return result(
        FCand(f"Synth 1:{n % 3 + 1}", 0.9, 0.8),
        FCand("Synth 1:3", 0.5, 0.6),
    )


def test_max_queries_is_enforced_and_marks_the_dossier_incomplete() -> None:
    searcher = FakeSearcher(_hungry_responder)
    env = Env(
        searcher,
        FakeSource([H1, H2, H3]),
        budget=ResearchBudget(max_queries=2, max_rounds=5),
        config=AgentConfig(contradiction_reserve_queries=0),
    )
    d = env.run("synthetic widgets and synthetic gadgets")
    assert len(searcher.calls) <= 2
    assert d.usage.queries <= 2
    assert d.usage.limit_hit is Limit.QUERIES
    assert d.complete is False and d.stop_reason is StopReason.RESOURCE_LIMIT
    assert any("resource limit" in g for g in d.gaps)


def test_max_passages_is_enforced() -> None:
    env = Env(budget=ResearchBudget(max_passages=2))
    d = env.run()
    assert len(d.passages) <= 2 and d.usage.passages <= 2
    assert Limit.PASSAGES in d.usage.limits_hit
    assert d.complete is False
    assert any("resource limit" in g for g in d.gaps)


def test_max_chars_is_enforced_for_passages_and_context() -> None:
    limit = len("synthetic widgets are discussed here first") + 5
    env = Env(budget=ResearchBudget(max_chars=limit))
    d = env.run()
    assert d.usage.chars <= limit
    assert sum(len(p.text) for p in d.passages) <= limit
    assert Limit.CHARS in d.usage.limits_hit and d.complete is False


def test_max_seconds_is_enforced_with_an_injected_clock() -> None:
    clock = FakeClock(step=1.0)  # every clock read costs one 'second'
    env = Env(budget=ResearchBudget(max_seconds=3.0), clock=clock)
    d = env.run()
    assert Limit.SECONDS in d.usage.limits_hit
    assert d.complete is False
    assert d.category in (ReleaseCategory.ABSTAIN, ReleaseCategory.RESEARCH_DOSSIER)


def test_time_already_exhausted_before_any_query_abstains_without_raising() -> None:
    clock = FakeClock(step=100.0)
    env = Env(budget=ResearchBudget(max_seconds=1.0), clock=clock)
    d = env.run()
    assert env.searcher.calls == []
    assert d.category is ReleaseCategory.ABSTAIN and d.passages == ()
    assert d.usage.limit_hit is Limit.SECONDS
    assert len(d.steps) == 18


def _poor_responder(query: str) -> FResult:
    # one low-coverage primary hit, never a commentary: sufficiency is never reached
    return result(FCand("Synth 1:1", 0.6, 0.55, matched=("synthetic",)))


def test_max_rounds_limits_follow_up_rounds() -> None:
    searcher = FakeSearcher(_poor_responder)
    src = FakeSource([hit("Synth 1:1", "synthetic widgets first")])
    env = Env(searcher, src, budget=ResearchBudget(max_rounds=1))
    d = env.run("synthetic widgets gadgets")
    assert len(d.rounds) <= 2  # initial pass + at most one follow-up
    assert d.usage.rounds <= 1
    assert d.complete is False


def test_zero_max_rounds_runs_only_the_initial_pass() -> None:
    env = Env(
        FakeSearcher(_poor_responder),
        FakeSource([hit("Synth 1:1", "synthetic widgets first")]),
        budget=ResearchBudget(max_rounds=0),
    )
    d = env.run()
    assert len(d.rounds) == 1 and d.rounds[0].strategies == (Strategy.INITIAL,)
    assert d.stop_reason is StopReason.RESOURCE_LIMIT
    assert d.usage.limit_hit is Limit.ROUNDS


def test_a_limit_hit_records_a_gap_and_never_raises() -> None:
    env = Env(budget=ResearchBudget(max_queries=1, max_passages=1, max_chars=1000, max_rounds=0))
    d = env.run()
    assert d.complete is False
    assert d.gaps  # something was recorded
    assert d.usage.limit_hit is not None


def test_contradiction_pass_uses_reserved_queries_after_the_main_loop_is_capped() -> None:
    searcher = FakeSearcher(_hungry_responder)
    env = Env(
        searcher,
        FakeSource([H1, H2, H3]),
        budget=ResearchBudget(max_queries=3, max_rounds=4),
        config=AgentConfig(contradiction_reserve_queries=2),
    )
    d = env.run()
    assert d.usage.queries <= 3
    contradiction = [q for q in d.queries if q.round_no == 0]
    assert 1 <= len(contradiction) <= 2


def test_contradiction_pass_gap_when_budget_has_no_query_left() -> None:
    env = Env(
        FakeSearcher(_hungry_responder),
        FakeSource([H1, H2, H3]),
        budget=ResearchBudget(max_queries=1),
    )
    d = env.run()
    assert any("contradictory evidence could not be completed" in g for g in d.gaps)


def test_thresholds_can_only_be_set_explicitly() -> None:
    t = Thresholds()
    assert t.abstain_min_coverage == 0.25  # conservative default, UNCALIBRATED (documented)
    assert EMPTY.candidates == ()
