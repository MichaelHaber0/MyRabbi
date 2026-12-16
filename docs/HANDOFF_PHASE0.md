# MyRabbi - Phase 0 Handoff Report

**To:** ChatGPT (Chief Architect) **cc:** Michael Haber (Founder) **From:** Claude (Lead Engineer) **Date:** 2026-12-13
**Branch:** `claude/zealous-ramanujan-8ujolk` **Costs incurred:** $0 **Phase 1 not started.**

Labels used throughout: **[IMPLEMENTED]** code exists - **[TESTED]** automated tests pass - **[PROPOSED]** design only - **[BLOCKED]** needs an external decision.

---

## 1. Executive summary

Phase 0 built a working, strictly-typed, fail-closed *enforcement skeleton* and three evidence-based research reports. The system **cannot answer religious questions yet** (its only responder abstains); that is deliberate and honest. What exists and is tested: a hash-pinned machine-readable constitution, deterministic exact-citation verification, a license-gated source store, sealed outbound messages (nothing unvalidated can be sent), a $0 provider router with a kill switch, per-user isolation, tamper-evident audit, de-duplicating mock WhatsApp transport, and a reproducible 9-segment proof-of-concept corpus. **233 tests pass**; 17/17 deliberate gate-sabotage checks were caught.

Three findings need your attention before Phase 1, because they **contradict assumptions in the project brief**:
1. **WhatsApp:** Photon personal WhatsApp (priority 1) is, per Photon's own docs, "not yet released ... do not depend on this channel". Separately, Meta's Business Solution Terms §4.7 (effective 2026-01-15) bar "AI Providers" whose AI is the *primary* functionality - MyRabbi's AI chat *is* the product - in Meta's sole discretion. This risk applies to every Business-API route (including Photon Business) and is unresolved. Also, since 2026-10-01 Meta service replies are free only up to 1,000/number/month and require a payment method after that.
2. **Free models:** no hosted free tier is currently suitable for real user messages without further verification (Gemini free uses prompts to improve products with human review and is barred for EEA/UK/CH; OpenRouter `:free` is 50 req/day with provider-specific training terms; Hugging Face gives free users no credits; Groq free is the best candidate but its commercial-use and ZDR status are UNVERIFIED). Local open-weight models are the only fully private $0 path. No evidence exists on LLM Talmudic/Aramaic comprehension.
3. **Sources:** Sefaria licenses are per edition and messier than documented (`PD`, `unknown`, `Copyright*`, `CC-BY-NC-ND`...). Sefaria's *default* Hebrew Mishnah is copyrighted. Under a conservative policy there is **no permissive Hebrew/Aramaic text for Bavli, Mishneh Torah or Mishnah Berurah**.

How the research was produced: three delegated research subagents did the web research (read-only; no accounts, keys, purchases or inference calls). I read the reports' key sections and independently re-verified the Sefaria license/version claims live (and built the PoC from them). I did **not** independently re-verify the WhatsApp and model-provider claims; they carry the agents' own VERIFIED/UNVERIFIED labels.

## 2. Files created

*Governance docs (13 required, all present):* README.md, CLAUDE.md, CONSTITUTION.md (generated), ARCHITECTURE.md, ROADMAP.md, PROJECT_STATE.md, DECISIONS.md, SECURITY.md, SOURCE_POLICY.md, AUTHORITY_POLICY.md, TESTING.md, COST_POLICY.md, BLOCKERS.md. Also `docs/HANDOFF_PHASE0.md` (this report).
*Research:* `docs/research/SOURCE_RESEARCH.md`, `WHATSAPP_RESEARCH.md`, `MODEL_RESEARCH.md` (~23k words, cited, dated 2026-12-13).
*Code (`src/myrabbi/`, 39 .py files):* `config.py`, `errors.py`; `constitution/` (JSON, pin, loader, screening); `sources/` (license, models, store); `citations/`; `validation/` (answer, outbound); `routing/` (providers, router, cost); `transport/` (base, mock, dedupe); `privacy/` (ids, store); `audit/`; `pipeline/`; stubs-with-status-docstrings for `authority, minhag, profiles, classification, retrieval, reasoning, escalation, ingestion, evaluation`.
*Tests (11 files, 233 tests):* config, sources, citations, constitution, outbound gate, routing, privacy, audit, pipeline, secret scan, PoC corpus.
*Scripts/data:* `scripts/{fetch_poc_corpus,pin_constitution,render_constitution,render_attribution,scan_secrets}.py`; `data/poc/{manifest.json,corpus.jsonl,rejected.json,ATTRIBUTION.md}`.
*Tooling:* `pyproject.toml`, `uv.lock`, `Makefile`, `.github/workflows/ci.yml`, `.gitignore`, `.env.example`.

## 3. Repository status
* Git repository existed (`MichaelHaber0/MyRabbi`, one initial commit). Work is on `claude/zealous-ramanujan-8ujolk`; draft PR opened to `main`.
* **The GitHub repo is PUBLIC** (found at start). Brief asked for private-if-free. I did not change visibility (founder action, B-001). No secrets/user data committed; secret scanner passes.
* CI (`check` job: ruff, format, mypy --strict, secret scan, pytest) ran **green on GitHub** for the PR head (2 runs, 2026-12-13).

## 4. Technology stack and justification  [PROPOSED - D-001]
Python >=3.12 (env has 3.13), **uv** (lockfile, reproducible), **pydantic v2** (strict validated models), **SQLite** (stdlib; zero servers, $0), **pytest** (warnings-as-errors), **mypy --strict**, **ruff**, stdlib `urllib` for the one PoC fetch. Chosen for: $0 operation, no infrastructure, best Hebrew-NLP/eval ecosystem, small attack surface (one runtime dependency). Alternative considered: TypeScript (better WhatsApp SDKs); reversible since transport sits behind an ABC.

## 5. Proposed architecture
See ARCHITECTURE.md. Flow: constitution re-verify -> pseudonymise sender -> dedupe -> injection screen -> [classify -> retrieve -> route+draft: PROPOSED] -> deterministic validation -> audit -> sealed send. All 18 requested modules have a home: 9 implemented and tested, 1 proof-of-concept (ingestion), 8 documented stubs [PROPOSED]. Models only produce *structured claims with citations*; free text never reaches a user.

## 6. Constitutional enforcement design  [IMPLEMENTED, TESTED, DRAFT]
15 articles in `constitution.v1.json`, each naming a code **enforcer** outside any model; tests verify enforcers are importable. SHA-256 pinned; frozen models; `amend()` always raises; integrity re-checked before every message. Honest status per article: **implemented** C01, C02, C05, C07, C08, C10, C12, C13, C15; **partial** C03 (tradition label only), C06, C11 (heuristic), C14 (pattern guard); **planned** C04 (minhag), C09 (escalation). Independence rule (C08): deterministic checks are mandatory; model verifiers count only if a different identity from the generator, self-verification is rejected. Limits: pin does not stop a malicious committer (needs B-002); the HMAC seal can be minted by in-process code holding the `Sealer`; injection screen misses paraphrases. Constitution is **not yet approved** by you or by rabbinic reviewers.

## 7. Religious source research findings  (docs/research/SOURCE_RESEARCH.md)
* Sefaria API: free, keyless for needed endpoints, no numeric rate limit, but bulk use must go through **Sefaria-Export** (data is in a public GCS bucket overwritten monthly; git commit pins only `books.json`; pin by object generation+md5+own SHA-256).
* **License is per edition/language.** Observed strings include `PD`, `unknown`, empty, `Copyright*`, `CC-BY-NC-ND`. Sefaria: treat `unknown` as CC-BY-NC. Defaults can be copyrighted (verified live: default Hebrew Mishnah Berakhot = Kehati, `Copyright`; William Davidson Talmud = CC-BY-NC).
* Sefaria ToS (updated 2026-04-15) prohibit commercial use "unless expressly stated otherwise" - tension with per-text CC grants **[LAWYER]**.
* Permissive core: Tanakh Hebrew (Ta'amei Hamikra) & JPS 1917, Mishnah (Romm Vilna; Kulp CC-BY), SA Orach Chayim with Rema (Lemberg 1893), Magen Avraham, Tur/Beit Yosef, Rashi on Chumash, Sefaria community translations (CC0). Gaps: Hebrew Bavli, Mishneh Torah, Mishnah Berurah (only SA/NC/unknown). Contemporary poskim (Yalkut Yosef, Yabia Omer, Igrot Moshe...) are not on Sefaria / in copyright: link-and-cite only. Mechon Mamre is private-study-only. HebrewBooks/Otzar HaChochma: UNVERIFIED.
* **PoC [IMPLEMENTED, TESTED]:** 9 PD/CC-BY segments (he+en) stored with ref, language, edition, license, URL, fetch time, SHA-256; 5 negative controls (Copyright, CC-BY-NC, unknown, CC-BY-SA x2) correctly rejected without storing text; `--verify` re-fetch showed no drift. Entire-corpus import was **not** done.

## 8. WhatsApp research findings  (docs/research/WHATSAPP_RESEARCH.md; confidences in the report)
Official references used: photon.codes beta docs (messaging/whatsapp, get-started/whatsapp-business, plans-and-billing/plans), whatsapp.com/legal/business-solution-terms (-> Meta-Terms-for-WhatsApp-Business-Platform, JS-rendered: read via summarizer, **a human should read §4.7**), whatsapp.com/legal/third-party-agents-terms, Meta developers pricing/AI-providers pages.
| Question | Finding |
|---|---|
| Business registration mandatory? | Meta business *portfolio* (account container) yes; legal entity/EIN not stated; verification optional (raises limits). Whether an individual can finish onboarding: UNVERIFIED |
| Card mandatory? | Test env: no. Real number: not stated for registration but Meta stops delivering service messages after the free tier without a payment method. Photon Business: yes |
| One number, many users? | Meta production: yes. Meta test number: 5 allow-listed recipients. Photon personal: 25 (Free) / 100 (Pro) assignments, mechanism undisclosed. Agent Platform: **one agent = its creator only** |
| Free limits / charges | 1,000 free service msgs/number/month (from 2026-10-01), then e.g. $0.0034 N. America, $0.0053 Israel, $0.022 UK. Photon: no per-message fee but Meta fees pass through |
| Registration cost | Meta none found (own an SMS-capable number); Photon Business number $2/month |
| AI restriction | §4.7 (see executive summary) - **unresolved, [LEGAL REVIEW]**; secondary source says removals began 2026-12-14 (unconfirmed) |
| Suspension risk | Meta escalating blocks to permanent disable; Photon beta terminable any time; unofficial libraries: ban risk (documented only, not recommended) |
| Privacy | None of the paths is E2EE to MyRabbi's server; Agent Platform stores plaintext; religious content may be special-category data |
| Personal WhatsApp | Photon: "not yet released ... internal testing" vs a 2026-11-27 update saying rollout started - conflicting; WhatsApp bars "non-personal use"/auto-messaging |
Found beyond the brief: the official **WhatsApp Agent Platform** (Aug 2026): free, no entity, but 1 user per agent, limited countries, not E2EE.
**Proposed (pending approval):** keep transport behind the ABC; prototype on Meta test number; get a *written* answer from Meta/counsel on §4.7 before launch; Agent Platform as small pilot fallback; avoid Photon personal and unofficial libraries.
Built: **mock transport [IMPLEMENTED, TESTED]**; no real transport; nothing purchased/activated.

## 9. Free AI model research  (docs/research/MODEL_RESEARCH.md)
Groq free (best privacy on paper; 30 RPM/1K RPD/8K TPM/200K TPD on gpt-oss-120b; commercial use UNVERIFIED; "not for consumer use"); Gemini free (disqualifying for user data: product-improvement use, human review, no EEA/UK/CH, 18+); OpenRouter `:free` (50 req/day for $0 account; per-provider training; NVIDIA route trial-only; a paid model after a `:free` in a fallback array is billed); Hugging Face (no free credits); local open weights (private, $0, but CPU-only box limits to ~<=12B 4-bit, speed unmeasured; most are Apache-2.0/MIT, Aya/Command are CC-BY-NC). Hebrew/Aramaic: only modern-Hebrew evidence (Dicta-LM 3.0); **none for rabbinic Hebrew/Aramaic**. The report includes a MyRabbi-Bench design (§8) and a layered no-silent-paid-fallback design (§9). Built: router/CostGuard/allowlist (empty) **[IMPLEMENTED, TESTED]**; no provider integrated.

## 10. Tests executed and actual results
`uv run pytest`: **233 passed, 0 failed** (warnings are errors). `ruff check`/`format --check`: clean. `mypy --strict` (58 files): clean. Secret scan: clean.
Required areas: invalid citations (test_citations), missing source info + invalid licenses (test_sources), unauthorized paid provider (test_routing, test_config), cross-user access (test_privacy), missing env vars (test_config), constitutional override attempts (test_constitution), duplicate inbound (test_pipeline), unverified outbound (test_outbound_gate, test_pipeline) - all covered. Extra: fail-closed on audit failure, constitution tamper, responder crash without leakage, fabricated citation never relayed, benign question not flagged as injection.
Sabotage check (manual, one-off): 17/17 critical-gate breakages caught. **Not tested:** real transports/models, Hebrew retrieval/reasoning quality, load, multi-process concurrency, adversarial paraphrase injection.

## 11. Security risks  (SECURITY.md)
Heuristic injection screen; pin vs malicious committer; seal mintable in-process; provider/Meta see raw numbers and content; free model tiers may retain/train; **public repo**; at-most-once drop on crash; unencrypted SQLite at rest; no rate limiting yet; legal/privacy-law exposure for religious data (B-011).

## 12. Costs incurred
**$0.** No accounts, keys, purchases or inference calls. Only public docs and Sefaria's public read API (a few dozen calls by me; roughly 36 API calls plus bucket Range reads by the sources research agent) were fetched.

## 13. Unresolved blockers  (BLOCKERS.md)
High: **B-003** Meta AI-provider rule / WhatsApp path; **B-004** licensing/legal; **B-006** no rabbinic reviewer; **B-007** no free model approved for user data. Medium: B-001 repo public, B-002 branch protection, B-005 $0 hosting, B-008 Hebrew/Aramaic coverage gap, B-009 no Aramaic LLM evidence, B-011 privacy law.

## 14. Decisions requiring architectural approval  (DECISIONS.md)
D-006 license allowlist (**especially: exclude CC-BY-SA by default? creates Hebrew/Aramaic gap**); D-007 niqqud-sensitive exact matching and an unpointed mode; D-010 reorder WhatsApp priorities given the research; D-005 at-most-once inbound; D-002/D-003 structured-claims + sealed-outbound architecture; D-001 stack; D-014 repo visibility; approval status of the constitution draft (D-013). Also: who is the rabbinic reviewer and who contacts Meta/Sefaria/Photon.

## 15. Recommended Phase 1 plan  [PROPOSED - not started]
0. **Gate:** founder/architect resolve B-001, B-003 (ask Meta in writing), B-004 (lawyer or Sefaria email), B-006 (rabbinic reviewer), D-006.
1. Sefaria-Export ingestion with `corpus.lock.json` (generation/md5/SHA-256), per-edition license gate, SA/NC partitioning only if approved; Hebrew-aware normalisation + explicit unpointed-match mode.
2. Exact-ref and lexical retrieval (no embeddings until evaluated); Sephardic/Ashkenazi source tagging without ranking.
3. MyRabbi-Bench v0 (citation fidelity, abstention, injection resistance, hallucinated-citation rate - automatable, no rabbinic gold needed); measure local-model speed on this CPU.
4. Draft-only reasoning with 1-2 evaluated free providers; **synthetic/public data only** until privacy terms verified; local model for user data.
5. Per-user rate limiting + provider quota tracker; encrypted-at-rest storage decision.
6. Meta Cloud API test-number transport behind the ABC, allow-listed testers only.
7. Rabbinic review workflow for authority/minhag/escalation data; constitution sign-off; flip C03/C04/C09 from partial/planned.
8. Enable branch protection (CI already runs green).
