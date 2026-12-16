# Verification architecture (Phase 1, extended in Phase 2)

Status: **IMPLEMENTED and TESTED** (tests/test_verification.py, tests/test_bench.py). Replaces the Phase 0 `AnswerValidator.approve()`, which only proved a quotation *exists* (D-016). Existence of a quote is necessary, not sufficient: a real verse can be cited for a claim it does not support.

## Principles
* Enforcement lives outside any model. A model may draft; it never verifies, approves or sends (Constitution; D-018).
* Each layer yields a machine-readable `LayerVerdict` (`PASS` / `FAIL` / `UNKNOWN` / `NOT_APPLICABLE`). `NOT_APPLICABLE` is legal only with a registered rule id from the closed `NA_RULES` registry, and only for layers that rule covers; free-text excuses are rejected by validation.
* **Layers 4-11 are never passed by string matching, model agreement or confidence scores.** They are PASS only by (a) a structural rule that makes the property trivially true (e.g. the system itself rendered the requested reference verbatim) or (b) a recorded human/rabbinic review (annotations or the reviewed-answer library).
* Verdicts are bound to the request (user, question, draft, evidence digest, profile, policy/constitution versions), signed by verifier identities held in trusted configuration, and replay-guarded. A verdict for one answer cannot authorise another.
* Layer 12 (outbound authorization) is performed by `OutboundAuthorizer`, the only holder of the `Sealer`. It re-renders the text itself; model prose is never sent.

## The twelve layers
| # | Layer | How it can PASS today |
|---|---|---|
| 1 | Source authenticity | Segment resolves in the library and the source work is a known, non-held record |
| 2 | Edition authenticity / licence | Edition passes `LicensePolicy`, is not `RIGHTS_HOLD`, version pinned |
| 3 | Quotation fidelity | Exact span resolution (niqqud-sensitive, no fuzzy matching) |
| 4 | Citation relevance | `CLAIM_IS_THE_QUOTATION` (N/A), or human annotation |
| 5 | Claim entailment | `CLAIM_IS_THE_QUOTATION` (N/A), or reviewed-answer library |
| 6 | Context completeness | Whole segment shown; neighbouring context from annotations/review |
| 7 | Authority applicability | Authority-graph entry with HUMAN-signed review; roles other than ruling may appear only as recorded dissent of a cited ruling (D-033) |
| 8 | Minhag / community applicability | N/A only when no practical ruling is asserted; otherwise reviewed library |
| 9 | Exception detection | N/A only when no practical ruling is asserted; otherwise annotations |
| 10 | Contradictory evidence | Recorded contradiction edges must be co-presented; unlisted contradictions fail |
| 11 | Question applicability | Question class must be in `LOOKUP_CLASSES` (torah-learning / text-interpretation / historical) for extractive answers |
| 12 | Outbound authorization | Authorizer checks all of the above, bindings, signatures, replay, rate/notice rules, then seals |

## Answer classes and release levels
* **Class A - extractive:** system-rendered whole-segment text of exactly the requested reference, only for LOOKUP_CLASSES. The only thing MyRabbi can answer today.
* **Class B - rabbi-reviewed:** entries in the signed reviewed-answer library. **The library ships EMPTY** (B-016), so nothing is class B yet.
* **Class C - abstain / human:** everything else, including practical halachic rulings, personal religious rulings, medical/emergency situations (fixed emergency notice).
* Release levels: `DEFINITIVE`, `NON_DEFINITIVE_SOURCES` (sources shown, explicitly not a ruling), `ABSTAIN`, `ESCALATE`, `EMERGENCY`. Any `FAIL`, any `UNKNOWN` in a foundation layer, or any error means fail closed.

## Phase 2 additions
* **Class B is now a real mechanism, still with no entries.** `ReviewedAnswerLibrary` entries are versioned, scope-aware (`ScopeSpec`/`ProfileSnapshot`) and signed with Ed25519 by an enrolled, topic-authorised HUMAN reviewer; a bare tradition label never authorises (D-040..D-042). Model/bot identities can never be reviewers (D-057).
* **Release-time revalidation:** a reviewed answer is re-checked against the live source store (evidence hashes), scope, policy/corpus versions, exceptions, revocation and reviewer key status before sealing (D-043). Failed foundation layers -> ABSTAIN; revoked/ineligible/suspended entry or conflicting entries -> ESCALATE.
* **Emergency routing precedes all of this** (D-039). **Non-definitive listings** are restricted to learning-type classes and are labelled "RESEARCH RESULTS - NOT GUIDANCE" (D-044).
* **Dialog sealing:** conversation-layer text is sealed by `OutboundAuthorizer.dialog()`, which refuses claims of rabbinic authority and unverified quotations (D-050).
* **Production wiring** requires a file-backed `ReplayGuard` (D-058).

## Known limits
* Layers 4-11 depend on human data that does not yet exist; the system therefore abstains on nearly all interpretive questions by design. Do not "fix" this by loosening a layer.
* The classifier that decides question class is a rule heuristic (unknown => abstain).
* Signing keys live in the same process as the authorizer (SECURITY.md #3).
* Screening of drafts is heuristic; the architecture, not the screen, is the defence.
