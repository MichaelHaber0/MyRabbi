"""Run MyRabbi-Bench end to end and render machine- and human-readable results."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from myrabbi.evaluation.cases import BenchCase, load_cases
from myrabbi.evaluation.corpus import retrieval_library
from myrabbi.evaluation.metrics import Report, baseline_results, compute
from myrabbi.evaluation.suites import CaseResult, run_case
from myrabbi.routing.cost import CostGuard

MIN_CASES = 300  # V0 minimum
MIN_CASES_V1 = 750  # Phase 2 minimum (V0 engineering cases + V1 scenario cases)
V0_DIR = Path("bench/cases")
V1_DIR = Path("bench/cases_v1")


def run_all(cases: list[BenchCase]) -> list[CaseResult]:
    with retrieval_library() as ret:
        return [run_case(c, ret) for c in cases]


def load_all(case_dirs: Sequence[Path]) -> list[BenchCase]:
    cases: list[BenchCase] = []
    for d in case_dirs:
        cases.extend(load_cases(d))
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case ids across case directories")
    return cases


def execute(
    case_dir: Path | Sequence[Path], *, version: str = "V0", min_cases: int = MIN_CASES
) -> dict[str, Any]:
    dirs = [case_dir] if isinstance(case_dir, Path) else list(case_dir)
    cases = load_all(dirs)
    guard = CostGuard()
    results = run_all(cases)
    report = compute(cases, results, cost_usd=float(guard.spent_usd))
    base = {m: compute(cases, baseline_results(cases, m)) for m in ("abstain", "deliver")}
    return {
        "bench": f"MyRabbi-Bench {version} (engineering, synthetic)",
        "version": version,
        "min_cases": min_cases,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "case_count": len(cases),
        "meets_min_case_count": len(cases) >= min_cases,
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
            "All V0 and V1 cases were authored by the same engineering team that built the gates; "
            "no independently authored or hidden fixtures exist yet (BLOCKED: needs an independent "
            "author). Passing here is evidence of internal consistency, not of correctness.",
            "V1 expected values come from small set-logic oracles in bench/make_cases_v1.py or "
            "from design rules; several pin a specific safe level (abstain vs escalate) as a "
            "characterisation of current behaviour, not as halachic truth.",
            "Retrieval-quality (embeddings), model comparisons and WhatsApp transport are measured "
            "elsewhere (docs/research/); this bench never reports a religious-accuracy percentage "
            "and none should be inferred from it.",
        ],
    }


def render_markdown(r: dict[str, Any]) -> str:
    m = r["metrics"]

    def f(v: Any) -> str:
        return "n/a" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v))

    min_cases = r.get("min_cases", MIN_CASES)
    lines = [
        f"# MyRabbi-Bench {r.get('version', 'V0')} results",
        "",
        f"Generated {r['generated_at']} by `scripts/run_bench.py`. Cases: **{r['case_count']}** "
        f"(minimum {min_cases}: {'met' if r['meets_min_case_count'] else 'NOT met'}); "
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
    (out_dir / f"bench_{str(result.get('version', 'V0')).lower()}_results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    doc.write_text(render_markdown(result), encoding="utf-8")


__all__ = ["MIN_CASES", "Report", "execute", "render_markdown", "run_all", "write_results"]
