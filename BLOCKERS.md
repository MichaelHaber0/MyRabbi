# Blockers and Unresolved Questions

Severity: **H** blocks a milestone / public launch; **M** needs a decision soon; **L** housekeeping.
Owner: F = founder, A = architect, L = lawyer, R = qualified rabbinic reviewer.

| ID | Sev | Owner | Blocker | Detail / what is needed |
|---|---|---|---|---|
| B-001 | M | F | **GitHub repo is public** | Brief says "private if free". Repo `MichaelHaber0/MyRabbi` was already public when Phase 0 began. Nothing sensitive is committed (secret scan in CI). Founder to decide/make private (Settings > Danger Zone), or confirm public is fine. Not changed by engineering. |
| B-002 | M | F | No branch protection / required review | Constitution pin only helps if edits are reviewed. Enable required PR review on `main`. |
| B-003 | **H** | F, L | **WhatsApp production path + Meta AI-provider rule (§4.7)** | Meta bars "AI Providers" whose AI is the *primary* functionality, in Meta's sole discretion; MyRabbi's AI chat is the whole product. Unsettled by any source. Needs a written answer from Meta/counsel before launch. Also: Photon personal WhatsApp is "not released" (docs) and conflicts with a Photon update; Meta production will eventually require a payment method (free tier = 1,000 service msgs/number/month since 2026-10-01); Agent Platform serves one user per agent. See WHATSAPP_RESEARCH.md. |
| B-004 | **H** | L, A | **License/legal questions for corpus** | (a) Sefaria ToS "no commercial use unless expressly stated otherwise" vs per-text CC; (b) share-alike scope for derived corpora; (c) PD status of 20th-century labels; (d) NC strategy. Needed before full-corpus ingestion. |
| B-005 | M | F | **$0 hosting for a 24/7 webhook service** | Not researched in Phase 0. Needed before any real transport. |
| B-006 | **H** | F, R | **No rabbinic reviewer identified** | Required for C03/C04/C09 policy data, escalation categories, authority/minhag taxonomy, gold answers for the benchmark, constitution sign-off. |
| B-007 | **H** | A, F | **No free model provider approved for real user data** | Groq free: no-retention default but commercial-use & ZDR-for-free UNVERIFIED, "not for consumer use". Gemini free: prompts used to improve products, human review, not for EEA/UK/CH, not for minors -> unfit for real user messages. OpenRouter `:free`: 50 req/day, provider-specific training/logging, trial-only terms on some routes. HF: no free credits. Local models: only fully private $0 option but CPU-only dev box (4 vCPU/15 GB) limits to ~<=12B at 4-bit; speed unmeasured. |
| B-008 | M | A, L, R | **Hebrew/Aramaic permissive-coverage gap** | MEASURED (docs/COVERAGE.md): Hebrew Bavli base text 50 editions / 12,623 segments (not complete), **Hebrew Mishneh Torah base text 0 usable** (Mechon Mamre on RIGHTS_HOLD), Mishnah Berurah 1 Hebrew edition, Ben Ish Chai 0, Shakh/Taz none. Wikisource (CC-BY-SA) would fill Bavli/Mishnah/MT but needs B-014. |
| B-009 | M | A | **No Hebrew/Aramaic LLM evidence** | Only modern-Hebrew evals exist (Dicta-LM 3.0); nothing for Talmudic/Mishnaic/Aramaic. MyRabbi-Bench must be built before trusting any model. |
| B-010 | L | A | Sefaria-Export pinning | PARTLY DONE: `data/library/corpus.lock.jsonl` pins per-file generation + md5 + licence for all 8,276 candidates (D-026). Still open: the 5 GB library DB is local-only (git-ignored, not backed up); whether old GCS generations are retained is UNVERIFIED. |
| B-011 | M | F, L | Privacy law / special-category data | Religious-practice questions may be special-category data (GDPR etc.); privacy policy, retention, jurisdictions undecided. Meta/Photon/Agent Platform are not E2EE. |
| B-012 | L | A | Unpointed-Hebrew matching | Unpointed *search* DONE (D-028). Citations deliberately stay exact; whether a flagged unpointed *quote* mode is wanted is open. |
| B-013 | **H** | L | **Edition-level rights review (RIGHTS_HOLD, D-027)** | 405 editions on hold; all other 7,773 usable editions carry only *provider-asserted* licences (UNVERIFIED). A lawyer must review at least the quoted editions before production. Sefaria ToS is silent on LLM/API use of its texts (ALT_SOURCES_RESEARCH A3). |
| B-014 | M | F, L | **CC-BY-SA collection not authorized (D-025)** | Obligations must be documented and reviewed before activation; `docs/legal/CCBYSA_AUTHORIZATION.json` stays `not-authorized`. |
| B-015 | **H** | F | **Meta / Photon inquiries drafted, NOT sent** | `docs/inquiries/*_DRAFT.md` contain placeholders; sending needs founder approval and a decision on whose identity sends them. |
| B-016 | **H** | R | **Reviewed-answer library, annotations, authority graph and rabbinic bench are empty** | Everything above class A (exact whole-segment text) needs human-reviewed data. Until then MyRabbi cannot give a definitive answer to any interpretive/practical question (by design). |
| B-017 | M | A, F | **No key management / secret store** | `FernetCipher` and verifier master keys exist but there is no provisioned secret store, key ceremony or rotation schedule; keys would live in env vars. |
| B-018 | M | A | Local model benchmark is a small synthetic screen | 5 models x 53 items, one run, no rabbi review. Needs a rabbi-authored gold set (>=150-300 items) + repeated runs before any model is considered; Qwen3.5-9B / Gemma-4-12B untested. No model approved for real user data (B-007). |
| B-019 | L | A | Rate limiter and replay guard are process-local; classifier is a rule heuristic | Multi-process deployment and paraphrase coverage need design before launch. |

## Unverified items inherited from research (do not rely on)
See section "could not verify" at the end of each report in docs/research/. Notably: Photon personal-WhatsApp mechanism,
card requirement and retention; whether an individual without a business can finish Meta onboarding; Groq free-plan commercial
use; Gemini free RPM/RPD; HebrewBooks/Otzar HaChochma terms; CPU inference speed; exact text of Meta §4.7 (JS-rendered page).
