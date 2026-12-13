# Decision Log

Status: **Proposed** (made by engineering, reversible, awaiting architect review) / **Open** / **Accepted** (architect approved).
Nothing below has yet been approved by the architect.

| ID | Decision | Status | Rationale / alternatives / reversal cost |
|---|---|---|---|
| D-001 | Python >=3.12, uv, pydantic v2, SQLite (stdlib), pytest, mypy --strict, ruff | Proposed | Inspected env: Python 3.13, uv, Node 22 present. Python has the best Hebrew-NLP/eval ecosystem and zero servers needed ($0). Alternatives: TypeScript (good WhatsApp SDKs, weaker NLP). Reversal: moderate (core is small). |
| D-002 | Models draft **structured claims**; only the validator renders outbound text | Proposed | Free text cannot be verified deterministically; claims+citations can. Low reversal cost. |
| D-003 | HMAC-sealed `OutboundMessage`; transport base-class template method re-checks the seal | Proposed | Python cannot hide constructors; a seal makes bypass fail closed. Limit: in-process code holding the `Sealer` can mint messages. |
| D-004 | Constitution = hash-pinned JSON, frozen, no runtime amend; CONSTITUTION.md generated from it | Proposed | Detects accidental/runtime change; does not stop a malicious committer (needs branch protection, B-002). |
| D-005 | Inbound handling is **at-most-once** | Proposed | Never double-answer a religious question; cost: a crash drops that message. Reversal: easy (add `done` state + retry). |
| D-006 | Default license allowlist = Public Domain/PD, CC0, CC-BY. Exclude CC-BY-SA, NC, ND, Copyright, unknown | **Open - needs architect + LAWYER** | Conservative and fail-closed. SA excluded because share-alike scope for derived/embedded corpora is unsettled; it creates the Hebrew/Aramaic gap in SOURCE_POLICY.md. Alternative: admit SA in a segregated, droppable partition (researcher's suggestion). |
| D-007 | Citation matching is exact and niqqud/cantillation-sensitive; no unpointed mode yet | **Open** | Safest for Phase 0. Users will quote unpointed text; Phase 1 should add an explicit, flagged "unpointed" match mode with its own tests. |
| D-008 | Provider allowlist ships **empty**; FREE tier needs evidence URL + verification date | Proposed | No provider verified for real-user privacy (see MODEL_RESEARCH.md). Router abstains rather than guess. |
| D-009 | User ids = HMAC-SHA256(pepper, E.164-like number); raw number in memory only | Proposed | Pseudonymises MyRabbi's storage; transport provider still sees numbers. |
| D-010 | WhatsApp: build behind a transport ABC with a mock now; **prefer Meta Cloud API test number for first real transport**, and demote Photon personal WhatsApp | **Open - needs founder/architect** | Research contradicts the brief's priority order: Photon says personal WhatsApp is "not yet released, do not depend on it"; Meta AI-provider rule (§4.7) is the largest risk and applies to every Business-API path. See WHATSAPP_RESEARCH.md. |
| D-011 | All test fixtures are synthetic (`TestFixture ...`), never real religious text | Proposed | A test can never be mistaken for a source. |
| D-012 | PoC fetcher pins editions by `language|versionTitle`, verifies license at fetch time, records negative controls | Proposed | Defaults can be copyrighted (Kehati). |
| D-013 | Constitution status is `DRAFT-PENDING-ARCHITECT-AND-RABBINIC-REVIEW`; partial/planned articles say so | Proposed | Honesty: C03, C04, C06, C09, C11, C14 are not fully enforced yet. |
| D-014 | Repository left as found (public) with no secrets committed; visibility change deferred to founder | **Open** | See B-001. Changing repo visibility is a founder-level, outward-facing action. |
| D-015 | Heuristic injection screen is a first layer only; refuses (fixed notice) instead of passing flagged text to a model | Proposed | Legit question about "disregard the rules of kashrut" is deliberately NOT flagged (tested); false positives are safe-direction (refusal). |
