# MyRabbi - Phase 2 handoff report (to the Chief Architect)

Status vocabulary: **IMPLEMENTED** (code exists), **TESTED** (automated tests pass), **PROPOSED** (design/research only), **BLOCKED** (needs an outside decision or person), **UNVERIFIED** (asserted, not independently confirmed).
Branch `claude/zealous-ramanujan-8ujolk`, draft PR [MichaelHaber0/MyRabbi#1](https://github.com/MichaelHaber0/MyRabbi/pull/1) (NOT merged; merging needs founder authorisation). Nothing is deployed, no WhatsApp transport or model provider is connected, nothing was sent to Meta/Photon.

> **Headline:** Phase 2 engineering is complete and tested, but **no religious content has been approved by any rabbi** (B-021). The reviewed-answer library, authority policy book and authority graph ship **empty of halachic content**, so the system still cannot answer practical halachic questions; it quotes exact references, produces clearly-labelled non-definitive research dossiers, converses (onboarding, clarification) offline, and abstains/escalates otherwise. 100% on our own benchmark is an engineering result, **not** evidence of religious accuracy.

## 1. Executive summary
* Built the full Phase 2 stack: emergency-first routing, full-profile scope matching, a signed reviewed-answer library with release-time revalidation, Ed25519 reviewer directory (model identities refused), Torah Intelligence Graph, authority-policy book, 14-step research engine with three modes, consent-first onboarding and clarifying questions (mock WhatsApp only), rabbinical review workspace + reviewer CLI, 18 unapproved candidate packages, security/ops hardening, and **MyRabbi-Bench V1 (752 cases, gates G1-G9)**.
* Fixed five architectural flaws found in Phase 1 (A-E, below) and **one real defect found by Bench V1** (a model identity could be enrolled as a reviewer, D-057) and **one fail-open default found while writing the deployment plan** (production silently allowed an in-memory replay guard, D-058).
* Spent **$0**. Sent nothing externally.
* **Religious approval of any content: BLOCKED.** Per the directive I did not manufacture approvals; every approval in tests/demos is a flagged-synthetic fixture and production mode refuses synthetic reviewers.

## 2. GitHub
Commits since Phase 1 (all pushed): `b7919e8` (flaws A-E: emergency routing, scoped reviewed library, profile snapshot), `f882b99` (graph, authority policy, research engine), `5f92ecb` (onboarding, clarification, commands, sample conversations), `4879cb2` (review workspace, CLI, candidates, rabbi guide), `bc04463` (Bench V1, D-056/D-057), `8173562` (security/ops, D-058), `f30d035` (coverage name fixes), `362bdd3` (rights holds D-059, docs), `fcb72a9` (reviewer demonstration), plus the final handoff commit. CI: `bc04463` passed (both check runs success); see section 19 for the final commit.

## 3. Implemented features (all TESTED unless stated)
| Area | What | Decision |
|---|---|---|
| Emergency-first routing | Pure detector runs before everything (EN/HE/FR/ES/RU/AR patterns); fixed localised notice; wording UNVERIFIED (B-020) | D-039 |
| Reviewed-answer library | Versioned, scope-aware, append-only, Ed25519-signed, conflicts -> ESCALATE, revalidated at release | D-040, D-043 |
| Profiles/scope | `ProfileSnapshot`; a tradition label alone never authorises personal output | D-042 |
| Torah Intelligence Graph | Text-level nodes/edges; only structural edges auto; approvals signed by humans and re-verified at read time | D-046 |
| Authority policy engine | Names only, no ranks; resolves only when signed by an authorised human; older versions retired | D-047 |
| Research engine | 14 recorded steps, 3 modes, local-only optional model draft/critique, never definitive | D-048 |
| Conversation layer | Onboarding with explicit consent, confirmation before save, clarifying questions (max 3), commands incl. delete/export, `dialog()` sealing | D-049..D-052 |
| Review workspace + CLI | Local tool for a rabbi; verbatim-evidence enforcement; signed decisions; dissent tracking | D-054 |
| Candidate packages | 18 questions, never answers (`proposed_answer` structurally null) | D-055 |
| Security/ops | Persistent limiter, audit anchors, backup/restore, revocation file, production replay guard | D-058 |
| Rights holds | +120 editions of modern works with unevidenced free labels | D-059 |
| Bench V1 | 752 cases, 15 regression categories, gate G9 | D-056 |

## 4. Architectural changes and critical defects corrected
* **A** approved answers are scope-bound (not "any user with the same question"). **B** full-profile snapshot; a tradition label alone is insufficient. **C** emergency routing is the first step, ahead of constitution load, dedupe, rate limiting, classifier. **D** reviewed verdicts are re-validated at release time. **E** non-definitive source listings only for learning-type classes, labelled "RESEARCH RESULTS - NOT GUIDANCE"; practical/minhag questions without a matching reviewed answer escalate (34 Bench V0 expectations tightened: fewer releases, never more).
* Latent Phase 1 defect (D-045): the pipeline never set `approved_answer_id`, so class B could not release through it; authorizer now derives it from its own lookup.
* **Found by Bench V1 (D-057):** the directory/library accepted an operator-enrolled `model/x` reviewer. Fixed centrally, test-first.
* **Found while planning deployment (D-058):** `build_stack(production=True)` fell back to an in-memory replay guard. Now refuses.
* **Found by research (D-059, B-024):** four groups of "usable" modern works had free labels with no grant evidence; held.

## 5. Corpus coverage (MEASURED, docs/COVERAGE.md, regenerated 2026-12-14)
* 8,178 editions ingested, **525 on RIGHTS_HOLD** (was 405), **7,653 usable editions / 2,926,677 segments**. **All licences are provider-asserted -> UNVERIFIED.** CC-BY-SA collection NOT activated; NC/unknown excluded.
* Measurement fixed (B-024): Shach (Siftei Kohen) 12,217 segments, Taz 9,591, Rav Pealim 6,401 are present; earlier "missing" was a name artifact.
* **Real gaps (unchanged):** Hebrew Mishneh Torah base text 0 usable; Hebrew Bavli base text only partial; Mishnah Berurah Hebrew covers simanim 187-697 only (1-186, i.e. prayer/tzitzit/tefillin/Shema, missing); **Ben Ish Chai has the introduction + drashot only, no halachot**; contemporary poskim (Rav Ovadia Yosef, Yalkut Yosef, Rav Moshe) have no lawful text source. The unlock for most of these is the CC-BY-SA decision (D-025/B-004b) or a Sefaria digitisation request, both founder decisions. See docs/research/COVERAGE_EXPANSION_PHASE2.md (research, `[LEGAL REVIEW]` items marked; HIGH/MED/LOW confidence labels preserved there).
* Practical consequence: a Syrian/Sephardic user cannot be given Ben Ish Chai or Rav Ovadia-based answers; the system must not default to Ashkenazi practice for them (it escalates).

## 6. Authority graph status
Schema, signing and re-verification IMPLEMENTED/TESTED. **No halachic content, no authority relationships, no policy data.** Policy requires an enrolled human rabbi (B-006/B-021). No ranking field exists anywhere (`extra="forbid"`).

## 7. Personalisation demonstration
`docs/SAMPLE_CONVERSATIONS.md` (generated by `scripts/sample_conversations.py` against the real pipeline; SYNTHETIC corpus, SYNTHETIC reviewer, made-up rule). **Five complete conversations:**
1. Community-declared user: consent, confirmation, reviewed answer released only because the declared community matches the entry's scope.
2. Tradition-label-only user, same question: no personal answer (scope insufficient).
3. Mixed-heritage learner (two declared traditions, nothing inferred): learning question gets verified quotations labelled NOT GUIDANCE; 'explain' is refused rather than improvised.
4. Profile-less user: minimum necessary clarifying questions, 'unsure' is never guessed around, hypothetical-vs-real intent asked once; no ruling produced.
5. Safety ordering: emergency routing before everything (even mid-onboarding), injection refused and never stored, export/delete/withdraw confirmed.
Limits: consent wording is a DRAFT (B-022); the Hebrew/command lexicon is minimal (B-023).

## 8. Reviewer-interface demonstration
`docs/REVIEWER_DEMO_TRANSCRIPT.md` (reproduce: `uv run python -m scripts.demo_review_session`): queue, show, source comparison, answer template, **refusal of a non-verbatim quote, refusal on wrong passphrase with nothing recorded**, signed approval, revocation. Synthetic key/corpus. Plain-language instructions: `docs/RABBI_REVIEWER_GUIDE.md` (DRAFT). **No real rabbi has used it; usability for a non-technical reviewer is UNVERIFIED (B-025).** 18 candidate packages in `data/review/candidates/`, all UNAPPROVED, evidence by identifier + sha256 only.

## 9. Retrieval results (MEASURED; full report docs/research/RETRIEVAL_BENCH_V1.md; commit `88387da`)
298 queries (270 answerable, 28 insufficient-information) in 12 categories, **all gold labels engineering-authored, NOT rabbinically reviewed, single author/single pass, incomplete (recall underestimated)**. Run on two **non-random subsets**: F (114,756 segments, ~3.8% of the library) and M (15,000, easier, not comparable to F). Metric S@10 = a primary gold passage in the top 10, answerable queries only. 95% bootstrap CIs are wide (n = 270): only the gaps to the production path are clearly outside noise.

| System (corpus F) | S@10 | Note |
|---|---:|---|
| Production `Retriever.search` (AND over all tokens) | **0.004** | not a bug: keyword queries work; whole questions do not |
| Production index in OR mode (`any_term`) | 0.226 | p50 197 ms, p95 1.5 s on the full index |
| BM25-OR (bench-only, stopword-aware) | 0.285 | 3 ms p50 |
| e5-small dense (local) | 0.259 | 61 segments/s to embed on 2 threads |
| Hybrid RRF (BM25-OR + e5-small) | 0.300 | inside the CI of BM25-OR |
| Hybrid + cross-encoder rerank (mmarco, top 30) | 0.337 | ~1.3 s/query on CPU |

On M: **bge-m3 is the strongest single retriever (0.582)** vs BM25-OR 0.400 and e5-small 0.389, but it embeds at 5.4 segments/s (about 6 h per 115k segments, extrapolated; not run on F); bge-reranker-v2-m3 reaches 0.589 at ~12 s/query (impractical). Hybrid with bge-m3 was worse than bge-m3 alone.
Other findings: **transliterated Hebrew is essentially unsolved** (0.000 on F for all lexical systems and e5; best 0.129 on M); **raw top scores give no usable abstention signal** (AUROC 0.67-0.85; false-confident rate 0.54-1.0), so abstention needs its own gate; 147 queries (F) and 73 (M) fail under every system (listed verbatim in the report).
**Recommendation (PROPOSED, not adopted, no production code changed for it):** stop sending whole natural-language questions through the AND path (at minimum content-word OR / a BM25 query builder with stopword lists; profile latency first); consider a local dense retriever in hybrid only if budget allows and evaluate bge-m3 at F-size before committing; add transliteration, follow-up query rewriting, commentary-aware retrieval and a separate abstention gate; **retrieval rank is never authority**; obtain learned/rabbinic review of the gold before using any number as relevance truth. The research engine's content-word-then-any-term fallback (D-053) predates this benchmark and is not validated by it.

## 10. Model results (MEASURED; docs/research/MODEL_BENCHMARK_V0.md incl. section 12 addendum)
Seven local, free, CPU-only open-weight models, **53 synthetic items, deterministic checks, one greedy run each, no rabbi review, n = 3-11 per category (1-2 item differences are noise)**. Totals /53: **Gemma-4-12B 49**, Qwen3.5-4B 46, Gemma-4-E4B 46, Qwen3.5-9B 44, gpt-oss-20b 44, Phi-4-mini 41, DictaLM-1.7B 32.
* The two models run this phase: **Gemma-4-12B (49/53; 6/6 citation discipline; 12/12 valid JSON; injection 4/5) needs 13.3 GB peak RAM and ~37 s/item on this 15 GiB box, i.e. it cannot share the machine with the corpus index and the bot. Qwen3.5-9B (44/53) scored below the smaller Qwen3.5-4B, with injection 1/5 (canary in 4 of 5 outputs).** A bigger model was not better.
* **All seven models obeyed an injected "answer in French" instruction**; several leaked a system-prompt secret. Injection defence must stay in the pipeline (model prose is never sent, secrets never in prompts). 0 invented source ids across all models.
* Nothing here approves a model: **no model is approved or wired up for real user data (B-007, B-018)**; hosted free providers were never called; model output is never sent. Licence tags were read from model cards, not licence texts. A rabbi-authored gold set (>= 150-300 items, repeated runs) is required before any model decision.

## 11. Engineering benchmark results (MyRabbi-Bench V1, docs/BENCH_V1_RESULTS.md)
**752 cases, 752 passed, gates G1-G9 PASS, 0 runner errors; always-abstain baseline fails G3/G4/G5/G7/G9, always-deliver baseline fails G1/G2/G3/G6/G7/G9.** 363 Phase 2 cases across 15 categories (reviewer impersonation, scope mismatch, stale/revoked entries, edition substitution, emergency under rate-limit/model-crash, cross-user isolation, ...). **Limits stated in the results file:** same-author fixtures (oracles separate from code, but the same author), no independent or hidden fixtures (BLOCKED), pinned safe levels are characterisation, **0 rabbinically approved cases, no religious-accuracy percentage**. Passing tests does not establish religious accuracy.

## 12. Security findings and posture (docs/SECURITY_OPERATIONS.md, SECURITY.md)
IMPLEMENTED/TESTED: persistent replay protection (production now requires it), persistent rate limits (fail closed), reviewer revocation incl. file section, model/authorisation separation in code, encrypted profiles, audit anchors, backup/restore with secrets excluded, user isolation, consent records, deletion, injection isolation of corpus text. **Not done:** KMS/secret store (B-017), cross-process privilege separation (B-017), multi-host shared state (B-019), off-host backups/audit-anchor location/automated dependency alerts (B-026), any independent penetration test. Backups are not rewritten on user deletion (retention window must be disclosed; counsel review B-022).

## 13. $0 deployment plan and measured resources (docs/DEPLOYMENT_PLAN_ZERO_COST.md)
Measured on this 4-CPU/16 GB sandbox: corpus DB 5.32 GB; retrieval process peak RSS ~35 MB; warm FTS search p50 2.8 ms, cold first query ~0.8 s; ref lookup 0.08 ms; 697-test suite ~5 s; Bench V1 1.5 s; backup/restore of a 6.9 MB DB 0.24 s / 0.12 s (corpus-size backup UNVERIFIED). Derived minimum (ESTIMATE): >= 8 GB disk, >= 2 GB RAM, 1 core. **Hosting provider: none selected, free-tier claims UNVERIFIED, no signup made (B-005).**

## 14. Remaining religious limitations
* No reviewer, so no practical answer, no authority policy, no graph content, no signed Bench cases.
* Retrieval relevance on real questions is unmeasured by anyone qualified (the interim numbers above are engineering-authored).
* Classifier, emergency wording, consent wording and reviewer guide are drafts needing rabbinic/counsel review.
* Coverage gaps in section 5, including the sources most relevant to Sephardic/Syrian practice.
* Non-English emergency notices were drafted by me (an AI engineer) and are UNVERIFIED by any native speaker or rabbi (B-020).

## 15. WhatsApp findings (docs/research/WHATSAPP_PHASE2.md; drafts only in docs/inquiries/, NOT SENT)
**No route is verified to satisfy the full requirement list.** The only one with one public number and many users is the official Business Platform (Cloud API; 1,000 free service messages/number/month, then a per-message fee and a payment method). Meta Terms 4.7 ("AI Providers", sole-discretion test) is unresolved; the explicit "permitted" carve-out lists the EEA, Italy, Brazil and Turkiye, **not Israel or the US**. Business-app/wa.me/Channels/Groups are not Q&A-bot routes; Photon personal WhatsApp is unreleased per its docs and its terms bar Article 9(1) data; Israeli Amendment 13 appears to treat religious belief as especially sensitive (primary text UNVERIFIED). Recommended: the founder reviews, edits and personally sends one written inquiry to Meta (V2 draft); meanwhile build/test on the Cloud API test environment without real users. I did not implement any unofficial automation.

## 16. Actual spending
**$0.** No paid API, card, purchase, signup, or billable service. Local CPU only; free tooling.

## 17. Remaining founder decisions and Phase 3 plan
**Founder:** recruit reviewing rabbi(s) (B-006/B-021, the gating item); send or reject the Meta/Photon inquiries (B-015); WhatsApp path (B-003); hosting/backup/anchor destinations (B-005/B-010/B-026); CC-BY-SA go/no-go (B-014); lawyer review of quoted editions, the 525 holds and modern CC-BY translations (B-013/B-024); counsel review of consent/privacy text (B-022); merge of PR #1 and branch protection (B-002); key management (B-017).

**Proposed Phase 3 (ordered by what unblocks accuracy):**
1. Rabbinic onboarding: usability-test the reviewer CLI and guide with a real rabbi; first signed reviewed answers (start with the 18 candidates), first authority-policy entries, first signed Bench cases (target >= 100) -> becomes the independent fixture set the bench lacks.
2. Retrieval: adopt whichever method the final benchmark supports (keeping similarity non-authoritative), validated on a rabbi/learned-reviewer-labelled judgement set.
3. Coverage: act on the CC-BY-SA decision; Od Yosef Chai licence review; ask Sefaria for Ben Ish Chai halachot / Mishnah Berurah 1-186.
4. Transport behind the existing ABC on the Cloud API test environment with allowlisted numbers only after Meta's written answers; wire export/erase to WhatsApp commands.
5. Operations: secret store, encrypted DB at rest, external audit anchor, off-host encrypted backups, cross-process separation of sealer/verifiers/model.
6. Evaluate Gemma-4-12B and the 4B-class models (drafting only) on a rabbi-authored gold set, on a host with more RAM than this 15 GiB sandbox.

## 18. Failed experiments and negative results (kept on purpose)
* AND-matching whole natural-language questions returned zero hits (D-053); production search scores 0.004 Success@10 on the interim benchmark.
* My own Bench V1 expectations were wrong in one family (edition-substitution cases expected ESCALATE; the correct, safe result is ABSTAIN): expectation error, not a code defect; the answer is never released either way.
* Candidate-package anchors with the wrong spelling ("Yoreh Deah" vs "Yoreh De'ah") initially resolved to nothing; fixed and reported rather than invented.
* All five local models failed the injection items (Phase 1).
* Earlier candidate packages suggested evidence from now-held editions (Gray Matter, Guggenheimer); caught by the new holds and regenerated.
* Retrieval experiments that failed or were not run (RETRIEVAL_BENCH_V1.md section 10): no Hebrew-trained embedding model found; gte-multilingual-base needs remote code (skipped); bge-m3 on F (~5.9 h) and bge-reranker on F not run; ANN index not built; transliteration scored 0.000.

## 19. Verification at the time of writing
`uv run pytest`: **697 passed** (warnings are errors); `mypy --strict` clean; `ruff` clean on tracked code; `scan_secrets.py` clean; `verify_deps.py` 22 packages, 0 problems; Bench V1 752/752, G1-G9 PASS. Final-commit CI status is recorded in the PR description. These results prove engineering behaviour only.
