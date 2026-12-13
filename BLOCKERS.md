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
| B-008 | M | A, L, R | **Hebrew/Aramaic permissive-coverage gap** | Bavli, Mishneh Torah, Mishnah Berurah lack permissive Hebrew/Aramaic text; see D-006. |
| B-009 | M | A | **No Hebrew/Aramaic LLM evidence** | Only modern-Hebrew evals exist (Dicta-LM 3.0); nothing for Talmudic/Mishnaic/Aramaic. MyRabbi-Bench must be built before trusting any model. |
| B-010 | L | A | Sefaria-Export pinning design | Git commit pins only the index; bucket overwritten monthly. Adopt generation+md5+SHA-256 `corpus.lock.json` + own copy (Phase 1). Whether old object generations are retained is UNVERIFIED. |
| B-011 | M | F, L | Privacy law / special-category data | Religious-practice questions may be special-category data (GDPR etc.); privacy policy, retention, jurisdictions undecided. Meta/Photon/Agent Platform are not E2EE. |
| B-012 | L | A | Unpointed-Hebrew matching mode (D-007) | Design + tests needed. |

## Unverified items inherited from research (do not rely on)
See section "could not verify" at the end of each report in docs/research/. Notably: Photon personal-WhatsApp mechanism,
card requirement and retention; whether an individual without a business can finish Meta onboarding; Groq free-plan commercial
use; Gemini free RPM/RPD; HebrewBooks/Otzar HaChochma terms; CPU inference speed; exact text of Meta §4.7 (JS-rendered page).
