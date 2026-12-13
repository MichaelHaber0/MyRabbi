# Project State

**As of 2026-12-13 - Phase 0 complete; stopped before Phase 1 for architect review.**
Branch: `claude/zealous-ramanujan-8ujolk`. Costs incurred: **$0**.

Legend: IMPLEMENTED = code exists; TESTED = automated tests pass; PROPOSED = design only; BLOCKED = needs external decision.

| Area | Implemented | Tested | Notes |
|---|---|---|---|
| Repo, uv lockfile, ruff, mypy --strict, pytest, CI workflow, secret scanner | yes | yes (locally) | CI workflow is written but has NOT been observed running on GitHub yet |
| Constitution (15 articles, hash-pinned, immutable, generated .md) | yes | yes | Draft; 6 articles partial/planned - honest notes in file |
| Injection/override screen | yes (heuristic) | yes | Will miss paraphrases (SECURITY.md) |
| Source model + license policy + SQLite store | yes | yes | Default policy PD/CC0/CC-BY only |
| Exact citation verifier | yes | yes | Niqqud-sensitive; no fuzzy matching |
| Answer validator, sealed outbound, authority-claim guard, independent-verifier rule | yes | yes | Authority-claim check is a pattern guard rail |
| Provider routing, $0 CostGuard, no paid fallback | yes | yes | **No real provider client exists; allowlist is empty** |
| Config / env validation | yes | yes | |
| Mock WhatsApp transport + inbound dedupe | yes | yes | **No real WhatsApp transport exists** |
| Pseudonymous ids, per-user store, erasure, cross-user denial | yes | yes | |
| Audit log (hash-chained, PII-averse) | yes | yes | |
| Pipeline (end-to-end, fail-closed) | yes | yes | Phase 0 responder only abstains |
| PoC corpus (9 segments + 5 rejected controls) | yes | yes | Re-fetch verified: no drift |
| Retrieval, classification, reasoning, profiles, minhag, authority, escalation, evaluation | **no (stubs)** | no | PROPOSED |
| Real WhatsApp integration | **no** | no | BLOCKED (B-003) |
| Real model provider integration | **no** | no | BLOCKED (B-007) |

## Test results (actual, final run)
* `uv run pytest`: **233 passed**, 0 failed, warnings treated as errors.
* `ruff check` + `ruff format --check`: clean. `mypy --strict` (src, tests, scripts): no issues.
* `scripts/scan_secrets.py`: no secrets detected (heuristic).
* Gate-sabotage check (manual, one-off): 17 deliberate breakages of critical gates (citation check, seal check,
  dedupe, paid-provider block, spend tracking, cross-user check, license policy x4, constitution pin/recheck,
  screening, uncited claims, self-verification, budget) - **all 17 caught** by the suite; sources restored afterwards.
* Live: `fetch_poc_corpus.py` against the public Sefaria API stored 9 segments and rejected 5 controls;
  `--verify` re-fetch reported no drift.

## Not tested / not known
Any real transport or model; Hebrew/Aramaic retrieval or reasoning quality; behaviour under load or multi-process;
GitHub Actions execution; adversarial injection paraphrases.

## Milestone log
* 2026-12-13 Phase 0: repository foundation, constitution, enforcement skeleton, tests, three research reports (sources/licensing, WhatsApp, free models), PoC corpus, documentation set, handoff report.
