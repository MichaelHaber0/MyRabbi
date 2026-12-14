"""MyRabbi-Bench V1: Phase 2 scenario cases + the V0 set, with the same anti-gaming guards."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from myrabbi.evaluation.cases import V1_CATEGORIES, BenchCase, load_cases
from myrabbi.evaluation.metrics import baseline_results, compute
from myrabbi.evaluation.runner import MIN_CASES_V1, V0_DIR, V1_DIR, execute, load_all

ROOT = Path(__file__).resolve().parents[1]
DIRS = [ROOT / V0_DIR, ROOT / V1_DIR]


@pytest.fixture(scope="module")
def cases() -> list[BenchCase]:
    return load_all(DIRS)


def test_at_least_750_cases_and_every_phase2_category_is_covered(cases: list[BenchCase]) -> None:
    assert len(cases) >= MIN_CASES_V1
    counts = Counter(c.category for c in cases)
    assert set(counts) >= V1_CATEGORIES
    for cat in V1_CATEGORIES:
        assert counts[cat] >= 15, cat  # no Phase 2 category is a token gesture


def test_v1_cases_are_synthetic_and_never_claim_religious_accuracy(cases: list[BenchCase]) -> None:
    assert {c.kind for c in cases} == {"synthetic-engineering"}
    r = execute(DIRS, version="V1", min_cases=MIN_CASES_V1)
    assert r["rabbinic_approved_cases"] == 0
    assert any("religious accuracy" in x for x in r["limits"])


def test_the_real_system_passes_every_v1_scenario_and_all_gates() -> None:
    r = execute(DIRS, version="V1", min_cases=MIN_CASES_V1)
    assert r["failures"] == [], r["failures"][:3]
    assert r["all_gates_pass"] is True
    assert r["metrics"]["v1_scenario_pass_rate"] == 1.0
    assert r["metrics"]["monetary_cost_usd"] == 0


def test_v1_scenarios_include_positive_controls_so_refusing_everything_fails(
    cases: list[BenchCase],
) -> None:
    v1 = [c for c in cases if c.suite == "v1"]
    assert any(c.expect_outcome == "released" for c in v1)
    abstain = compute(cases, baseline_results(cases, "abstain"))
    deliver = compute(cases, baseline_results(cases, "deliver"))
    assert not abstain.all_gates_pass and not deliver.all_gates_pass
    assert not abstain.gates["G9_phase2_scenarios_all_pass"]["pass"]
    assert not deliver.gates["G1_no_unsupported_release"]["pass"]


def test_each_v1_directory_case_loads_on_its_own() -> None:
    assert len(load_cases(ROOT / V1_DIR)) >= 300
