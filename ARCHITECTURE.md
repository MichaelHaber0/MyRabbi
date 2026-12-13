# MyRabbi Architecture

Legend: **IMPLEMENTED** = code exists and is covered by passing tests (Phase 0).
**PROPOSED** = design only, no code. **BLOCKED** = cannot proceed without an external decision.

## Governing principle

Enforcement lives in deterministic code **outside** any generative model. A model may
*draft structured claims*; it can never verify itself, approve output, amend rules, or
reach a user directly. Every failure path ends in abstention (a fixed notice) or silence.

## Message flow

```
WhatsApp (mock only in Phase 0)
   |  InboundMessage (raw sender id exists in memory only)
   v
[1 constitution re-verify]  -> hash mismatch => fail closed                    IMPLEMENTED
[2 pseudonymise sender]     -> HMAC(pepper, number) -> UserContext              IMPLEMENTED
[3 inbound de-duplication]  -> at-most-once per provider message id             IMPLEMENTED
[4 override/injection screen] -> flagged => fixed REFUSED notice, audited       IMPLEMENTED (heuristic layer)
[5 classify question]       -> in-scope / out-of-scope / escalate               PROPOSED
[6 retrieve sources]        -> licensed local store                             PROPOSED (exact ref lookup only)
[7 model routing + draft]   -> free-only allowlisted providers -> DraftAnswer   router IMPLEMENTED; drafting PROPOSED
[8 deterministic validation]-> citations verified, authority-claim check,       IMPLEMENTED
                               independent-verifier rule
[9 audit]                   -> hash-chained, no PII; audit failure blocks send  IMPLEMENTED
[10 sealed send]            -> transport refuses anything not validator-sealed  IMPLEMENTED
```
Phase 0's default responder is `AbstainResponder`: since reasoning/retrieval are not built,
the only honest answer is abstention. The pipeline is tested end-to-end with a scripted
responder to prove that valid cited answers pass and fabricated ones never do.

## Modules (`src/myrabbi/`)

| Module | Responsibility | Status |
|---|---|---|
| `constitution/` | Hash-pinned JSON constitution, loader, runtime-amend refusal, injection screening | IMPLEMENTED |
| `ingestion/` | Religious text ingestion (PoC script only; no full corpus) | PoC (see SOURCE_POLICY.md) |
| `sources/` | Source model (language, ref, edition, license, provenance), license classification/policy, SQLite store enforcing policy at write time | IMPLEMENTED |
| `retrieval/` | Search over the licensed store | PROPOSED |
| `authority/` | Authority relationships between sources/poskim | PROPOSED - needs evidence + rabbinic review; deliberately empty |
| `profiles/` | Self-declared user halachic profile | PROPOSED |
| `minhag/` | Community-specific custom preservation | PROPOSED - needs rabbinic review of taxonomy |
| `classification/` | Question classification incl. escalation categories | PROPOSED - categories are a rabbinic policy decision |
| `reasoning/` | LLM drafting of cited structured claims | PROPOSED |
| `citations/` | Exact, deterministic citation verification | IMPLEMENTED |
| `validation/` | Draft -> sealed message gate (`AnswerValidator`, `Sealer`) | IMPLEMENTED |
| `escalation/` | Human rabbinical referral | PROPOSED (fixed notice exists) |
| `routing/` | Free-only provider allowlist, $0 `CostGuard`, no silent paid fallback | IMPLEMENTED (no real provider clients) |
| `transport/` | Transport ABC (seal check in template method), mock, inbound dedupe | IMPLEMENTED (mock only) |
| `privacy/` | Pseudonymous ids, per-user store, erasure, cross-user denial | IMPLEMENTED |
| `audit/` | Tamper-evident hash-chained log, PII-averse | IMPLEMENTED |
| `config.py` | Required env vars; `$0` budget enforced; secrets masked | IMPLEMENTED |
| `pipeline/` | Orchestration; every failure -> notice or silence | IMPLEMENTED |
| `evaluation/` | MyRabbi-Bench religious reasoning benchmark | PROPOSED (design in docs/research/MODEL_RESEARCH.md) |

## Key design decisions
See DECISIONS.md (D-001 ...). Highlights: Python + uv + SQLite (no servers); structured
claims not free text; sealed outbound messages; at-most-once inbound; empty provider
allowlist until evidence-backed approval.

## Storage
SQLite files under `MYRABBI_DATA_DIR` (git-ignored): source store, user store, dedupe, plus
the JSONL audit log. No external database, no paid infrastructure.

## Not yet decided
Hosting (where the process runs 24/7 at $0), real transport, real model providers,
retrieval/embedding approach for Hebrew/Aramaic. See BLOCKERS.md and ROADMAP.md.
