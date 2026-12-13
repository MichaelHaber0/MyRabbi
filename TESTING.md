# Testing

## Run
```bash
uv sync --frozen          # reproducible install from uv.lock
make check                # ruff, mypy (strict), secret scan, dependency verification, pytest
make bench                # MyRabbi-Bench V0 gates (scripts/run_bench.py)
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

## What is NOT tested (yet)
* Any real WhatsApp transport or real model provider (none is implemented).
* Retrieval *relevance* and religious reasoning quality (only known-item mechanics were measured).
* Load/abuse behaviour and concurrency across processes (SQLite single-process assumption).
* Paraphrased prompt injection (screening is heuristic).
* Correctness of provider-asserted edition licences.
