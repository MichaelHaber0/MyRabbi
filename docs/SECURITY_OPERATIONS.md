# Security operations runbook (Phase 2, section 17)

Status words: **IMPLEMENTED** (code + tests), **PROCEDURE** (a human step the code supports but
does not perform), **PROPOSED** (design only), **BLOCKED** (needs a founder decision or an
outside party). Nothing here has been exercised against a real WhatsApp deployment: none exists.

## 1. Requirement-by-requirement status

| Directive requirement | Status | Where / limit |
|---|---|---|
| Persistent replay protection | IMPLEMENTED | `ReplayGuard(path)` (SQLite). `build_stack(production=True)` now **refuses** a missing or in-memory guard (D-058, `test_production_refuses_a_missing_or_in_memory_replay_guard`). Single host only (B-019). |
| Persistent rate limits | IMPLEMENTED | `PersistentRateLimiter` (SQLite WAL, wall-clock, per-user + global bucket, any DB error -> silent-limited, i.e. fail closed). Single host only. |
| Reviewer key revocation | IMPLEMENTED | `ReviewerDirectory.revoke_key`, CLI `revoke`, and a `revoked` section in `reviewers.json` applied at load. Revoked keys keep history readable but can sign nothing new; reviewed answers/graph approvals/policies signed by them are downgraded at read time. |
| Model vs. authorisation privilege separation | IMPLEMENTED in code, PROPOSED across processes | Model identities can never be reviewers (D-057); models have no signing handle; only `OutboundAuthorizer` holds the `Sealer`. All keys still live in ONE process, so a compromised process can mint messages (B-017). Separate-process isolation is PROPOSED. |
| Secure key storage | PARTLY | Reviewer private keys: passphrase-encrypted key files, the passphrase is never stored (IMPLEMENTED). Server secrets (verifier master key, Fernet keys, id pepper): read from the environment / a secret store of the operator's choice (PROCEDURE, section 3). No KMS/HSM (PROPOSED, may cost money -> founder; B-017). |
| Encrypted private data | IMPLEMENTED for profiles | Fernet/MultiFernet with rotation. The library DB, audit log, dedupe DB are NOT encrypted at rest: use host disk encryption (PROCEDURE). The corpus is public-domain/licensed text, not user data. |
| DB backup/restore | IMPLEMENTED | `scripts/backup.py` (section 4). Tested: round trip, tamper, traversal, overwrite refusal, secret exclusion. |
| Dependency monitoring | PROCEDURE | `scripts/verify_deps.py` (lock consistency + sha256, in `make check`), `pip-audit` run manually (last run 2026-12-13: clean). No automated alerting (would need Dependabot/CI schedule: free on public repos, not enabled, founder to confirm). |
| Audit integrity | IMPLEMENTED (tamper-evident) | Hash chain + `anchor()/verify_anchor()` detecting truncation and rebuilt history. Only useful if the anchor is stored somewhere the log writer cannot write (section 5). |
| User isolation | IMPLEMENTED | Store API keyed by `UserContext`, cross-user read raises + audits; Bench V1 `isolation` scenarios. |
| Consent records | IMPLEMENTED | Per-purpose consent, profile used only while consent is active (D-051). Wording is a DRAFT (B-022), not reviewed by counsel. |
| Data deletion | IMPLEMENTED at store/conversation level | Delete/withdraw erase profile + consent + session memory. Backups are NOT rewritten on deletion: retention window must be stated to users (section 4). |
| Malicious source-content isolation | IMPLEMENTED | Corpus text is `untrusted_block`-wrapped, delimiters defanged, injection flags surfaced; nothing from corpus text can become an instruction; model output is never sent. |
| Reproducible $0 deployment plan | see `docs/DEPLOYMENT_PLAN_ZERO_COST.md` | Measured resource numbers; hosting provider is UNVERIFIED and unselected. |

## 2. Key inventory and separation

| Key / secret | Purpose | Lives in | Never in |
|---|---|---|---|
| Verifier master key (>=32 bytes) | derives per-layer verifier signing keys | secret store / env at process start | repo, backups, logs |
| Sealer key | HMAC seal on `OutboundMessage` | process memory, derived at start | repo, backups |
| Fernet key(s) | profile encryption (first key encrypts, all decrypt) | secret store | repo, backups, same host dir as the DB |
| `MYRABBI_USER_ID_PEPPER` (>=32 chars) | pseudonymises user ids | secret store | repo, logs |
| Reviewer Ed25519 **private** key | rabbi's approval signature | the reviewer's own machine, passphrase-encrypted | the server, the repo, backups |
| Reviewer **public** keys (`reviewers.json`) | server verifies approvals | data dir (public data, backed up) | - |

Rules: a key that must be rotated after any suspected exposure is treated as exposed
immediately (revoke first, then clean up). The server holds reviewer public keys only; there is
no code path by which the server or a model can sign as a reviewer.

## 3. Procedures

**Rotate Fernet key (PROCEDURE; code supports it):** generate a new key, put it FIRST in the key
list, run `rotate_token` over stored values, verify, then drop old keys. Keep the old key until a
restore test from the oldest retained backup decrypts successfully.

**Revoke a reviewer key (IMPLEMENTED):**
1. Add `{"id": "...", "reason": "...", "at": "<ISO time>"}` to the `revoked` list in `reviewers.json`, or run `reviewer_cli.py revoke`.
2. Restart/reload. Verify with `reviewer_cli.py queue` that entries signed only by that key now show as ineligible.
3. Revoked-key entries release as ESCALATE (never as an answer). Re-review by another enrolled reviewer is required to restore them.
4. Record the event in DECISIONS.md or the incident log. Never delete the old signed records.

**Dependency monitoring (PROCEDURE):** weekly `uv run python scripts/verify_deps.py` and
`uvx pip-audit`; a finding is a BLOCKERS.md entry before it is a fix.

**Incident: suspected key exposure:** stop the process (fail closed = no replies), revoke or
rotate, restore from the last verified backup if integrity is in doubt, verify the audit chain
against the stored anchor, then restart.

## 4. Backup and restore (IMPLEMENTED)

```bash
uv run python scripts/backup.py create var/data backups/myrabbi-$(date +%F).tar.gz
uv run python scripts/backup.py restore backups/myrabbi-2026-12-14.tar.gz var/restored
```

* SQLite files are copied with the online-backup API (consistent while running); `-wal/-shm` are skipped.
* `MANIFEST.json` carries a sha256 per file; restore refuses mismatches, absolute/`..`/non-regular members, and a non-empty target without `--force`.
* Files that look like secrets (`*.pem`, `*.key`, `.p12`, `.pfx`, `.env`, names containing "secret") are never archived and are reported; keys are backed up separately by their owners.
* `audit.jsonl` hash chain is re-verified on restore.
* Backups contain pseudonymised user data and encrypted profiles: store them encrypted and off the host (off-host target is BLOCKED on a free-storage decision). Keep the Fernet key separately, or the backup of profiles is unreadable.
* The 5.3 GB corpus DB is reproducible from sources (`scripts/ingest_library.py`, `scripts/build_index.py`) and is excluded from routine backups: back up the runtime data dir, not `var/corpus/`.
* Deletion requests do not rewrite old backups. Backups older than the retention window (proposal: 30 days) are deleted; users must be told this (counsel review, B-022).
* Measured on this sandbox: a 6.9 MB SQLite DB backs up in 0.24 s (0.99 MB archive) and restores with checksum verification in 0.12 s. The corpus-sized (5.3 GB) case was not measured (not enough free disk here): UNVERIFIED.

## 5. Audit anchoring (IMPLEMENTED, PROCEDURE to use)

`AuditLog.anchor()` returns `{count, head, at}`. Publish it daily to a place the log writer
cannot modify (a separate private repo, a paper log, an email to the founder). `verify_anchor()`
then reports "shorter" (truncation) or "differs" (rebuilt history). Without an external anchor,
the chain is tamper-evident only against partial edits (SECURITY.md limit 6).

## 6. Not done / out of scope

* Multi-process or multi-host deployment (shared state for replay, rate limit, dedupe): B-019.
* Process-level privilege separation of sealer/verifiers/model: B-017.
* WhatsApp-reachable export/erase commands: not wired.
* Penetration test or independent security review: none performed. Findings above are from our own tests.
