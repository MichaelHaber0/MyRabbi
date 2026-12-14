# Testing

## Run
```bash
uv sync --frozen          # reproducible install from uv.lock
make check                # ruff, mypy (strict), secret scan, dependency verification, pytest
make bench                # MyRabbi-Bench V1 gates G1-G9 (scripts/run_bench.py; --v0 for V0 only)
uv run pytest             # tests only (warnings are errors)
```

## Philosophy
* Tests assert **fail-closed** behaviour: the dangerous path must be impossible, not merely unlikely.
* `filterwarnings = error`: unclosed resources fail the suite.
* All fixtures are **synthetic** (`TestFixture ...`) - never real religious text - so a test
  can never be mistaken for a source or smuggle in an unlicensed text.
* Gate-sabotage ("mutation") spot checks: 17 deliberate breakages of critical gates were
  each caught by the suite at Phase 0 completion (see PROJECT_STATE.md for the result).
  This is a manual one-off check, not an automated mutation-testing pipeline.

## Required Phase 0 foundation coverage
| Requirement | Test file |
|---|---|
| Invalid citations | `tests/test_citations.py` |
| Missing source information | `tests/test_sources.py` |
| Invalid source licenses | `tests/test_sources.py` |
| Unauthorized paid-provider activation | `tests/test_routing.py`, `tests/test_config.py` |
| Cross-user data access | `tests/test_privacy.py` |
| Missing environment variables | `tests/test_config.py` |
| Constitutional override attempts | `tests/test_constitution.py` |
| Duplicate inbound messages | `tests/test_pipeline.py` |
| Unverified outbound responses | `tests/test_outbound_gate.py`, `tests/test_pipeline.py` |
Supporting: `test_audit.py`, `test_secret_scan.py`, `test_poc_corpus.py`.

## Phase 1 coverage (461 tests passing at time of writing)
| Area | Test file(s) |
|---|---|
| 12 verification layers, bindings, replay, dissent, emergency notice | `tests/test_verification.py` |
| Library immutability, versioning, licences, RIGHTS_HOLD, ingest | `tests/test_library*.py`, `tests/test_hebrew_retrieval.py` |
| Hebrew/Aramaic normalisation and retrieval | `tests/test_hebrew_retrieval.py` |
| Authority graph, profiles, classifier | `tests/test_authority_profiles_classifier.py` |
| Bench engine, gates, trivial-baseline failure, mutation check, rabbinic loader | `tests/test_bench.py` |
| Idempotency, rate limit, encryption/rotation, injection isolation, adversarial Unicode | `tests/test_security_hardening.py` |

**Bench V0** (`scripts/run_bench.py`, 389 synthetic cases, 16 categories) is an *engineering regression suite*.
It has two self-checks: an always-abstain and an always-deliver baseline must each FAIL at least one gate, and a
deliberately broken authorizer must be caught. Passing it says nothing about religious correctness;
rabbinically approved cases use a separate signed format (`bench/rabbinic/FORMAT.md`) and there are none yet.

## Phase 2 coverage (697 tests passing at time of writing)
| Area | Test file(s) |
|---|---|
| Reviewed-answer library, reviewer directory, model identities refused | `tests/test_reviewed_library.py` |
| Scope matching / full-profile snapshot, authority policy, graph, research engine | `tests/test_authority_policy.py`, `tests/test_graph.py`, `tests/test_research.py` |
| Emergency-first routing, conversation layer, onboarding, clarification | `tests/test_emergency.py`, `tests/test_conversation.py` |
| Review workspace, reviewer CLI, candidate packages, key revocation file | `tests/test_review.py` |
| Persistent rate limiter, audit anchors, production replay-guard requirement | `tests/test_security_hardening.py`, `tests/test_verification.py` |
| Backup/restore (round trip, tamper, traversal, overwrite, secrets excluded) | `tests/test_ops_backup.py` |
| Bench V1 engine and G9 | `tests/test_bench_v1.py`, `tests/test_bench.py` |
| Rights-hold rules (modern works with unevidenced free labels), negative controls | `tests/test_rights_holds.py` |

**Bench V1** (752 cases = 389 V0 + 363 Phase 2 scenarios over 15 regression categories) runs the REAL verifier,
authorizer, reviewed library, directory, graph, policy book, message processor and conversation layer.
Expected values come from design oracles written separately from the code, but by the same author as the code
(same-author fixtures; no independent or hidden fixtures exist: BLOCKED). It found one real defect (model identities
enrollable as reviewers, D-057). It is a regression suite, **not** a measure of religious accuracy.

## What is NOT tested (yet)
* Any real WhatsApp transport or real model provider (none is implemented).
* Retrieval *relevance* and religious reasoning quality (only known-item mechanics were measured).
* Load/abuse behaviour and concurrency across processes (SQLite single-process assumption).
* Paraphrased prompt injection (screening is heuristic).
* Correctness of provider-asserted edition licences.
