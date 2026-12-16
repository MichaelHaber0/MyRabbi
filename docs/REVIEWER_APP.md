# MyRabbi Reviewer App (local, authenticated, browser-based)

**Status: ENGINEERING DRAFT, IMPLEMENTED and TESTED with synthetic fixtures only. No real rabbi has used
it (BLOCKERS B-025). Nothing it shows or records is a ruling, and nothing is released to users.** Packages stay
UNAPPROVED until a real, enrolled reviewer signs with their own key (B-021).

## Run it

```bash
# Synthetic demo: fake reviewer, DEMO packages, fake corpus. Prints the demo credentials.
uv run python scripts/reviewer_app.py --demo --port 8765
# Real run (always production mode: synthetic/demo reviewers are refused)
uv run python scripts/reviewer_app.py --workspace DIR --directory DIR/reviewers.json \
    --packages DIR/packages --corpus var/corpus/library.db --corpus-version <id> \
    --authority-policy-version <id>
```

Then open the printed `http://127.0.0.1:<port>` URL. Options: `--lang he`, `--idle-timeout SECONDS`
(default 1800), `--max-failed-logins` (default 5). `--host` accepts loopback addresses only.

Workspace layout: `reviewers.json` (public keys, operator-edited, as for the CLI), `keys/<id with / as __>.key.json`
or `.pem` (the reviewer's OWN encrypted key), `packages/*.json`, and the app writes `library.jsonl`,
`decisions.jsonl` and `audit.jsonl` (hash-chained). Keys belong on the reviewer's own computer.

### Key files
* **v2 (recommended)**: scrypt (N 2^17 by default, minimum 2^14) + AES-256-GCM, parameters authenticated.
  Created by `myrabbi.reviewer_app.keyfile.generate_v2` (the demo uses it).
* **Legacy PEM** from `scripts/reviewer_cli.py keygen` is accepted unchanged (see Known defects).

### Package format
`myrabbi-review-package-v1` JSON (see `src/myrabbi/reviewer_app/demo_data/`): question, variants, `sources`
(ref, edition, language, licence label, **text**), `draft_components` (origin `model` or `engineering`),
`proposed_scope`, `synthetic`. Existing `data/review/candidates/*.json` files load too; they carry only
hashes, so source text is looked up in `--corpus` and checked against the recorded hash (otherwise
"text not available", which cannot be cited).

## What a reviewer can do
List/filter packages (status, topic, language) - read question, sources (marked **untrusted source text**,
flagged when instruction-like), model/engineering drafts (labelled), proposed scope - edit the explanation,
scope, authorities, exceptions, quotes - **Approve (scoped)**, **Reject** (reason), **Request more research**
(note), **Revoke** (one version or all) - read the version history. English and Hebrew UI (RTL).

## Security model
| Rule | How |
|---|---|
| No impersonation | A decision is signed only with the signed-in reviewer's own Ed25519 key, unlocked from their key file with a passphrase **typed for that action** (login does not keep the key). The signer id is the server-side session's, never a form field. Sessions whose role is not `reviewer` (e.g. `admin`) are refused. The key must match the enrolled public key (checked at login and before signing). |
| Existing guarantees kept | Writes go through `ReviewWorkspace` and `ReviewedAnswerLibrary`: signature + topic authorisation, consecutive versions, `supersedes`, append-only log, revocation, `production` refuses synthetic reviewers/answers. Demo mode can never be combined with production. |
| No model-text approvals | An answer identical to a model/engineering draft cannot be signed; the reviewer must confirm the wording is theirs. (PROPOSED policy, needs rabbinic/founder review.) |
| Loopback only | Non-loopback `--host` refused before binding; `Host` header must be loopback (DNS rebinding); `Origin`/`Sec-Fetch-Site` checked on POST. |
| Authentication | Random session token cookie (`HttpOnly; SameSite=Strict`), stored only as SHA-256; 30 min idle and 8 h absolute timeout; lockout after 5 failures (also counts unknown ids and wrong signing passphrases; ends sessions); constant-time token comparison; generic failure messages. |
| CSRF | Per-session token on every POST; login uses a double-submit cookie. |
| XSS / injection | Everything is `html.escape`d; no inline scripts/styles/handlers; CSP `default-src 'none'; script-src 'self'; style-src 'self'`; no external requests. Source text is data; instruction-like text is flagged, never obeyed. |
| Limits | Body 128 KiB (413), URL 2 KiB (414), 300 form fields, bounded list/line sizes, chunked bodies refused. |
| Audit | `audit.jsonl` (existing `AuditLog`): reviewer id, package id, action, UTC time, outcome, reason codes; never passphrases, keys, signatures or text. A decision is refused if its "attempt" audit entry cannot be written. |
| Validation | All inputs validated **before** the key is unlocked; a refused request writes nothing to library or decisions. |

## Verified vs UNVERIFIED
* **TESTED (synthetic)**: all rows above (`tests/test_reviewer_app_*.py`, 124 tests), including a real-HTTP round trip and a
  real Chromium run (screenshots in `docs/screenshots/reviewer_app/`, regenerate with
  `scripts/reviewer_app_screenshots.js`). The browser run found and fixed two defects that direct-call tests
  missed (Origin `null` under `Referrer-Policy: no-referrer`; favicon redirect re-issuing the login CSRF cookie).
* **UNVERIFIED**: Hebrew UI wording (no native/rabbinic review); usability for a non-technical rabbi (B-025);
  screen-reader behaviour and keyboard flow beyond markup checks; phone layout only seen in one 390x844 shot;
  behaviour with real corpora/candidates beyond loading; Windows/macOS; security review by a third party.

## Limitations / known defects
* **Weak legacy key KDF (existing code, not fixed)**: `ReviewerKey.save` (`reviewed/signing.py`) writes PKCS#8
  with only 2048 PBKDF2-SHA256 rounds; `cryptography`'s PKCS#8 builder cannot raise it. Prefer v2 key files or
  strong passphrases.
* **Approve is two writes** (library then decisions log) inside `ReviewWorkspace.approve`; the app validates and
  pre-flights everything first, but an I/O failure between the writes could leave a library entry without a
  decision record. A transactional fix belongs in `ReviewWorkspace`.
* The app reads `ReviewWorkspace._decisions` (read-only) and uses two read-only accessors added to
  `ReviewedAnswerLibrary` (`entries()`, `revocations()`).
* No HTTPS (loopback HTTP; `Secure` cookies not set). Plain HTTP on loopback is only as safe as the machine.
* Single reviewer account per browser session; no second-reviewer dissent UI (CLI only); disputed matters are
  expressed by rejecting or requesting research.
* Session state is in memory: restarting the server signs everybody out.
