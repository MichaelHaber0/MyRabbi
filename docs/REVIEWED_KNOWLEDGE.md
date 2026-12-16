# Structured reviewed knowledge (Phase 3, section 8)

Package: `src/myrabbi/knowledge/`. Ships NO real records; every record in the tests is synthetic or a
clearly marked test fixture signed by a key generated in-process. Nothing here is a rabbinic approval.

## IMPLEMENTED

* Record types, each separately approvable (`models.py`): Claim, Term, Relationship, Module. Status
  DRAFT / UNAPPROVED / APPROVED / REVOKED.
* Ed25519 approval reusing `reviewed.ReviewerDirectory`, `ReviewerKey` and `payload_bytes` (no new
  crypto). Content hash = sha256 over the record payload excluding status and approval; any edit
  voids the approval. Approval is signed over a body with domain `myrabbi-knowledge-approval-v1`.
* Scope reuses `authority.scope.ScopeSpec`. Claims require an explicit scope (never universal).
  Term, Relationship and Module may be flagged `universal=True` (the reviewer's explicit assertion).
* Revocation: a separate signed `KnowledgeRevocation` (domain `myrabbi-knowledge-revocation-v1`),
  stored append-only.
* `KnowledgeStore` (`store.py`) over a memory or SQLite append-only log (UPDATE and DELETE are
  blocked by triggers; the connection is closed by `close()` or the context manager). Eligibility is
  recomputed on every read: latest version, not revoked, APPROVED, approval present, hash bound,
  signature valid, reviewer key active and authorised for the topic, synthetic flag consistent, and no
  synthetic content in production. Reasons: SUPERSEDED, REVOKED, NOT_APPROVED, APPROVAL_MISSING,
  CONTENT_HASH_MISMATCH, SIGNATURE_OR_KEY_INVALID, REVIEWER_NOT_AUTHORISED_FOR_TOPIC,
  SYNTHETIC_IN_PRODUCTION, SYNTHETIC_FLAG_MISMATCH.
* Production mode: strict `add` (rejects anything not eligible), requires a production reviewer
  directory (which refuses synthetic reviewers). Non-production mode is a workspace: it may hold
  drafts or tampered records, but they are never served.
* `Composer` (`compose.py`): output is only whole record fields plus slot-free fixed templates;
  every fragment names its record id and version. No free-text path. A `disputes` relationship makes it
  present both positions with attribution and never choose. Module connectives that assert a relation
  (commentary-on, codifies) need a matching approved relationship, else it abstains.
* Typed `Abstain` reasons: nothing-selected, too-many-records, bad-record-id, missing-record, revoked,
  unapproved, invalid-approval, synthetic-in-production, superseded, wrong-record-kind,
  out-of-scope, needs-profile-info, stale-policy, dispute-counterpart-not-selected,
  pinned-record-changed, needs-connecting-claim, module-invalid, too-large, validation-failed,
  internal-error.
* `validate_composition`: proves the text equals the concatenation of the fragments, each fragment is
  an exact record field or exact template, pinned hashes match the live approved records, and every
  character is from an approved record or a template.
* Models reject invisible and bidi characters and authority-claim phrasing at construction.
* CLI-free API and JSON import/export (`bundle.py`, format `myrabbi-knowledge-bundle-v1`, 2 MB and
  5000-entry limits). Import is atomic and re-verifies everything through the store.

## TESTED

207 tests (store 49, compose 55, validate and property tests 82, bundle 21), all synthetic.
Property-style tests (seeded loops, since `hypothesis` is not installed) check that revocation, hash edit,
unapproved status, forged or foreign signatures, key revocation, scope mismatch or unknown profile, and
synthetic content in production always make the composer abstain, plus determinism, character
closure over random selections, and that random junk ids never raise.

## UNVERIFIED

* Not exercised against any real reviewer workflow or real record: none exist.
* Scope semantics are inherited from `ScopeSpec`; not independently reviewed.
* Whether the fixed templates are acceptable wording for rabbis.
* Relationship kinds and connectives are an engineering vocabulary, not rabbi approved.
* Production-mode tests use generated non-synthetic test keys; they prove the code path, not any
  real approval.

## PROPOSED / BLOCKED

* PROPOSED: sealing and sending a `Composition` through the outbound authorizer with a dedicated
  template; reviewer-app screens for knowledge records. Not done.
* BLOCKED: real approved records need rabbinic reviewers (B-021, B-006).

## Bundle format

```json
{"format": "myrabbi-knowledge-bundle-v1", "records": [{"rtype": "claim", "...": "..."}],
 "revocations": [{"record_id": "...", "reviewer_id": "...", "signature": "..."}]}
```
