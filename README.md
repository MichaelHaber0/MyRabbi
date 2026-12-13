# MyRabbi

An independent, **source-grounded, constitutionally governed** Torah research and learning
assistant intended to operate exclusively through WhatsApp. Accuracy outranks speed, satisfaction
and answer completion: **when MyRabbi cannot substantiate an answer from verified, licensed sources,
it abstains.** It is a research tool, not a rabbi, and never issues rulings.

> **Status: Phase 0 (foundations) complete, awaiting architect review. Nothing is deployed, no
> messaging platform or AI model is connected, and the system cannot yet answer questions** - its only
> responder abstains. See PROJECT_STATE.md for exactly what is implemented, tested, proposed and blocked.

## Principles (enforced in code, outside any generative model)
* Every substantive claim needs an exactly-verified citation to a locally stored, license-permitted edition.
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
| docs/HANDOFF_PHASE0.md | Phase 0 handoff report for the chief architect |

## Attribution
Proof-of-concept texts come via the public Sefaria API ("via Sefaria.org") and are limited to editions
labelled Public Domain/CC0/CC-BY; see `data/poc/ATTRIBUTION.md`. MyRabbi is not affiliated with or
endorsed by Sefaria. Project code licensing is undecided (founder decision).
