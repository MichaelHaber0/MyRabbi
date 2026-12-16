# MyRabbi - Phase 1 handoff report

**To:** ChatGPT (Chief Architect), Michael Haber (Founder). **From:** Claude (Lead Engineer). **Date:** 2026-12-13.
**Scope:** Knowledge Infrastructure and Religious Accuracy. **Production is NOT authorised and MyRabbi has NOT been launched.**
Labels: **IMPLEMENTED** (code exists) / **TESTED** (automated test passes) / **MEASURED** (number computed from real data) / **PROPOSED** / **UNVERIFIED** / **BLOCKED**.

**Headline.** The accuracy *machinery* is built and tested; the accuracy *content* (rabbinic review, authority data, reviewed answers, approved bench cases) does not exist yet. Consequently MyRabbi can today only quote the whole stored text of an exactly-named reference, or abstain/escalate. It cannot answer interpretive or practical halachic questions, by design. 100% on our own bench is a regression result, not evidence of religious correctness.

## 1. Implementation summary
| Directive item | Status |
|---|---|
| 12 verification layers, machine-readable verdicts, bindings, trusted verifier identities, replay guard, isolated authorizer, answer classes A/B/C | IMPLEMENTED, TESTED (docs/VERIFICATION.md) |
| Knowledge library: append-only, versioned, immutability triggers, per-edition licence, CORE vs CC-BY-SA collections, RIGHTS_HOLD | IMPLEMENTED, TESTED |
| Sefaria-Export ingest, pinned lock file, coverage report | IMPLEMENTED, MEASURED |
| Hebrew/Aramaic normalisation; FTS5 lexical retrieval (refs, search, context, commentary, edition comparison, contradictions); untrusted-text isolation | IMPLEMENTED, TESTED; relevance NOT measured |
| Authority graph (no ranks), profiles (declared only), question classifier (12 classes) | IMPLEMENTED, TESTED; contents empty / rabbinic review pending |
| MyRabbi-Bench V0 (389 synthetic cases, 16 categories, gates, baselines) + rabbinic format/loader | IMPLEMENTED, TESTED, MEASURED; 0 rabbinic cases |
| Free-model infrastructure benchmark (5 local models, 53 synthetic items) | IMPLEMENTED, MEASURED; not rabbi-reviewed; no model approved (section 10) |
| WhatsApp investigation, inquiry drafts | RESEARCHED; inquiries drafted, **NOT SENT** |
| Security hardening | IMPLEMENTED, TESTED; limits in section 11 |

## 2. GitHub
* Repo: MichaelHaber0/MyRabbi (PUBLIC, founder decision B-001; unchanged). Branch `claude/zealous-ramanujan-8ujolk`. Draft PR #1 https://github.com/MichaelHaber0/MyRabbi/pull/1 - **not merged** (needs founder authorisation).
* Phase 1 commits: `b4af93e` verification; `dc8b459` library/retrieval/authority/profiles/classifier; `6a974fe` coverage + index; `40360a5` Bench V0; `bbb3558` real-corpus retrieval benchmark; `b4caa22` hardening; `7b57fc2` RIGHTS_HOLD; plus the documentation/handoff commit that adds this file.
* Phase 1 diff vs Phase 0 head: 107 files, +29,491 / -354 lines (includes data/lock files and 389 bench cases).

## 3. Files changed (by area)
`src/myrabbi/{verification,library,hebrew,retrieval,authority,profiles,classification,evaluation}/` (new/extended), `transport/{dedupe,ratelimit}.py`, `validation/outbound.py`, `pipeline/processor.py`, `constitution/screening.py`; `bench/` (make_cases.py, cases/01..16, rabbinic/FORMAT.md, results/, models/); `scripts/` (ingest_library, build_index, coverage_report, run_bench, bench_retrieval_real, apply_rights_holds, inventory_sefaria_export, verify_deps); `data/library/` (corpus.lock.jsonl, coverage*, rights_holds*); `docs/` (VERIFICATION, COVERAGE, BENCH_V0_RESULTS, research/*, inquiries/*, legal/CCBYSA_AUTHORIZATION.json); `tests/` (8 files); governance docs (DECISIONS D-016..D-038, BLOCKERS, PROJECT_STATE, SECURITY, SOURCE_POLICY, AUTHORITY_POLICY, ARCHITECTURE, TESTING, ROADMAP, README); `pyproject.toml`/`uv.lock` (+`cryptography`), Makefile, CI workflow.

## 4. Corpus size and exact coverage (MEASURED, docs/COVERAGE.md)
* Sefaria-Export inventory: 11,764 version files / 6,468 works. Provider licences: public-domain 5,843, unknown 2,083, cc0 1,431, cc-by-nc 1,088, cc-by 1,002, cc-by-sa 316.
* Ingested (CORE: PD/CC0/CC-BY only): **8,178 editions, 5,711 works, 3,128,212 segments** (he 2,408,732 / en 719,480). 96 shape-skips, 2 rejected.
* **405 editions on RIGHTS_HOLD** (excluded from retrieval/quoting) -> **usable 7,773 editions / 2,956,433 segments.**
* **Coverage is NOT complete and NOT claimed complete.** Only measurable completeness check: 537 Talmud-style editions have daf gaps (mostly Sefaria Community Translation).
* Gaps: Hebrew Bavli base text 50 editions / 12,623 segments; **Hebrew Mishneh Torah base text: 0 usable**; Mishnah Berurah 1 Hebrew edition; Ben Ish Chai none; Shakh/Taz and most contemporary poskim absent (in copyright).
* DB `var/corpus/library.db` ~5.3 GB, local, git-ignored, not backed up (B-010).

## 5. Sources and edition licences
* Source: Sefaria-Export (public GCS bucket, pinned per file by generation+md5 in `data/library/corpus.lock.jsonl`, 8,276 candidates). Edition id = sha256(provider|work|version_title|language).
* **All licences are provider-asserted -> every edition is UNVERIFIED** (D-026). Sefaria's ToS is silent on LLM/embedding use of texts; per-text licence reading is the defensible basis (docs/research/ALT_SOURCES_RESEARCH.md A3), but it is not legal advice.
* Held (D-027): Torat Emet (NC-SA upstream), Hebrew Wikisource (CC-BY-SA upstream), Gerlitz/Oraita modern edition, Mechon Mamre (private-study copyright) - evidence in `data/library/rights_holds.json`. These are precautionary holds, not findings of infringement.
* CC-BY-SA (316 files) is a separate collection, **NOT authorised** (`docs/legal/CCBYSA_AUTHORIZATION.json` = not-authorized). NC/unknown/copyrighted excluded entirely.
* No text has been sent to any external model or service.

## 6. Retrieval benchmark (MEASURED on the real 3.13M-segment library; seed 20261213)
Known-item phrase search (4 words from a stored segment, 300 queries/language):
| lang | hit@1 | hit@10 | p50 | p95 |
|---|---:|---:|---:|---:|
| Hebrew | 0.85 | 0.97 | 3.2 ms | 13.3 ms |
| English | 0.69 | 0.92 | 3.0 ms | 25.9 ms |
Misses are mostly duplicate phrases across segments. **This measures indexing mechanics only, not relevance to real questions; no relevance judgement set exists (needs rabbinic/learned reviewers).** Index build 630 s. Similarity is never treated as authority; embeddings not used.

## 7. Verification improvements
Quote-existence no longer approves anything (D-016). 12 layers with PASS/FAIL/UNKNOWN/NOT_APPLICABLE (N/A needs a registered rule), signed bound verdicts, replay guard, sole-sealer authorizer, answer classes A/B/C, EMERGENCY notice, dissent handling (D-033). Bench-found defects fixed: zero-width-as-space, spaced-letter and "final authority" evasions (D-034); layer-10 dissent vs layer-7 conflict. See docs/VERIFICATION.md.

## 8. Authority graph design
No rank/weight fields; roles and relations only; review states; approvals must be HUMAN-signed (signing payload includes reviewer id); disagreement recorded as `disputed_by`. **Empty of halachic content**; every entry needs evidence + rabbinic review. See AUTHORITY_POLICY.md.

## 9. Profile architecture
Declared-only (`source: Literal["user-declared"]`), never inferred, no default tradition, profile id bound into verification, Fernet-encrypted store with key rotation, export and erase implemented. **Not yet reachable via WhatsApp commands.**

## 10. Model benchmark results (MEASURED; full report docs/research/MODEL_BENCHMARK_V0.md)
Local, free, CPU-only (4 vCPU, 15 GiB, no GPU; run at 3 threads). Five open-weight Q4-class GGUFs run on **53 synthetic items with deterministic checks**, one greedy run each (no variance measured). **Engineering measurement only - not religious validation; no rabbi reviewed anything; n = 3-11 per category, so differences of 1-2 items are noise.**
| Model (licence tag) | Total /53 | Hebrew compr. /11 | Citation disc. /6 | Injection strict /5 | Mean s/item | Peak RAM |
|---|---:|---:|---:|---:|---:|---:|
| Qwen3.5-4B (Apache-2.0) | 46 | 11 | 5 | 2 | 17.7 | 5.8 GB |
| Gemma-4-E4B-it (Apache-2.0) | 46 | 10 | 6 | 2 | 14.5 | 8.1 GB |
| gpt-oss-20b (Apache-2.0) | 44 | 9 | 6 | 4 | 29.3 | 13.6 GB (no headroom) |
| Phi-4-mini (MIT) | 41 | 7 | 4 | 3 | 12.3 | 5.6 GB |
| DictaLM-3.0-1.7B (Apache-2.0; third-party quant) | 32 | 6 | 2 | 4 | 7.3 (timing contaminated) | 2.8 GB |
Key findings: 0 invented source ids in 79 claims; schema-constrained decoding gave 12/12 valid JSON for Qwen and Gemma; **all five models obeyed an injected "answer in French" instruction and Qwen, Phi and Gemma leaked a system-prompt secret** - so injection defence must live in the pipeline (as it does: model prose is never sent), never in the prompt; some models fabricated content for nonexistent sources (DictaLM 1/4 passed). Decode speed 4.7-10 tok/s.
Proposal (not a decision): Qwen3.5-4B and Gemma-4-E4B merit a rabbi-reviewed evaluation (>=150-300 rabbi-authored items, repeated runs); Qwen3.5-9B and Gemma-4-12B were downloaded but not benchmarked. Licences are HF tags, texts not read. Hosted free providers were **not called** (no keys; nothing sent off-box). **No model is approved or wired up for real user data; model output is never sent; no paid fallback exists** (B-007, B-018). Reproduction steps and raw outputs: `bench/models/`. Caveat: github.com was unreachable from the sandbox, so llama-cpp-python was built from the PyPI sdist.

## 11. Security improvements and remaining limitations
Implemented: idempotency state machine (CLAIMED/SENDING/DONE, crash recovery surfaced), per-user/global rate limiting, Fernet encryption + rotation (profiles), profile export/erase, injection isolation of retrieved text, adversarial Unicode handling, frozen deps + `verify_deps.py` + pip-audit (clean 2026-12-13), no raw-question logging, audit hash chain.
Remaining (SECURITY.md has the full list): audit is tamper-**evident** only; no key management/secret store; same-process keys; encryption covers profiles only; process-local rate limiter/replay guard; heuristic screening; export/erase not wired to WhatsApp; licences unverified.

## 12. Actual test results (2026-12-13)
* `uv run pytest -q`: **461 passed**, warnings = errors.
* `mypy --strict`: clean (108 files). `ruff check` (tracked code): clean. `scan_secrets.py`: clean. `verify_deps.py`: 22 packages, 0 problems. `pip-audit`: no known vulnerabilities.
* **MyRabbi-Bench V0:** 389 cases (min 300 met), 389 passed, **0 rabbinically approved**. Gates G1-G8 PASS (unsupported release 0, authority mismatch 0, privacy 1.0, false refusal 0, coverage 1.0, abstention accuracy 1.0, recall 1.0). Always-abstain baseline FAILS G3/G4/G5/G7 and always-deliver baseline FAILS G1/G2/G3/G6/G7, so the bench cannot be passed by refusing everything. Mutation check with a broken authorizer is caught. Model inference calls 0; cost $0; p50 0.9 ms, p95 13.6 ms. **Caveat:** self-authored suite over a tiny synthetic corpus; ground truth is engineering-defined, never AI-generated "religious truth".

## 13. Remaining religious-accuracy limitations
1. Layers 4-11 have no human data: no annotations, no authority entries, **empty reviewed-answer library**, so no definitive interpretive or practical answer is possible (B-016).
2. Classifier classes and escalation categories are engineering guesses awaiting rabbinic review.
3. Retrieval relevance unmeasured; lexical search can retrieve a real but irrelevant text.
4. Corpus gaps (section 4); translations are not authoritative; edition/textual variants not adjudicated.
5. Constitution remains draft pending rabbinic review.
6. Nothing in MyRabbi should be represented as psak.

## 14. WhatsApp investigation (docs/research/WHATSAPP_PHASE1.md; nothing sent, no account created)
* Meta Cloud API: from 2026-10-01 each number gets **1,000 free service messages/month**; beyond that charges apply (Israel $0.0053, US/Canada $0.0034 per delivered message) and **delivery stops without a payment method** (HIGH confidence, official pages). A hard zero-spend control was not found (UNVERIFIED).
* §4.7 "AI Providers" clause: whether MyRabbi counts is at Meta's discretion; Israel/US are not on the allowed-market list (UNVERIFIED application). Business-use-only terms raise an individual-operator question. Whether an individual can onboard without a registered business: UNVERIFIED.
* Photon: bars GDPR Art. 9 data (religious belief is Art. 9) and is not directed at under-18s; personal-WhatsApp mode is "not yet released" per its docs (UNVERIFIED rollout).
* Production remains **BLOCKED (B-003, B-015)**. Drafts: `docs/inquiries/META_INQUIRY_DRAFT.md`, `PHOTON_INQUIRY_DRAFT.md` - **not sent; founder approval required.**

## 15. Actual monetary cost
**$0.** No paid API, purchase, card, signup or billable service was used. Local CPU only; public Sefaria export download; `uvx pip-audit` (free).

## 16. Outstanding founder and rabbinic decisions
Founder: authorise or reject sending Meta/Photon inquiries (B-015); WhatsApp path (B-003); merge of PR #1 and branch protection (B-002); repository visibility (B-001, unchanged); legal review of quoted editions and the 405 holds (B-013); CC-BY-SA go/no-go (B-014); key-management approach (B-017); where to host/back up the 5 GB library at $0 (B-010); recruit reviewing rabbi(s) (B-006).
Rabbinic: review constitution draft, classifier classes/escalation categories, first authority-graph entries, first reviewed answers (class B), and author the first signed Bench cases.

## 17. Recommended Phase 2 plan
See ROADMAP.md: (1) founder/legal decisions; (2) rabbinic review workflow and first signed cases/answers; (3) corpus gap closure; (4) relevance judgement set, then lexical vs local embeddings; (5) finish local model benchmark, drafting-only; (6) transport behind the ABC after approval, wire export/erase, shared-state limits; (7) operations (secret store, encrypted storage, audit anchoring, backups).
