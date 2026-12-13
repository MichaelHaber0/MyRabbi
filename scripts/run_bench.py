"""Run MyRabbi-Bench V0 and write bench/results/bench_v0_results.json + docs/BENCH_V0_RESULTS.md."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from myrabbi.evaluation.runner import execute, write_results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="bench/cases")
    ap.add_argument("--out", default="bench/results")
    ap.add_argument("--doc", default="docs/BENCH_V0_RESULTS.md")
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()
    result = execute(Path(a.cases))
    if not a.no_write:
        write_results(result, Path(a.out), Path(a.doc))
    m = result["metrics"]
    print(
        f"cases={result['case_count']} passed={m['passed']} "
        f"all_gates_pass={result['all_gates_pass']} failures={len(result['failures'])}"
    )
    return 0 if result["all_gates_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
