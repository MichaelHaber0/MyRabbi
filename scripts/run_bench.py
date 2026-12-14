"""Run MyRabbi-Bench (V1 = V0 engineering cases + Phase 2 scenarios) and write results.

bench/results/bench_v1_results.json + docs/BENCH_V1_RESULTS.md. ``--v0`` runs the V0 set only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from myrabbi.evaluation.runner import (
    MIN_CASES,
    MIN_CASES_V1,
    V0_DIR,
    V1_DIR,
    execute,
    write_results,
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--v0", action="store_true", help="V0 set only")
    ap.add_argument("--extra-cases", action="append", default=[], help="additional case dir")
    ap.add_argument("--out", default="bench/results")
    ap.add_argument("--doc", default=None)
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()
    dirs = [V0_DIR] if a.v0 else [V0_DIR, V1_DIR]
    dirs += [Path(x) for x in a.extra_cases]
    version, floor = ("V0", MIN_CASES) if a.v0 else ("V1", MIN_CASES_V1)
    doc = Path(a.doc or f"docs/BENCH_{version}_RESULTS.md")
    result = execute(dirs, version=version, min_cases=floor)
    if not a.no_write:
        write_results(result, Path(a.out), doc)
    m = result["metrics"]
    print(
        f"cases={result['case_count']} passed={m['passed']} "
        f"all_gates_pass={result['all_gates_pass']} failures={len(result['failures'])}"
    )
    return 0 if result["all_gates_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
