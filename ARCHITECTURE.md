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
[3 inbound idempotency + rate limit] CLAIMED/SENDING/DONE; token buckets         IMPLEMENTED
[4 override/injection screen] -> flagged => fixed REFUSED notice, audited       IMPLEMENTED (heuristic layer)
[5 classify question]       -> 12 classes; unknown => abstain                   IMPLEMENTED (rule heuristic)
[6 retrieve sources]        -> licensed local library (FTS5, Hebrew-aware)      IMPLEMENTED (not yet called by a responder)
[7 model routing + draft]   -> free-only allowlisted providers -> DraftAnswer   router IMPLEMENTED; drafting PROPOSED
[8 verification + layer 12] -> 12 bound, signed layer verdicts; authorizer      IMPLEMENTED
                               renders text itself; model prose never sent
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
| `retrieval/` | FTS5 lexical retrieval, exact refs, context, commentary/contradiction edges, edition comparison | IMPLEMENTED (no embeddings) |
| `authority/` | Authority graph (no ranking), review states, signed approval | IMPLEMENTED schema; deliberately EMPTY of halachic content |
| `profiles/` | Declared-only profile, encrypted store, export/erase | IMPLEMENTED (not yet wired to WhatsApp commands) |
| `minhag/` | Community-specific custom preservation | PROPOSED - needs rabbinic review of taxonomy |
| `classification/` | 12 question classes, conservative rule classifier | IMPLEMENTED (heuristic; classes need rabbinic review) |
| `reasoning/` | LLM drafting of cited structured claims | PROPOSED |
| `citations/` | Exact, deterministic citation verification | IMPLEMENTED |
| `validation/` | Draft/claim models, `Sealer` (mint) / `SealVerifier` (check), fixed notices. Quote existence is NOT answer verification (D-016) | IMPLEMENTED |
| `verification/` | 12 layered verdicts, bindings, verifier registry, replay guard, `OutboundAuthorizer` (layer 12, sole sealer), reviewed-answer library (empty) - see docs/VERIFICATION.md | IMPLEMENTED |
| `library/` | Append-only versioned library, collections (CORE / CC-BY-SA), Sefaria-Export ingest, RIGHTS_HOLD | IMPLEMENTED |
| `hebrew/` | Hebrew/Aramaic normalisation, work aliases, grapheme-safe quote rendering | IMPLEMENTED |
| `escalation/` | Human rabbinical referral | PROPOSED (fixed notice exists) |
| `routing/` | Free-only provider allowlist, $0 `CostGuard`, no silent paid fallback | IMPLEMENTED (no real provider clients) |
| `transport/` | Transport ABC (seal check in template method), mock, inbound dedupe | IMPLEMENTED (mock only) |
| `privacy/` | Pseudonymous ids, per-user store, erasure, cross-user denial | IMPLEMENTED |
| `audit/` | Tamper-evident hash-chained log, PII-averse | IMPLEMENTED |
| `config.py` | Required env vars; `$0` budget enforced; secrets masked | IMPLEMENTED |
| `pipeline/` | Orchestration; every failure -> notice or silence | IMPLEMENTED |
| `evaluation/` | MyRabbi-Bench V0 engine (389 synthetic cases), gates, baselines, rabbinic format | IMPLEMENTED (engineering only; 0 rabbinic cases) |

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
