"""Minimal secret scanner for tracked/staged files (no network, no dependencies).

Limits (honest): regex heuristics for common token shapes + high-entropy assignments.
It is a safety net, NOT a replacement for keeping secrets out of the repo, and it will
miss novel formats. Exit code 1 on any finding.
"""

from __future__ import annotations

import math
import re
import subprocess
import sys
from pathlib import Path

PATTERNS: dict[str, re.Pattern[str]] = {
    "private-key-block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY"),
    "aws-access-key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "github-token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}\b"),
    "slack-token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    "openai-style-key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    "google-api-key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "groq-key": re.compile(r"\bgsk_[A-Za-z0-9]{20,}\b"),
    "huggingface-token": re.compile(r"\bhf_[A-Za-z0-9]{30,}\b"),
    "meta-access-token": re.compile(r"\bEA[A-Za-z0-9]{40,}\b"),
}
ASSIGNMENT = re.compile(
    r"""(?ix)\b(?:api[_-]?key|secret|token|password|passwd|pepper)\b\s*[:=]\s*["']?([A-Za-z0-9+/_\-=]{20,})["']?"""
)
SKIP_SUFFIXES = {".lock", ".png", ".jpg", ".sha256"}
# Lines containing this marker are explicitly vetted (e.g. documentation examples).
ALLOW_MARKER = "secret-scan: allow"


def entropy(s: str) -> float:
    return -sum((s.count(c) / len(s)) * math.log2(s.count(c) / len(s)) for c in set(s))


def scan_text(text: str) -> list[str]:
    findings: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if ALLOW_MARKER in line:
            continue
        for name, pat in PATTERNS.items():
            if pat.search(line):
                findings.append(f"line {lineno}: {name}")
        m = ASSIGNMENT.search(line)
        if m and entropy(m.group(1)) > 3.5:
            findings.append(f"line {lineno}: high-entropy secret-like assignment")
    return findings


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [Path(p) for p in out.splitlines() if p]


def main() -> int:
    bad = 0
    for path in tracked_files():
        if path.suffix in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for finding in scan_text(text):
            print(f"{path}: {finding}")
            bad += 1
    if bad:
        print(f"\n{bad} potential secret(s) found", file=sys.stderr)
        return 1
    print("no secrets detected (heuristic scan)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
