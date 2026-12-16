# Project State

**As of 2026-12-14 - Phase 2 engineering complete on the branch; awaiting architect review. Religious-content approval is BLOCKED (no real reviewers).**
Branch: `claude/zealous-ramanujan-8ujolk`. Draft PR #1 (not merged - founder authorisation required). Costs incurred: **$0**.
Production deployment is **not authorised** and MyRabbi has **not** been launched.

Legend: IMPLEMENTED = code exists; TESTED = automated tests pass; PROPOSED = design only; BLOCKED = needs an external decision; UNVERIFIED = asserted but not independently confirmed.

| Area | Implemented | Tested | Notes |
|---|---|---|---|
| Repo, uv lockfile, ruff, mypy --strict, pytest (warnings=errors), CI, secret scan, dependency verification | yes | yes | CI also runs `verify_deps.py` and the bench gates |
| Constitution (hash-pinned, draft) | yes | yes | Still draft pending rabbinic review |
| 12-layer verification + trusted orchestrator/authorizer (D-016..D-020) | yes | yes | Quote existence is no longer "verification". Release levels DEFINITIVE / NON_DEFINITIVE_SOURCES / ABSTAIN / ESCALATE / EMERGENCY |
| Answer classes: A (extractive, system-rendered), B (reviewed library), C (abstain/human) | A yes; B mechanism yes, library **EMPTY**; C yes | yes | Nothing interpretive can be definitive until humans review answers (B-016) |
| Knowledge library (append-only, versioned, immutable triggers, per-edition licence, RIGHTS_HOLD) | yes | yes | 5.3 GB local DB, git-ignored; rebuilt by scripts |
| Corpus: 8,178 CORE editions ingested, 405 on RIGHTS_HOLD | yes | measured | 7,773 usable editions / 2,956,433 segments; **all licences UNVERIFIED (provider-asserted)** |
| Hebrew/Aramaic normalisation, Hebrew-aware FTS5 retrieval, refs, context, commentary links | yes | yes | Lexical only; no embeddings. Mechanics benchmarked, relevance NOT measured |
| Authority graph (no ranks; signed human approvals) | yes (schema) | yes | **Empty of halachic content** - needs rabbinic input |
| Declared-only profiles, encrypted store, export/erase API | yes | yes | Not yet reachable from WhatsApp commands |
| Question classifier (12 classes, rule-based, abstain-on-unknown) | yes | yes | Heuristic; class definitions need rabbinic review |
| MyRabbi-Bench V0 engine + 389 synthetic cases + rabbinic loader (0 rabbinic cases) | yes | yes | All 8 gates pass; both trivial baselines fail gates |
| Security hardening (idempotency state machine, rate limiting, Fernet/rotation, injection isolation, adversarial Unicode) | yes | yes | See SECURITY.md limits |
| Free-model benchmark (7 local models, CPU; Gemma-4-12B best at 49/53 but needs 13.3 GB RAM) | yes | measured | docs/research/MODEL_BENCHMARK_V0.md (+ section 12); synthetic, not rabbi-reviewed; **no model approved**; all seven obeyed an injected instruction (pipeline must defend) |
| Emergency-first routing, full-profile scope matching, reviewed-answer library (signed, versioned, revalidated at release) | yes | yes | Library is **EMPTY**: no real reviewer exists (B-021). Emergency wording UNVERIFIED (B-020) |
| Reviewer directory (Ed25519, topic auth, revocation, model identities refused), review workspace + CLI, 122 UNAPPROVED candidate packages (prioritised P1-P3, data/review/CANDIDATE_INDEX.md) | yes | yes (synthetic reviewers only) | Never used by a real rabbi (B-025); docs/REVIEWER_DEMO_TRANSCRIPT.md |
| Torah Intelligence Graph, authority-policy book, 14-step research engine, 3 modes | yes | yes | **No halachic content / policy data**; research output is non-definitive |
| Conversation layer: onboarding, consent, clarification, commands (mock WhatsApp only) | yes | yes | Wording DRAFT (B-022, B-023); docs/SAMPLE_CONVERSATIONS.md |
| Security/ops: persistent rate limiter + replay guard (required in production), audit anchors, backup/restore, revocation file | yes | yes | docs/SECURITY_OPERATIONS.md; no KMS, off-host backup or external anchor (B-017, B-026) |
| MyRabbi-Bench V1 (752 cases, gates G1-G9) | yes | yes | Same-author fixtures; 0 rabbinic cases; **not** religious accuracy |
| Rights holds extended (+120 editions, D-059): 525 held, 7,653 usable editions / 2,926,677 segments | yes | yes | Licences still provider-asserted, UNVERIFIED |
| Retrieval/embedding benchmark (298 queries, 2 subsets; docs/research/RETRIEVAL_BENCH_V1.md) | yes (bench only) | measured | Production AND-search S@10 0.004 on natural-language questions; best local options and caveats in the report; gold is engineering-authored (B-027); **no production retrieval change adopted** (D-060) |
| $0 deployment plan with measured resources | plan + measurements | measured | Hosting provider unselected, free-tier claims UNVERIFIED (B-005) |
| WhatsApp / Meta / Photon investigation | research only | n/a | Inquiries **drafted, not sent** |
| Real WhatsApp transport / real model provider | **no** | no | BLOCKED (B-003, B-007) |

## Test results (actual)
* `uv run pytest -q`: **697 passed** (Phase 2; was 461 at Phase 1), 0 failed, warnings treated as errors.
* `mypy --strict`: clean (158 source files). `ruff check` clean on tracked code. `scan_secrets.py` clean. `verify_deps.py`: 22 third-party packages, 0 problems. `pip-audit` on exported lockfile: no known vulnerabilities (2026-12-13).
* `scripts/run_bench.py` (Bench V1): 752/752 cases, gates G1-G9 PASS (docs/BENCH_V1_RESULTS.md; V0 = its first 389 cases). This is a regression suite we wrote ourselves; it is **not** evidence of religious accuracy.
* Real-corpus retrieval mechanics (300 known-item phrase queries per language): Hebrew hit@1 0.85 / hit@10 0.97, English 0.69 / 0.92; p95 latency 13-26 ms. Known-item recall only.

## Not tested / not known
Retrieval relevance on real halachic questions; any rabbinically approved bench case (none exist); real transport or model; multi-process behaviour; paraphrased injection attacks; correctness of provider-asserted licences; whether Meta treats MyRabbi as an "AI provider".

## Milestone log
* 2026-12-13 Phase 0: foundation, constitution, enforcement skeleton, research, PoC corpus, handoff.
* 2026-12-13 Phase 1: verification layers; library + ingest; Hebrew retrieval; authority/profile/classifier; Bench V0; coverage report; hardening; RIGHTS_HOLD quarantine; documentation and handoff (docs/HANDOFF_PHASE1.md).
* 2026-12-14 Phase 2: emergency-first routing, scoped signed reviewed-answer library, graph, authority policy, research engine, conversation layer, review workspace + CLI, candidate packages, security/ops hardening, rights holds D-059, Bench V1 (752 cases), deployment plan, handoff (docs/HANDOFF_PHASE2.md). Religious-content approval BLOCKED.
