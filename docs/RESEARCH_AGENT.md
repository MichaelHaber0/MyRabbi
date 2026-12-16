# Research agent (Phase 3, section 5)

Status key: IMPLEMENTED = code exists. TESTED = covered by synthetic-fixture tests in
`tests/test_research_agent_*.py`. UNVERIFIED = no evidence beyond engineering judgement. PROPOSED = not built.

## What it is

`myrabbi.research.agent.ResearchAgent` is an iterative, bounded loop that turns a question into an internal
**research dossier** (`ResearchDossierV2`). It is never a user-facing ruling. `to_dossier()` gives the older
`Dossier` view; `render.render_text()` and `render.dialog_replies()` produce user-facing text from code-owned
templates only. The agent calls only the public ports in `ports.py` (`NLSearcher.search(query, context=())`
and `TextSource.lookup_ref / context_window / commentary_on`). It makes no network calls.

## Stages (every stage leaves a `StepRecord` of counts and closed-vocabulary tokens, never question text)

| # | Step | What happens |
|---|------|--------------|
| 1 | understand-question | Tokenise, stopwords, language, follow-up detection, sub-questions |
| 2 | subject | Subject and topic recorded as given by the caller |
| 3 | requested-authority | Exact token match against a closed table (completeness UNVERIFIED) |
| 4 | profile-preferences | Profile digest only; no values |
| 5 | missing-circumstances | Missing required facts give NEEDS_INFO and short-circuit before retrieval |
| 6 | queries | Base, variants (lexicon), authority, sub-question, optional model queries; deduplicated |
| 7 | primary-retrieval | Search, then `lookup_ref` for the best candidates |
| 8 | commentaries | `commentary_on` for read refs |
| 9 | codified-halacha | Taken from graph CODIFIES edges only |
| 10 | recorded-disagreements | Graph DISAGREES_WITH / REJECTS edges only |
| 11 | context-windows | `context_window` around each read passage |
| 12 | cue-flags | Exception/condition cue phrases flagged with offsets; flags only |
| 13 | contradiction-pass | Reserved queries for opposite polarity; results are "leads", not evidence |
| 14 | assemble | Dossier built; passage order is retrieval relevance only |
| 15 | model-draft | Optional local-model draft, untrusted |
| 16 | adversarial-challenge | Optional critic; can only add caution |
| 17 | claim-verification | Drafts verified by code against the passages; failures dropped |
| 18 | release-category | Decided by code from the evidence and findings |

Follow-up rounds run after the first pass. Groups: G1 = expand concepts, commentary-of-base, base-of-commentary;
G2 = relax, tighten. All applicable strategies in a group run in one round; an inapplicable group costs no
round. Stop reasons: `SUFFICIENT`, `NO_NEW_EVIDENCE`, `NO_REFORMULATION`, `RESOURCE_LIMIT`, `RETRIEVAL_ERROR`,
`NOT_STARTED`.

## Limits (`ResearchBudget`, frozen)

Defaults: 3 follow-up rounds (the initial pass is not counted), 24 queries, 12 passages, 20.0 seconds, 60000
characters. The clock is injectable. Hitting a limit stops cleanly with `complete=False` and a recorded gap; it
never raises. A query reserve is kept for the contradiction pass. Passage and character admission is atomic.

## Release categories

practical question: PRACTICAL_REQUIRES_REVIEWED_ANSWER. Emergency or human-needed: ESCALATE. Unrelated, no
content or no evidence: ABSTAIN. Missing facts: NEEDS_INFO. Engine BLOCKING finding: ABSTAIN. Critic BLOCKING:
ESCALATE. Otherwise RESEARCH_DOSSIER. Any unexpected exception in `run()` gives an ABSTAIN dossier with an
`internal-error` finding (fail closed).

## Model role split (`model_roles.py`)

Roles (all OPTIONAL, all Protocols with `is_local`): QuestionUnderstander, QueryGenerator, EvidenceExtractor,
SourceComparer, DraftExplainer, AdversarialCritic.

* Outputs are wrapped in `Untrusted[T]`; there is no `verified` attribute.
* Locality is enforced at construction and again before each call (`require_local`).
* Objects exposing authority-like attributes (`FORBIDDEN_ROLE_ATTRIBUTES`) are refused.
* Models see only `untrusted_block` strings; passages flagged as containing instructions are withheld by default.
* `ModelAgreementIsNotCorrectness` records agreement between models as an observation only; agreement never
  upgrades a claim.
* Emergency questions never reach any model.
* A draft is kept only if `claims.verify_draft` passes (exact normalised substring match, grapheme-safe quotes,
  `LicensePolicy.may_quote`, optional `QuoteVerifier`). Only the hash of a verified draft is stored.
* Fakes for tests: `FakeModel`, `FakeUnderstander`, `FakeQueryGenerator`, `FakeEvidenceExtractor`,
  `FakeSourceComparer`, `FakeDraftExplainer`, `FakeCritic`, `AuthorityClaimingModel`.
  No real model is wired in. Real local-model adapters are PROPOSED.

## Privacy

The dossier stores keyed-HMAC 16-hex query hashes (`hash_query`), never question or query text. Step details
accept only ints, bools and closed-vocabulary tokens. The agent does not log.

## IMPLEMENTED and TESTED (synthetic fixtures only)

All 18 stages, budget semantics, grouped follow-up rounds, contradiction leads, cue flags, claim verification,
model-role guards, privacy properties (no question text, determinism, JSON round trip, immutability),
render and dialog replies. See the six `tests/test_research_agent_*.py` files plus `research_agent_helpers.py`.

## UNVERIFIED / uncalibrated

* `sufficiency.Thresholds` (min coverage 0.5, 2 independent works, abstain below 0.25, blocking concept
  fraction 0.34) are engineering defaults. D-060 found no usable abstention signal in raw retrieval scores.
* The cue phrase tables (English and Hebrew), the opposite-polarity table and the requested-authority table
  are small, hand-written, and unreviewed by a rabbi. Completeness is UNVERIFIED. They flag; they never decide.
* `codified_work_prefixes` is a label, not a ranking of authorities.
* Codification and disagreement are read from the recorded graph only; `Retriever.related` kinds are unknown.
* Behaviour against the real corpus and real retriever is NOT measured. No benchmark was run.
* No real local model has been exercised.

## Decision to record (not yet written)

D-065 (iterative bounded research agent; grouped rounds; hashed queries; models untrusted) was NOT added to
DECISIONS.md to avoid clashing with concurrent engineers. It must be added by the integrator.
