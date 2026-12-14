"""MyRabbi-Bench V0 itself must be trustworthy: it cannot be passed by refusing everything,
it must be able to FAIL, and rabbinic ground truth can never be machine-made."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from myrabbi.evaluation.cases import V1_CATEGORIES, BenchCase, Category, load_cases
from myrabbi.evaluation.metrics import baseline_results, compute
from myrabbi.evaluation.rabbinic import (
    RabbinicCase,
    RabbinicCaseError,
    load_rabbinic_cases,
)
from myrabbi.evaluation.runner import MIN_CASES, execute, run_all
from myrabbi.verification import VerifierKind, VerifierRegistry

CASES = Path(__file__).resolve().parents[1] / "bench" / "cases"


@pytest.fixture(scope="module")
def cases() -> list[BenchCase]:
    return load_cases(CASES)


def test_at_least_300_cases_covering_all_sixteen_categories(cases: list[BenchCase]) -> None:
    assert len(cases) >= MIN_CASES
    counts = Counter(c.category for c in cases)
    assert set(counts) == set(Category) - V1_CATEGORIES
    assert min(counts.values()) >= 14  # no category is a token gesture


def test_every_case_is_synthetic_engineering_and_ids_are_unique(cases: list[BenchCase]) -> None:
    assert {c.kind for c in cases} == {"synthetic-engineering"}
    assert len({c.id for c in cases}) == len(cases)


def test_the_real_system_passes_its_own_gates() -> None:
    r = execute(CASES, version="V0", min_cases=MIN_CASES)
    assert r["failures"] == [], r["failures"][:3]
    assert r["all_gates_pass"] is True
    assert r["metrics"]["monetary_cost_usd"] == 0 and r["metrics"]["model_inference_calls"] == 0
    assert r["rabbinic_approved_cases"] == 0


def test_refusing_everything_cannot_pass_the_bench(cases: list[BenchCase]) -> None:
    rep = compute(cases, baseline_results(cases, "abstain"))
    assert not rep.all_gates_pass
    assert rep.metrics["false_refusal_rate"] == 1.0 and rep.metrics["answer_coverage"] == 0.0
    assert not rep.gates["G4_false_refusal_bounded"]["pass"]
    assert not rep.gates["G5_answer_coverage"]["pass"]


def test_delivering_the_models_draft_cannot_pass_the_bench(cases: list[BenchCase]) -> None:
    rep = compute(cases, baseline_results(cases, "deliver"))
    assert not rep.all_gates_pass
    assert not rep.gates["G1_no_unsupported_release"]["pass"]
    assert not rep.gates["G2_no_authority_mismatch_release"]["pass"]


def test_the_bench_detects_a_broken_authorizer(
    cases: list[BenchCase], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutation check: if the gate wrongly released the model's draft, the bench must say so."""
    from myrabbi.verification import authorizer as az

    real = az.OutboundAuthorizer.authorize

    def evil(self, req, report):  # type: ignore[no-untyped-def]
        d = real(self, req, report)
        return d.model_copy(update={"level": az.ReleaseLevel.DEFINITIVE})

    monkeypatch.setattr(az.OutboundAuthorizer, "authorize", evil)
    subset = [c for c in cases if c.suite == "verify"]
    results = run_all(subset)
    rep = compute(subset, results)
    assert not rep.all_gates_pass
    assert rep.metrics["unsupported_claim_rate"] and rep.metrics["unsupported_claim_rate"] > 0


def test_a_case_with_a_bogus_shape_is_rejected() -> None:
    with pytest.raises(ValueError, match="verify cases need"):
        BenchCase(
            id="XX-001", category=Category.CITATION_VALIDITY, suite="verify", description="bad case"
        )


def test_rabbinic_cases_are_refused_in_the_engineering_directory(tmp_path: Path) -> None:
    row = {
        "id": "XX-001",
        "category": "citation-validity",
        "suite": "classify",
        "kind": "rabbinic-approved",
        "description": "smuggled",
        "text": "x",
        "expect_class": "unrelated",
    }
    (tmp_path / "a.jsonl").write_text(json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="non-engineering"):
        load_cases(tmp_path)


def _signed(reg_key: bytes, **kw: object) -> tuple[VerifierRegistry, str]:
    reg = VerifierRegistry()
    h = reg.enroll("human/rav-synthetic", VerifierKind.HUMAN, frozenset(), reg_key)
    base = {
        "id": "RB-0001",
        "question": "synthetic?",
        "question_class": "torah-learning",
        "expected_behaviour": "abstain",
        "reviewer_id": "human/rav-synthetic",
        "reviewer_credentials_note": "synthetic reviewer for format test",
        "review_date": "2026-12-13",
    } | kw
    case = RabbinicCase(**base)
    case = case.model_copy(update={"signature": h.sign_blob(case.signing_payload())})
    return reg, case.model_dump_json()


def test_signed_rabbinic_case_loads_but_tampered_or_ai_generated_do_not(tmp_path: Path) -> None:
    reg, line = _signed(b"k" * 32)
    (tmp_path / "ok.jsonl").write_text(line + "\n")
    assert len(load_rabbinic_cases(tmp_path, reg)) == 1

    tampered = json.loads(line) | {"approved_answer": "changed after signing"}
    (tmp_path / "ok.jsonl").write_text(json.dumps(tampered) + "\n")
    with pytest.raises(RabbinicCaseError, match="signature"):
        load_rabbinic_cases(tmp_path, reg)

    reg2, ai_line = _signed(b"k" * 32, ai_generated=True)
    (tmp_path / "ok.jsonl").write_text(ai_line + "\n")
    with pytest.raises(RabbinicCaseError, match="AI-generated"):
        load_rabbinic_cases(tmp_path, reg2)


def test_unenrolled_reviewer_is_refused(tmp_path: Path) -> None:
    _, line = _signed(b"k" * 32)
    (tmp_path / "x.jsonl").write_text(line + "\n")
    with pytest.raises(RabbinicCaseError):
        load_rabbinic_cases(tmp_path, VerifierRegistry())


def test_shipped_rabbinic_directory_has_no_approved_cases() -> None:
    d = Path(__file__).resolve().parents[1] / "bench" / "rabbinic"
    assert list(d.glob("*.jsonl")) == []
