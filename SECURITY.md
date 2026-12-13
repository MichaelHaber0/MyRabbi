# Security

## Threat model (Phase 0)
Assets: users' religious-practice questions (sensitive personal data), phone numbers,
the integrity of the constitution and source corpus, the $0 budget, credentials.
Adversaries: prompt-injecting users, a hallucinating/misaligned model, other users
(cross-user leakage), provider outages/price changes, accidental secret commits.

## Controls (all IMPLEMENTED and tested unless marked)
| Risk | Control | Where / test |
|---|---|---|
| Constitutional override | JSON hash-pinned; frozen models; `amend()` always raises; re-verified before each message | `constitution/loader.py`, `test_constitution.py` |
| Prompt injection | User text is data; heuristic EN/HE screen with NFKC + zero-width normalisation; **real defence is architectural** (nothing leaves unless deterministically validated) | `constitution/screening.py` |
| Unverified outbound | `OutboundMessage` HMAC-sealed by validator; transport base class re-checks seal | `validation/outbound.py`, `test_outbound_gate.py` |
| Fabricated citations | Exact deterministic verification against licensed local store | `citations/verify.py` |
| Cross-user leakage | Store API keyed by `UserContext`; explicit cross-user read raises + audits; parameterised SQL | `privacy/store.py`, `test_privacy.py` |
| PII in logs | Audit stores hashed user id, reason codes only; length-capped details | `audit/log.py` |
| Log tampering | Hash-chained JSONL, `verify()` | `test_audit.py` |
| Paid-provider spend | Allowlist + evidence-required FREE tier + `CostGuard` kill switch; `MYRABBI_BUDGET_USD` must be 0 | `routing/`, `config.py` |
| Missing config | Fail closed, names (never values) in errors; secrets are `SecretStr` | `config.py` |
| Secret commits | `.gitignore`, `.env.example`, `scripts/scan_secrets.py` (heuristic) run in CI | `test_secret_scan.py` |

## Known limits and residual risks (be honest)
1. **Injection screening is heuristic** and will miss paraphrases. It is a first layer only.
2. **The constitution pin is not tamper-proof against a malicious committer** - it
   detects accidental/runtime modification and forces explicit, reviewable edits. Enable
   branch protection + required review on the repository (founder action, see BLOCKERS B-002).
3. **Python cannot make `OutboundMessage` construction truly private**; the HMAC seal is
   the real control. Code running in-process with access to the `Sealer` object could mint
   messages - keep `Sealer` confined to the validator/pipeline wiring.
4. **The transport provider sees raw phone numbers and message content** (and for the
   official Cloud API, Meta does too). MyRabbi pseudonymises *its own* storage only.
   See docs/research/WHATSAPP_RESEARCH.md for what is known per option.
5. **Free inference providers may retain/train on prompts** depending on terms; religious
   practice questions are sensitive. See docs/research/MODEL_RESEARCH.md. No provider is
   approved for real user data in Phase 0 (and none is wired up).
6. **The GitHub repository is currently PUBLIC** (found at Phase 0 start). No secrets or
   user data have been committed, and the scanner runs in CI, but the founder should decide
   whether to make it private (BLOCKERS B-001). Never commit real user data or `.env`.
7. At-most-once inbound handling means a crash mid-processing drops that message (user
   re-asks). Chosen deliberately over double-answering.
8. SQLite files are unencrypted at rest; host-level disk encryption is a deployment concern (Phase 1).
9. No rate limiting / abuse throttling yet (PROPOSED, Phase 1) - relevant to free-tier quotas and DoS.

## Reporting
Founder: handle privately; do not open public issues containing user data or secrets.
If a secret is ever committed: revoke it first, then purge history.
