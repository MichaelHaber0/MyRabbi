# Roadmap

Phases are gated: ChatGPT (chief architect) approves each before the next begins.

## Phase 0 - Foundations (COMPLETE)
## Phase 1 - Knowledge infrastructure and religious accuracy (ENGINEERING COMPLETE, awaiting review)
See docs/HANDOFF_PHASE1.md.

## Phase 2 - Religious intelligence, authority engine, personalised halacha (ENGINEERING COMPLETE, awaiting review)
See docs/HANDOFF_PHASE2.md. Religious-content approval is BLOCKED on real rabbinic reviewers (B-021).

## Phase 3 - Proposed (NOT STARTED) - see docs/HANDOFF_PHASE2.md section 17
(The list below is the original Phase 2 proposal; items already delivered are marked in the handoff.)
1. **Founder/legal decisions first:** rights review of quoted editions (B-013), CC-BY-SA go/no-go (B-014), WhatsApp path and whether to send the drafted Meta/Photon inquiries (B-015), key-management approach (B-017).
2. **Rabbinic review workflow:** recruit at least one reviewing rabbi; review the classifier's classes, escalation categories, constitution draft, and the first batch of authority-graph entries; produce the first signed MyRabbi-Bench rabbinic cases (target >= 100 across categories) and the first class-B reviewed answers.
3. **Corpus gaps:** permissive Hebrew Bavli, Mishneh Torah, Mishnah Berurah (B-008); re-measure with `scripts/coverage_report.py`.
4. **Retrieval relevance:** build a relevance judgement set (rabbi/learned-reviewer labelled), then evaluate lexical vs. embeddings (local, free) with similarity never treated as authority.
5. **Local free model for drafting only:** finish the model benchmark on the actual target hardware; keep every provider disabled for real user data until terms are verified; model output never sent.
6. **Transport:** only after the architect/founder approve the WhatsApp path - build behind the existing ABC, with allowlisted test numbers; wire profile export/erase commands; shared-state rate limiting/dedupe.
7. **Operations:** secret store, encrypted DB at rest, audit-head anchoring, backups of the library DB, monitoring that respects the no-raw-question-logging rule.

## Later
Community-specific minhag support; human escalation workflow; wider corpus; Hebrew-first UX.
