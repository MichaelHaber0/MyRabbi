# Testing

## Run
```bash
uv sync --frozen          # reproducible install from uv.lock
make check                # ruff + ruff format --check + mypy (strict) + secret scan + pytest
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

## What is NOT tested (yet)
* Any real WhatsApp transport or real model provider (none is implemented).
* Hebrew/Aramaic retrieval quality, religious reasoning quality (MyRabbi-Bench is PROPOSED).
* Load/abuse behaviour, concurrency across processes (SQLite single-process assumption).
* Whether the heuristic injection screen catches adversarial paraphrases (it will not catch all).
