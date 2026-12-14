# MyRabbi

An independent, **source-grounded, constitutionally governed** Torah research and learning
assistant intended to operate exclusively through WhatsApp. Accuracy outranks speed, satisfaction
and answer completion: **when MyRabbi cannot substantiate an answer from verified, licensed sources,
it abstains.** It is a research tool, not a rabbi, and never issues rulings.

> **Status: Phase 2 (religious intelligence, authority engine, personalised halacha) engineering complete on a draft PR,
> awaiting architect review. Production deployment is NOT authorised; nothing is deployed, no messaging platform or AI model is
> connected.** Today the system can (a) quote whole stored segments of an exactly-requested reference, system-rendered,
> (b) produce a clearly labelled, non-definitive research dossier from the local library, (c) hold an offline onboarding /
> clarification conversation (mock WhatsApp only), and (d) abstain/escalate. It cannot answer practical halachic questions:
> the reviewed-answer library is **empty** because no real rabbi has reviewed anything (B-021), and none is fabricated.
> See PROJECT_STATE.md and docs/HANDOFF_PHASE2.md for exactly what is implemented, tested, proposed, unverified and blocked.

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
| docs/HANDOFF_PHASE0.md / HANDOFF_PHASE1.md / HANDOFF_PHASE2.md | Handoff reports for the chief architect |
| docs/SAMPLE_CONVERSATIONS.md | Offline sample conversations (mock WhatsApp) |
| docs/RABBI_REVIEWER_GUIDE.md | Plain-language guide for a reviewing rabbi (DRAFT, untested with a real rabbi) |
| docs/SECURITY_OPERATIONS.md / docs/DEPLOYMENT_PLAN_ZERO_COST.md | Security runbook; $0 deployment plan with measured resources |
| docs/VERIFICATION.md | The 12 verification layers and answer classes |
| docs/COVERAGE.md / docs/BENCH_V0_RESULTS.md / docs/BENCH_V1_RESULTS.md | Measured corpus coverage; bench results |

## Attribution
Proof-of-concept texts come via the public Sefaria API ("via Sefaria.org") and are limited to editions
labelled Public Domain/CC0/CC-BY; see `data/poc/ATTRIBUTION.md`. MyRabbi is not affiliated with or
endorsed by Sefaria. Project code licensing is undecided (founder decision).
