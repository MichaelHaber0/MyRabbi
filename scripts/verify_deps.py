"""Dependency integrity checks (offline-capable).

1. ``uv.lock`` is consistent with ``pyproject.toml`` (``uv lock --check``).
2. Every locked third-party package comes from the PyPI registry and has sha256 hashes for every
   artifact (so ``uv sync --frozen`` verifies content, not just names/versions).
3. No direct URL / git / path dependencies except the project itself.

This does NOT audit for known vulnerabilities (that needs an advisory database: see SECURITY.md
for the status of ``pip-audit``/OSV checks) and cannot detect a malicious release published under
a correct hash. Exit code 1 on any violation.
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = "https://pypi.org/simple"


def main() -> int:
    problems: list[str] = []
    r = subprocess.run(
        ["uv", "lock", "--check"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if r.returncode != 0:
        problems.append(f"uv lock --check failed: {(r.stderr or r.stdout).strip()[:300]}")
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    n = 0
    for pkg in lock.get("package", []):
        name, src = pkg["name"], pkg.get("source", {})
        if "editable" in src or "virtual" in src:
            continue  # the project itself
        n += 1
        if src.get("registry") != REGISTRY:
            problems.append(f"{name}: unexpected source {src}")
        artifacts = list(pkg.get("wheels", [])) + ([pkg["sdist"]] if "sdist" in pkg else [])
        if not artifacts:
            problems.append(f"{name}: no artifacts locked")
        for a in artifacts:
            if not str(a.get("hash", "")).startswith("sha256:"):
                problems.append(f"{name}: artifact without sha256 hash: {a.get('url', '?')[:80]}")
    for p in problems:
        sys.stderr.write(f"FAIL {p}\n")
    sys.stdout.write(f"checked {n} third-party packages; problems: {len(problems)}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
