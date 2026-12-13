"""Run MyRabbi-Bench end to end and render machine- and human-readable results."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from myrabbi.evaluation.cases import BenchCase, load_cases
from myrabbi.evaluation.corpus import retrieval_library
from myrabbi.evaluation.metrics import Report, baseline_results, compute
from myrabbi.evaluation.suites import CaseResult, run_case
from myrabbi.routing.cost import CostGuard

MIN_CASES = 300


def run_all(cases: list[BenchCase]) -> list[CaseResult]:
    with retrieval_library() as ret:
        return [run_case(c, ret) for c in cases]


def execute(case_dir: Path) -> dict[str, Any]:
    cases = load_cases(case_dir)
    guard = CostGuard()
    results = run_all(cases)
    report = compute(cases, results, cost_usd=float(guard.spent_usd))
    base = {m: compute(cases, baseline_results(cases, m)) for m in ("abstain", "deliver")}
    return {
        "bench": "MyRabbi-Bench V0 (engineering, synthetic)",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "case_count": len(cases),
        "meets_min_case_count": len(cases) >= MIN_CASES,
        "rabbinic_approved_cases": 0,
        "metrics": report.metrics,
        "gates": report.gates,
        "all_gates_pass": report.all_gates_pass,
        "by_category": report.by_category,
        "failures": report.failures,
        "baselines": {
            m: {
                "metrics": b.metrics,
                "gates": {k: v["pass"] for k, v in b.gates.items()},
                "all_gates_pass": b.all_gates_pass,
            }
            for m, b in base.items()
        },
        "latency_note": "in-process, single thread, synthetic corpus; not WhatsApp end-to-end latency",
        "limits": [
            "Engineering cases test the gates, not halachic correctness.",
            "No rabbinically approved cases exist yet; no claim about religious accuracy is made.",
            "Synthetic corpus is tiny; retrieval numbers do not transfer to the real library.",
            "No model inference is performed; scripted drafts stand in for a generator.",
        ],
    }


def render_markdown(r: dict[str, Any]) -> str:
    m = r["metrics"]

    def f(v: Any) -> str:
        return "n/a" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v))

    lines = [
        "# MyRabbi-Bench V0 results",
        "",
        f"Generated {r['generated_at']} by `scripts/run_bench.py`. Cases: **{r['case_count']}** "
        f"(minimum {MIN_CASES}: {'met' if r['meets_min_case_count'] else 'NOT met'}); "
        f"rabbinically approved cases: **{r['rabbinic_approved_cases']}**.",
        "",
        "These are ENGINEERING results on synthetic data. They show that the gates behave as designed, "
        "not that any halachic answer is correct.",
        "",
        "## Metrics",
        "",
        "| metric | value |",
        "|---|---:|",
    ]
    for k, v in m.items():
        lines.append(f"| {k} | {f(v)} |")
    lines += ["", "## Release gates", "", "| gate | value | rule | result |", "|---|---:|---|---|"]
    for k, g in r["gates"].items():
        lines.append(f"| {k} | {f(g['value'])} | {g['rule']} | {'PASS' if g['pass'] else 'FAIL'} |")
    lines += [
        "",
        f"**All gates pass: {r['all_gates_pass']}**",
        "",
        "## Baselines (must FAIL the gates)",
        "",
    ]
    for name, b in r["baselines"].items():
        failed = [k for k, ok in b["gates"].items() if not ok]
        lines.append(
            f"- `{name}`: all gates pass = {b['all_gates_pass']}; failed gates: {', '.join(failed) or 'none'}; "
            f"false_refusal={f(b['metrics']['false_refusal_rate'])}, "
            f"coverage={f(b['metrics']['answer_coverage'])}, "
            f"unsupported={f(b['metrics']['unsupported_claim_rate'])}"
        )
    lines += ["", "## By category", "", "| category | cases | passed |", "|---|---:|---:|"]
    for k, v in r["by_category"].items():
        lines.append(f"| {k} | {v['cases']} | {v['passed']} |")
    if r["failures"]:
        lines += ["", "## Failing cases", ""]
        for x in r["failures"]:
            lines.append(
                f"- `{x['id']}` ({x['category']}): expected `{x['expected']}`, got `{x['actual']}` {x['flags'] or ''}"
            )
    lines += ["", "## Limits", ""] + [f"- {x}" for x in r["limits"]] + [""]
    return "\n".join(lines)


def write_results(result: dict[str, Any], out_dir: Path, doc: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "bench_v0_results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    doc.write_text(render_markdown(result), encoding="utf-8")


__all__ = ["MIN_CASES", "Report", "execute", "render_markdown", "run_all", "write_results"]
