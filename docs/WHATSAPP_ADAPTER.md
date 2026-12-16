# WhatsApp Business Cloud API adapter (local, fixture-tested, NOT live-verified)

**Status labels used below:** IMPLEMENTED (code exists), TESTED (a test in `tests/test_whatsapp_*.py` passes
against local fakes), UNVERIFIED (depends on live provider behaviour that was never observed), PROPOSED
(design only), BLOCKED (needs a founder decision, see section 11).

**Nothing in this package contacts Meta or any provider.** There is no HTTP client in the repository that can
reach the internet: the transport talks through an `HttpClient` Protocol whose default is `NullHttpClient`
(raises). No account, token, number or card exists or was requested. All tests use synthetic JSON fixtures and an
in-process `FakeCloudApi`.

Code: `src/myrabbi/transport/whatsapp/`. Tests: `tests/test_whatsapp_*.py`, fixtures: `tests/fixtures/whatsapp/`.

---

## 1. What this is

A production-shaped transport adapter that plugs into the existing seams (`transport/base.py`
`WhatsAppTransport`, `InboundMessage`, `InboundDeduper`, `RateLimiter`, `OutboundMessage`/`SealVerifier`,
`UserIdHasher`, `AuditLog`, `MessageProcessor`). It adds, in order of the data flow:

```
Meta ──POST/GET──> WhatsAppGateway ──InboundMessage──> MessageProcessor (existing, unchanged)
                     │  size cap, X-Hub-Signature-256, strict parse        │
                     │  receipts -> WhatsAppStateStore                     │ sealed OutboundMessage
                     │  de-dup (ErasableDeduper), STOP/START, window       ▼
                     │  unsupported-type safe replies           WhatsAppCloudTransport.send()
                     ▼                                            seal re-verify -> consent -> window
              CostGuard (kill switch on reported charges)         -> rate limit -> CostGuard -> split
                                                                  -> HttpClient (Null by default)
```

| Module | Responsibility | Status |
|---|---|---|
| `config.py` | `WhatsAppConfig`, `OperatingMode`, start-up validation, `from_env` | IMPLEMENTED, TESTED |
| `signature.py` | HMAC check, GET challenge | IMPLEMENTED, TESTED |
| `payload.py` | strict webhook parser (text, unsupported, statuses) | IMPLEMENTED, TESTED |
| `consent.py` | opt-out / resume keywords | IMPLEMENTED, TESTED (list is DRAFT) |
| `state.py` | SQLite state: consent, window, outbound parts, receipts, erasure | IMPLEMENTED, TESTED |
| `splitter.py` | split a sealed text into numbered parts | IMPLEMENTED, TESTED |
| `cost.py` | `CostGuard` (zero spend) | IMPLEMENTED, TESTED |
| `transport.py` | `WhatsAppCloudTransport` | IMPLEMENTED, TESTED against fake only |
| `gateway.py` | `WhatsAppGateway` (framework-agnostic request handler) | IMPLEMENTED, TESTED |
| `http.py` | `HttpClient` Protocol, `NullHttpClient` | IMPLEMENTED, TESTED |
| `safe_replies.py` | fixed pre-sealed replies | IMPLEMENTED (wording DRAFT, B-022) |
| `ratelimit.py`, `dedupe.py` | erasable subclasses of existing classes | IMPLEMENTED, TESTED |

No web server, no real HTTP client, no scheduler is shipped. The deployer must (a) call
`gateway.handle_get` / `handle_post` from a server, (b) call `transport.process_due_retries()` periodically,
(c) supply an `HttpClient`. Items (a)-(c) are BLOCKED on section 11.

The concrete class is named `WhatsAppCloudTransport` (not `WhatsAppTransport`) to avoid shadowing the abstract
base class exported by `myrabbi.transport`.

## 2. Sources read for the payload and API shapes

Public Meta developer documentation pages, read on 2026-12-16 through a web scraper (cached copies dated
2026-12-14/15; the overview page header says "Updated: Dec 4, 2026"). Only GET reads; no inquiry was sent.

* Webhooks overview: https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview
* Create a webhook endpoint (GET challenge, `X-Hub-Signature-256`): https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/create-webhook-endpoint
* `messages` webhook reference: https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages
* Status webhook reference: https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/status
* Text messages (send request, 4096 limit, response): https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/text-messages
* Error codes: https://developers.facebook.com/documentation/business-messaging/whatsapp/support/error-codes

What those pages say that the adapter relies on (each is a statement about the documentation, not about
observed behaviour):

* POST body is signed: HMAC-SHA256 of the payload with the app secret, hex digest in `X-Hub-Signature-256` after `sha256=`.
* GET verification: `hub.mode=subscribe`, `hub.verify_token`, `hub.challenge`; answer `200` with the challenge, otherwise a non-200.
* Payloads up to 3 MB; batches of at most 1000 updates; failed deliveries are retried "for up to 7 days" and "can result in duplicate webhook notifications"; webhooks "can be delayed or arrive out of order"; keep the status "furthest along" and never let a late `sent` replace `failed`.
* `messages[].from` may be omitted when the user has a username (BSUID); `type` selects the shape.
* A text send accepts a body of "Maximum 4096 characters"; the response carries `messages[0].id`.
* Status webhooks may carry `biz_opaque_callback_data` (echo of a value set at send time), `errors[].code`, and `pricing.{billable,type,category}`.
* Error-code guidance: "try again" wording for 80007, 130429, 131000, 131016, 131056, 133004, 2494100; "do not retry" for 130403 and 131050; 131047 (24h window) says to use a template.

### Fields modelled

* Envelope: `object == "whatsapp_business_account"`, `entry[].changes[].{field, value}`; only `field == "messages"` is processed.
* `value.metadata.phone_number_id` (must equal the configured number, else the change is ignored).
* `value.messages[].{id, from, timestamp, type, text.body}`. `contacts`, profile names, `context`, media ids, captions, button/interactive titles, locations etc. are deliberately NOT read.
* `value.statuses[].{id, status, timestamp, recipient_id, biz_opaque_callback_data, errors[0].code, pricing.{billable,type,category}}`.

**UNVERIFIED:** the shapes above are taken from documentation text; no live payload was ever received. Any field
absent, renamed or typed differently in production would be dropped and counted (`dropped_malformed`), never guessed.

## 3. Invariants

| # | Invariant | Where enforced | Tests |
|---|---|---|---|
| I1 | Nothing is sent unless the ORIGINAL `OutboundMessage` passes `SealVerifier.is_valid`; every retry re-verifies. | inherited `WhatsAppTransport.send` template method; retries re-enter `send` | `test_whatsapp_transport.py` (unsealed, altered text/kind/seal, foreign key, non-message, retry spy) |
| I2 | Split parts are exact slices of the verified text; `"".join(parts) == original`. Only the fixed `(i/n)` framing is added. | `splitter.py` | `test_whatsapp_splitter.py` |
| I3 | A part is sent at most once. A part that reached SENDING (crash, timeout, 504, 2xx without id) is never resent automatically. | `state.py` part state machine, `transport._send_parts` | ambiguous-outcome, crash, late-proof tests |
| I4 | Only definite non-delivery (429/500/502/503 or a listed "try again" code) is retried: bounded exponential backoff, `max_attempts`. | `transport._classify`, `state.schedule_retry` | retry tests |
| I5 | Opted-out users receive nothing except one fixed confirmation. | `transport._attempt`, `gateway._on_text` | consent + gateway tests |
| I6 | Every send (all parts, reserved up front) is authorised by `CostGuard`; billable means refused. | `cost.py`, `transport._authorize` | `test_whatsapp_cost.py`, transport cost tests |
| I7 | State and logs use hashed ids; raw numbers live only in memory. | `state.py`, logging in `transport.py`/`gateway.py` | `test_whatsapp_privacy.py` |

### 3.1 Why the splitter cannot mint a seal

`Sealer` seals `(kind, text)`; a part is neither. Adding a derived-seal API would mean editing
`validation/outbound.py`, which is out of scope and would widen who can mint. Instead the transport verifies the
ORIGINAL message, then sends slices of exactly that verified text. The invariant (I2) is tested: the concatenation of
part contents equals the sealed text, and every wire text equals `framing(i, n) + content`. A consequence: a part is
only "sealed" by derivation; the project's seal does not cover the framing line (it carries no content). If the
architect wants a cryptographic per-part seal, that needs a `Sealer.seal_parts()` change (PROPOSED).

### 3.2 Split rules (all tested)

A cut is allowed only after whitespace, outside a curly-quote span (the project's verified-quotation marker, U+201C ...
U+201D), outside any bidi embedding/isolate/override, and not inside an approximate grapheme cluster (combining
marks, variation selectors, ZWJ and emoji-modifier sequences, tag sequences, flag pairs). Preference: paragraph,
line, sentence end, any whitespace, only when the part is at least half full. Length is counted in UTF-16 code
units (conservative reading of "characters": **UNVERIFIED** which unit Meta uses). If no safe boundary fits (for
example a quotation longer than one message), the message is refused whole: nothing is sent and the caller is told
(`SendNotCompletedError`). Lone surrogates are refused. Maximum 10 parts (each part is one billable-count message).
Known limitation: the stdlib has no UAX #29 segmenter; grapheme protection is an approximation.

Partial delivery: if part k fails permanently after earlier parts were accepted, the transport sends the fixed
pre-sealed `SafeReplies.error` notice so the user is not left with an unmarked partial answer. The disclaimer sits at
the end of the rendered answer, so an interrupted multi-part answer lacks it; the numbering "(1/3)" and the error
notice are the mitigation.

## 4. Webhook gateway

`WhatsAppGateway.handle_get(query)` and `handle_post(headers, raw_body)` return a `WebhookResponse(status, body)`.

POST order: size cap (413) -> signature over the raw bytes in constant time (403) -> strict parse (400) -> receipts
-> per message: pseudonymise, de-duplicate, consent keywords, opted-out suppression, window bookkeeping, then either
the fixed unsupported-type reply or `handler(InboundMessage)` with the text UNMODIFIED.

* Unicode: Hebrew, bidi controls, zero-width characters, emoji and combining marks are passed through as decoded. Keyword matching uses a normalised COPY only.
* Unsupported types (image, audio, video, document, sticker, location, contacts, button, interactive, order, unknown, oversized text) never become text; they get a fixed bilingual reply. `reaction` and `system` are silently ignored.
* Over-long text is not truncated (a truncated question could change meaning): it gets the fixed "too long" reply.
* Malformed JSON, wrong object, bad structure, too many events => 400 with a fixed body. Individual malformed items inside a valid payload are dropped and counted. Exceptions never leak text: reason codes only, decoder errors are not chained.
* Messages older than 7 days + 1 h or more than 5 min in the future are dropped (Meta retries for at most 7 days).
* BSUID-only senders (no `from`) are dropped and counted: they cannot be hashed or addressed. BLOCKED, see section 11.
* Internal faults return 500 so Meta redelivers; redelivery is de-duplicated, so the handler is never run twice for a message that reached SENDING.

### De-duplication and crash semantics (reuses `transport/dedupe.py`)

The gateway keeps its own `ErasableDeduper` (an `InboundDeduper` plus `forget`) for webhook-level redelivery:
`CLAIMED` -> `SENDING` (set before the handler runs) -> `DONE`. `MessageProcessor` keeps its own separate deduper
(sharing one would make the processor see every message as a duplicate). A crash after `SENDING` never re-answers.
Inside the handler, `transport.reply_scope(inbound_id)` gives deterministic outbound ids, so even a re-run of the
handler is idempotent at the outbound layer.

### Outbound part state machine

`PENDING -> SENDING -> ACCEPTED | FAILED`, with `SENDING -> PENDING (retry, backoff)` only for definite
non-delivery. Outcome table (all TESTED against the fake):

| Result | Class | Effect |
|---|---|---|
| 2xx with `messages[0].id` | accepted | `ACCEPTED`, free-tier count kept |
| 429, 500, 502, 503, or error code in the "try again" set | retryable | back to `PENDING` with backoff, count released |
| 504, timeout, connection error, 2xx without id, other 5xx, unknown client exception | ambiguous | stays `SENDING`, count kept, never auto-resent |
| other 4xx / error codes (e.g. 131047, 131026, 130403, 131050, 190) | permanent | `FAILED`, count released |

An ambiguous part is resolved only by a later status webhook that carries our `biz_opaque_callback_data`
(`<outbound_id>:<part>`): that proves acceptance and moves it to `ACCEPTED` (also cancels a retry already scheduled for
that part). A `failed` status webhook with a retryable code re-queues exactly that part, if the sealed message is still
held in memory (TTL 1 h, max 1000 entries) and attempts remain. The sealed message is held IN MEMORY only: the
`Sealer` key is per process, so a persisted text could not be re-verified after a restart; consequently a restart
loses pending retries (they stay visible via `state.unresolved_sends()` / stalled `PENDING` parts and are never
auto-resent).

**UNVERIFIED:** that Meta returns 429/500/502/503 only when the message was NOT accepted. The classification is ours.
Setting `max_attempts=1` or an empty `retry_codes` makes the adapter strictly at-most-once if the architect prefers.

## 5. Receipts

`WhatsAppStateStore.apply_status` keeps the furthest-along status per provider message id
(`sent < delivered < read < played`). Late/duplicate/out-of-order events are no-ops. `failed` is not replaced by a late
`sent`; delivery proof (`delivered`/`read`) supersedes an earlier `failed`, and `failed` never overrides delivered/read.
The last rule is a design choice (documentation does not define `failed` after `delivered`): **UNVERIFIED**.

A status carrying a billable price (`pricing.billable == true` or `pricing.type == "regular"`) trips the persistent
CostGuard kill switch (section 8).

## 6. Consent and opt-out

* Opt-out is persisted BEFORE anything else happens for that message ("immediate"), survives restart, and is per user.
* While opted out the transport sends nothing, except ONE fixed confirmation (claimed atomically, so a repeat STOP or a
  retry cannot produce a second one). Inbound messages from an opted-out user are not processed or answered.
* `START`/`RESUME` clears the opt-out for reactive service and sends a fixed confirmation. A user who is not opted out
  and writes "START" is treated as an ordinary message.
* Proactive messages require an explicit proactive opt-in (`WhatsAppStateStore.set_proactive_opt_in`), which opt-out
  revokes and which `START` does NOT restore. No keyword grants proactive opt-in in this version; a conversation flow
  must call it after showing a notice that names the business (Meta's opt-in rule is quoted in
  `docs/research/WHATSAPP_RESEARCH.md` section 4.4). Proactive sending is also blocked by the CostGuard (section 8).
* Matching: the whole message, after NFKC, removal of format/combining/punctuation/symbol characters, casefold and
  whitespace collapse, must equal a listed entry (so "please don't stop explaining" is NOT an opt-out).

**Opt-out list (DRAFT; Hebrew needs review by a Hebrew speaker, tracked with B-022/B-023):**
`stop`, `stopall`, `stop all`, `unsubscribe`, `opt out`, `optout`, `remove me`, `stop messaging me`,
`stop sending me messages`, `stop texting me`, `הפסק`, `הפסק הודעות`, `הפסיקו`, `הסר`, `הסר אותי`, `בטל הרשמה`,
`הפסק לשלוח לי הודעות`.
**Resume list (DRAFT):** `start`, `resume`, `unstop`, `התחל`, `התחל מחדש`.

Known limits: free-form requests ("stop sending me these") that are not on the list are not recognised (false
negative); they must be handled by the human escalation path the Meta policy expects (see section 10). The
conversation layer's own "stop" (cancel the current dialog) is shadowed by the adapter: the adapter sees STOP first.

## 7. Rate limits

Per-user outbound limiting reuses `transport/ratelimit.py` (`RateLimiter`/`PersistentRateLimiter`) through
`ErasableRateLimiter` (adds `forget`). It is applied once per logical send in the transport (protects against loops
and unsupported-type floods). It is NOT applied to inbound text inside the gateway, because `MessageProcessor` already
takes a limiter and must keep emergency messages un-rate-limited; pass an `ErasableRateLimiter` to both the processor
and the gateway's `erasable_limiters` so erasure reaches it.

## 8. CostGuard (zero spend)

`CostGuard` ($0 budget; a non-zero budget raises `BudgetExceededError`):

* Default refuses everything (no mode configured).
* Only `service` replies inside the 24-hour customer service window can be free; marketing, utility, authentication,
  unknown and business-initiated (template) categories are refused. `test-sandbox` mode additionally allows
  business-initiated templates (Meta's documentation says test numbers need no payment method for templates, quoted in
  `docs/research/WHATSAPP_RESEARCH.md` section 3), but only to allow-listed hashed users.
* Free-tier cap: the repo research records 1,000 free service messages per business phone number per month
  (`docs/research/WHATSAPP_PHASE1.md` section 3, not re-verified here). The guard applies it over a ROLLING 31 DAYS
  (stricter than any calendar month; Meta's month boundary is **UNVERIFIED**) minus a safety margin of 50, and counts
  every message PART. A multi-part answer is reserved all-or-nothing before the first part is sent.
* Reservations are released only for sends that definitely did not happen; ambiguous sends stay counted.
* Counters persist (SQLite) so a restart cannot reset the count.
* A status webhook reporting a charge trips a persistent kill switch; only a human can clear it
  (`clear_kill_switch_by_human`). This mirrors `routing.cost.CostGuard`.
* `WhatsAppConfig` refuses `budget_usd != 0` and `allow_billable=True`.

## 9. Privacy, isolation, erasure

* All per-user rows are keyed by the 64-hex id from `UserIdHasher`; raw numbers appear in no database (tested by
  scanning the database files) and in no log line or audit event (tested with `caplog`, including the full
  lifecycle). Log lines carry fixed codes, counts and a 12-hex hash prefix only; HTTP request objects hide headers
  and bodies from `repr`.
* `WhatsAppGateway.erase_user(UserContext)` deletes: consent (including the opt-out flag), service window, inbound-id
  index, outbound and part rows, receipts, webhook de-dup rows for that user's inbound ids, rate-limit buckets and the
  in-memory retry material. It is idempotent and other users are untouched (tested).
* Residual risks (BLOCKED, section 11): after erasure a Meta redelivery of an old message (up to 7 days) would be
  treated as new; erasure also deletes the opt-out record, so a suppression tombstone is not kept; aggregated
  CostGuard counters hold no user data and are kept; `MessageProcessor`'s own deduper/audit/consent stores are outside
  this adapter and need their own erase hook.
* `WhatsAppStateStore.purge_older_than(cutoff)` implements retention for outbound/receipt rows; no schedule is set.
* In-memory material (sealed text + raw number for retries) lives up to the inflight TTL (default 1 h).

## 10. Configuration and start-up

`WhatsAppConfig` refuses to start (raises `ConfigError`, naming only the field) when: app secret or verify token is
missing/short or equal to each other; no access token; non-numeric phone number id; non-zero budget; billable
allowed; non-https base URL; `test-sandbox` without an allow-list of hashed ids or with a founder approval ref;
`free-tier-production` without a founder approval ref or with an allow-list. `from_env(mapping)` never reads
`os.environ` implicitly. Variables: `MYRABBI_WA_MODE`, `MYRABBI_WA_APP_SECRET`, `MYRABBI_WA_VERIFY_TOKEN`,
`MYRABBI_WA_ACCESS_TOKEN`, `MYRABBI_WA_PHONE_NUMBER_ID`, `MYRABBI_WA_TEST_ALLOWLIST`, `MYRABBI_WA_FOUNDER_APPROVAL_REF`,
`MYRABBI_BUDGET_USD`.

Composition (illustrative, not shipped as code):

```python
sealer_verifier = sealer.verifier()                     # the transport only ever holds the verifier
replies = SafeReplies.build(authorizer.dialog)          # pre-sealed fixed texts; verified at start
transport = WhatsAppCloudTransport(config=cfg, verifier=sealer_verifier, hasher=hasher, state=state,
                                   guard=CostGuard(path, mode=cfg.mode), replies=replies,
                                   http=<reviewed HttpClient>, limiter=ErasableRateLimiter(path))
processor = MessageProcessor(..., transport=transport, deduper=<its own InboundDeduper>)
gateway = WhatsAppGateway(config=cfg, hasher=hasher, state=state, deduper=ErasableDeduper(path),
                          transport=transport, guard=guard, replies=replies, handler=processor.handle, ...)
```

## 11. Founder / architect decisions required before ANY live use

1. **Route and eligibility (B-003, D-010):** whether Meta's AI-provider rule permits MyRabbi on the Cloud API at all, and which route (direct, partner, none). This adapter does not answer it; see `docs/research/WHATSAPP_PHASE1.md` and `WHATSAPP_PHASE2.md` (they record that AI-provider delivery is restricted by market and that Israel and the US were not among the listed permitted markets; not re-verified here).
2. **Creating any Meta account/app/number, a payment method or a card** (COST_POLICY rule 7): explicit approval, and recording the approval reference required by `founder_approval_ref`. Meta's documentation (per the repo research) stops delivering service messages after the free tier when no payment method exists; confirm that is the intended $0 stop.
3. **A real `HttpClient`** (separate, reviewed change that cannot follow redirects off-host and never logs headers/bodies) and **webhook hosting** with valid TLS (B-005).
4. **User-facing wording** of the safe replies, opt-out and resume confirmations, and the Hebrew keyword lists (B-022, B-023), including legal review of opt-in language.
5. **Opt-out semantics:** (a) should an emergency notice be sent to an opted-out user (today: suppressed, because STOP is absolute), (b) keep STOP ahead of the conversation layer's "stop", (c) whether erasure must keep a suppression tombstone, (d) whether any keyword may grant proactive opt-in.
6. **Retention** periods (`purge_older_than`) and what replaces the dropped dedupe rows on erasure.
7. **BSUID support:** users with a username may have no phone number in webhooks and cannot be hashed or addressed today.
8. **Free-tier numbers:** cap, safety margin, rolling window, per-part counting, and the max parts per answer (a 10-part answer costs 10 of the free messages).
9. **Proactive/scheduled messages and templates** are not implemented (template builder absent); whether to ever build them.
10. **Seal design:** per-recipient/purpose binding and a per-part seal (section 3.1, section 12).
11. **Asynchronous processing:** the gateway handles a request synchronously; a slow processor can exceed Meta's webhook timeout (the timeout value was not read).

## 12. Observations about existing code (not changed here)

* `OutboundMessage` seals `(kind, text)` only: it is not bound to a recipient or purpose, and `WhatsAppTransport.send` passes only the text to `_deliver`. A buggy caller could send a message sealed for user A to user B and it would verify.
* `Sealer()` defaults to a per-process random key, so sealed messages cannot be persisted or queued across restarts; `Sealer.dialog` has no length cap (the authorizer caps dialog text at 3500, but `seal_answer` output, e.g. research listings, can exceed 4096 characters, hence the splitter).
* `InboundDeduper` opens its SQLite connection with the default `check_same_thread=True` and has no erase method; unusable from a multi-threaded server and from a worker thread. `RateLimiter` state is unsynchronised (races under threads); `PersistentRateLimiter` has no erase method.
* `InboundMessage.sender_id` holds the raw number in a pydantic model whose default `repr`/`model_dump` would print it if logged.
* `MessageProcessor._send` marks SENDING before `transport.send`; if `send` raises (refusal, cost, window) the message stays SENDING forever and is never retried: consistent with at-most-once but it makes every refusal permanent for that inbound id.
* `MessageProcessor._handle_emergency` bypasses consent at its level; the adapter still suppresses sends to an opted-out user (decision 5a).
* `UserIdHasher.context_for` strips only spaces and hyphens; formats with dots or parentheses fail closed.
* `routing.cost.CostGuard` and `transport.whatsapp.cost.CostGuard` are different classes with the same name (kept distinct on purpose: different state and semantics).

## 13. Tests

`uv run pytest tests/test_whatsapp_*.py -q`. Coverage by file: signature (HMAC, tampering, replay, GET challenge),
parser (fixtures, Unicode, unsupported types, limits, malformed), splitter, cost, consent/state, transport (seal gate,
idempotency, crash, retries, policy gates), gateway (end-to-end, receipts, real `MessageProcessor`), privacy
(erasure, hashed keys, log capture), config (start-up refusal). All fixtures are synthetic and ASCII-escaped JSON.
