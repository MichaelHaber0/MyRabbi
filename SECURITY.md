# Security

## Threat model
Assets: users' religious-practice questions (sensitive personal data), phone numbers,
the integrity of the constitution and source corpus, the $0 budget, credentials.
Adversaries: prompt-injecting users, a hallucinating/misaligned model, other users
(cross-user leakage), provider outages/price changes, accidental secret commits.

## Phase 0 controls (IMPLEMENTED and tested)
| Risk | Control | Where / test |
|---|---|---|
| Constitutional override | JSON hash-pinned; frozen models; `amend()` always raises; re-verified before each message | `constitution/loader.py`, `test_constitution.py` |
| Prompt injection | User text is data; heuristic EN/HE screen with NFKC + zero-width normalisation; **real defence is architectural** (nothing leaves unless deterministically validated) | `constitution/screening.py` |
| Unverified outbound | `OutboundMessage` HMAC-sealed (now only by the Phase 1 `OutboundAuthorizer`); transport base class re-checks seal | `validation/outbound.py`, `test_outbound_gate.py` |
| Fabricated citations | Exact deterministic verification against licensed local store | `citations/verify.py` |
| Cross-user leakage | Store API keyed by `UserContext`; explicit cross-user read raises + audits; parameterised SQL | `privacy/store.py`, `test_privacy.py` |
| PII in logs | Audit stores hashed user id, reason codes only; length-capped details | `audit/log.py` |
| Log tampering | Hash-chained JSONL, `verify()` | `test_audit.py` |
| Paid-provider spend | Allowlist + evidence-required FREE tier + `CostGuard` kill switch; `MYRABBI_BUDGET_USD` must be 0 | `routing/`, `config.py` |
| Missing config | Fail closed, names (never values) in errors; secrets are `SecretStr` | `config.py` |
| Secret commits | `.gitignore`, `.env.example`, `scripts/scan_secrets.py` (heuristic) run in CI | `test_secret_scan.py` |

## Phase 1 controls (IMPLEMENTED and tested; see tests/test_security_hardening.py, tests/test_verification.py)
| Risk | Control |
|---|---|
| Forged / replayed / retargeted release approval | 12-layer verdicts carry bindings (user, question, draft, evidence, profile, policy versions) and are signed by verifier identities held in trusted config; a replay guard rejects a reused verdict; only `OutboundAuthorizer` holds the `Sealer` (D-018..D-020) |
| Model self-approval / model-written ruling | Class A text is rendered by the system from stored segments; model prose is never sent; verifier identity must differ from author |
| Prompt injection via corpus text | Retrieved text is untrusted: wrapped by `untrusted_block`, delimiters defanged, `injection_flags` surfaced; it never gains instruction authority |
| Adversarial Unicode | NFKC, zero-width/bidi controls treated as separators, spaced-letter joining in screening; tests cover homoglyph, bidi, spaced-letter and zero-width cases |
| Double-send / crash mid-send | Persistent idempotency state machine CLAIMED -> SENDING -> DONE; a stale SENDING is surfaced via `unresolved_sends()` and never re-sent automatically (at-most-once) |
| Abuse / free-tier exhaustion | Per-user + global token-bucket rate limiter with a fixed notice |
| Profile misuse | Declared-only (`source="user-declared"`), no inference, no default tradition; profile id bound into verification; export and erase implemented in the store |
| Data at rest (profiles) | Fernet encryption with MultiFernet key rotation (`rotate_token`) |
| Supply chain | `uv.lock` frozen; `scripts/verify_deps.py`; `pip-audit` clean on 2026-12-13; new dependency `cryptography` recorded (D-038) |
| Rights risk in corpus | Per-edition licence policy; provider labels treated as UNVERIFIED; conflicting-evidence editions quarantined as RIGHTS_HOLD and excluded from retrieval/quoting |
| Logging of questions | Raw question text is not logged; audit stores reason codes + hashed ids only |

## Phase 2 controls (IMPLEMENTED and tested; runbook in docs/SECURITY_OPERATIONS.md)
| Risk | Control |
|---|---|
| Restart forgets replay nonces / rate-limit state | `PersistentRateLimiter` (SQLite, fails closed); `build_stack(production=True)` refuses a missing/in-memory `ReplayGuard` (D-058) |
| Model posing as a rabbi | `is_model_identity`: model/bot ids can never be enrolled or verify as reviewers (D-057, found by Bench V1) |
| Compromised/retired reviewer key | Revocation (CLI + `revoked` section in `reviewers.json`); downstream approvals downgraded at read time; history stays verifiable |
| Stale or altered reviewed answer | Re-validated at release time against the live store, scope, policy version, reviewer status (D-043) |
| Audit truncation / rebuilt chain | `AuditLog.anchor()` + `verify_anchor()` (needs an external anchor to be meaningful) |
| Data loss / bad restore | `myrabbi.ops` backup/restore: online backup API, sha256 manifest, secrets excluded, traversal-safe, audit chain re-verified |
| Cross-user leakage in conversation layer | Bench V1 isolation scenarios against the real conversation layer |

## Known limits and residual risks (be honest)
1. **Injection screening is heuristic** and will miss paraphrases. It is a first layer; the real defence is that nothing leaves except system-rendered, verified text.
2. **The constitution pin is not tamper-proof against a malicious committer.** Enable branch protection + required review (B-002).
3. **In-process secrets.** Python cannot make `OutboundMessage` construction private; the HMAC seal and key confinement are the control. Sealer, verifier keys and cipher keys live in one process; a compromised process can mint messages. Separate-process isolation is PROPOSED (B-017).
4. **No key management.** No secret store, key ceremony or rotation schedule is provisioned; rotation exists in code only (procedures in docs/SECURITY_OPERATIONS.md are PROCEDURE, not automated).
5. **Encryption covers profile storage only.** The library DB, audit log, dedupe DB and id mappings are unencrypted at rest; host disk encryption is a deployment concern.
6. **Audit is tamper-EVIDENT, not tamper-proof.** The hash chain detects edits and `anchor()`/`verify_anchor()` detect truncation or a rebuilt chain, but only if the anchor is stored where the log writer cannot write. No external anchor location is provisioned.
7. **Rate limiter, replay guard and dedupe are persistent but single-host SQLite** (they now survive restarts; they do not coordinate across processes). Multi-process deployment needs shared state (B-019).
8. **The transport provider sees raw phone numbers and message content** (Meta does for the official API). MyRabbi pseudonymises its own storage only. No transport exists yet.
9. **Free inference providers may retain/train on prompts.** No provider is approved for real user data; none is wired up.
10. **The GitHub repository is PUBLIC** (founder decision B-001). The 5 GB library DB is git-ignored and must never be pushed.
11. **Profile export/erase are not reachable from WhatsApp commands yet.**
12. **Corpus licences are provider-asserted (UNVERIFIED);** 405 editions were quarantined after conflicting evidence, others may exist undetected (B-013).
13. At-most-once means a crash between SENDING and DONE may drop an answer (user re-asks); chosen over double-answering.

## Reporting
Founder: handle privately; do not open public issues containing user data or secrets.
If a secret is ever committed: revoke it first, then purge history.
