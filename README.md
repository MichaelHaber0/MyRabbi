# MyRabbi

An independent, **source-grounded, constitutionally governed** Torah research and learning
assistant intended to operate exclusively through WhatsApp. Accuracy outranks speed, satisfaction
and answer completion: **when MyRabbi cannot substantiate an answer from verified, licensed sources,
it abstains.** It is a research tool, not a rabbi, and never issues rulings.

> **Status: Phase 1 (knowledge infrastructure and religious accuracy) engineering complete on a draft PR, awaiting
> architect review. Production deployment is NOT authorised; nothing is deployed, no messaging platform or AI model is
> connected.** Today the system can only (a) quote whole stored segments of an exactly-requested reference,
> system-rendered, and (b) abstain/escalate. It cannot answer interpretive or practical halachic questions, by design.
> See PROJECT_STATE.md and docs/HANDOFF_PHASE1.md for exactly what is implemented, tested, proposed, unverified and blocked.

## Principles (enforced in code, outside any generative model)
* Every substantive claim needs an exactly-verified citation to a locally stored, license-permitted edition, and must pass 12 separate verification layers.
* A model can draft, never verify itself, approve output, or change the rules.
* Fail closed: any failed or unrunnable check -> a fixed notice, never a best-effort answer.
* $0 budget: free inference only, no silent paid fallback, any spend halts the system.
* Privacy: pseudonymous users, strict per-user isolation, no PII in logs.

## Quick start
```bash
uv sync --frozen        # reproducible install (Python >= 3.12)
make check              # ruff, mypy --strict, secret scan, pytest
cp .env.example .env    # then fill in the required variables (never commit .env)
```
To refresh the proof-of-concept corpus (public read-only Sefaria API, free):
```bash
uv run python scripts/fetch_poc_corpus.py            # regenerate data/poc/
uv run python scripts/fetch_poc_corpus.py --verify   # re-fetch and report drift
```

## Documents
| File | Purpose |
|---|---|
| CONSTITUTION.md | Generated from the hash-pinned machine-readable constitution |
| ARCHITECTURE.md | Modules, message flow, implemented-vs-proposed status |
| PROJECT_STATE.md | Current status, milestone log, test results |
| DECISIONS.md / BLOCKERS.md | Architectural decisions and unresolved questions |
| SECURITY.md / COST_POLICY.md / TESTING.md | Threat model & limits, $0 rules, test strategy |
| SOURCE_POLICY.md / AUTHORITY_POLICY.md | Licensing rules, authority/minhag stance |
| ROADMAP.md | Phased plan; CLAUDE.md = contributor/AI-engineer instructions |
| docs/research/ | Sources, WhatsApp and free-model research (dated, cited, with unverified items flagged) |
| docs/HANDOFF_PHASE0.md / docs/HANDOFF_PHASE1.md | Handoff reports for the chief architect |
| docs/VERIFICATION.md | The 12 verification layers and answer classes |
| docs/COVERAGE.md / docs/BENCH_V0_RESULTS.md | Measured corpus coverage; bench results |

## Attribution
Proof-of-concept texts come via the public Sefaria API ("via Sefaria.org") and are limited to editions
labelled Public Domain/CC0/CC-BY; see `data/poc/ATTRIBUTION.md`. MyRabbi is not affiliated with or
endorsed by Sefaria. Project code licensing is undecided (founder decision).
