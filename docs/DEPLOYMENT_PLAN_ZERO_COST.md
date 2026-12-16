# $0 deployment plan (Phase 2, section 17)

**Nothing has been deployed, no account created, no service activated, nothing purchased.**
No WhatsApp transport exists (production sending is BLOCKED, see B-003, B-015 and
`docs/inquiries/`). This plan is reproducible on any Linux host; the *choice* of host is open.

## 1. Measured resource profile (this sandbox, 2026-12-14)

Measurement host: Linux container, 4 CPUs, 16 GB RAM, ~6 GB free disk. These are the
**measurement machine's** specs, not a deployment target. Numbers come from running the code
against the real corpus (`var/corpus/library.db`).

| Quantity | Measured | Notes |
|---|---|---|
| Corpus DB on disk | **5.32 GB** (`library.db`) + 6.9 MB inventory | 8,583 editions, 3.1 M segments, FTS5 index included |
| Python process peak RSS during retrieval | **~35 MB** (30 searches + 20 ref lookups) | `ru_maxrss`; SQLite page cache/mmap of the 5 GB file is OS cache, not counted here: expect the OS to use free RAM for it |
| Warm FTS5 search latency | **p50 2.8 ms** (30 queries, mixed EN/HE) | |
| Cold first query | **~0.8 s** (max of the same 30) | disk cold-read; depends on disk |
| Exact reference lookup | p50 0.08 ms, max 0.23 ms | 20 lookups |
| Full test suite | 686 tests in 4.9 s wall (4.1 s user) | |
| Bench V1 (752 cases, real verifier) | 1.5 s wall | one core |
| Backup/restore | 0.24 s / 0.12 s for a 6.9 MB DB | corpus-size not measured (UNVERIFIED) |

Not measured: concurrent load, sustained throughput, local-model inference (see
`docs/research/` for the model benchmark; local 9-12B models need roughly 6-8 GB RAM and are
slow on CPU: not required for the retrieval/verification path), real WhatsApp webhook latency.

## 2. Minimum requirements derived from the measurements (ESTIMATE, not a benchmark)

* Disk: >= 8 GB (5.3 GB corpus + headroom for WAL, backups, logs). 2x if keeping a local backup copy of data (not the corpus).
* RAM: 1 GB is enough for the Python process; >= 2 GB recommended so the OS can cache hot pages of the corpus DB. No model, no GPU.
* CPU: 1 core suffices for the message path (verification is milliseconds). Extra cores only help concurrency.
* Network: inbound HTTPS for the webhook (BLOCKED until a transport is approved), outbound only to the WhatsApp provider. No external model calls (hosted models are refused for licensed text, D-048).

## 3. Reproducible setup (any Linux host; every step is free software)

```bash
git clone https://github.com/MichaelHaber0/MyRabbi && cd MyRabbi
uv sync --frozen
make check                                  # ruff, mypy --strict, secret scan, deps, tests
# corpus: reproduce from the public Sefaria-Export bucket (large; licence policy enforced per edition)
uv run python scripts/inventory_sefaria_export.py   # 1. licence inventory (metadata only)
uv run python scripts/ingest_library.py             # 2. ingest PD/CC0/CC-BY editions only
uv run python scripts/build_index.py                # 3. FTS5 index (idempotent, resumable)
# data/library/corpus.lock.jsonl pins what was ingested
# secrets: provide via the host's secret store / environment, never the repo:
#   MYRABBI_ENV=prod MYRABBI_DATA_DIR=... MYRABBI_USER_ID_PEPPER=<>=32 chars> MYRABBI_BUDGET_USD=0
#   verifier master key, Fernet key(s)  (docs/SECURITY_OPERATIONS.md section 2)
```

Production wiring MUST: use `ReplayGuard(path)`, `PersistentRateLimiter(path)`, the idempotency
store, an anchored audit log, enrolled **human** reviewers only (`production=True`). With
`production=True` the code refuses synthetic reviewers and an in-memory replay guard.

## 4. Hosting options (ALL UNVERIFIED; no signup performed, none authorised)

I did not verify any provider's current free tier, so no provider is named as suitable.
Selection criteria the founder should check before approving anything:

1. Truly $0 with no card, or an explicit founder decision to give a card (CLAUDE.md forbids it without approval).
2. >= 8 GB persistent disk and >= 2 GB RAM (section 2). Many free tiers do not offer this; if none does, the corpus can be reduced to the collections actually needed (coverage tradeoff; do NOT drop licence checks).
3. Persistent disk (the SQLite state must survive restarts) and a stable HTTPS endpoint for the webhook.
4. Provider terms permit a messaging bot and do not claim rights over the data.
5. Disk encryption available (or accept the documented limit).

Fallback with no hosting cost: a founder-owned always-on computer. This needs the founder's
decision and does not change any code path.

## 5. What is still required before any real user (all BLOCKED)

* A WhatsApp transport decision (official Business API terms, cost, and Meta approval; draft inquiries are NOT sent).
* A host decision (section 4; B-005).
* Real rabbinic reviewers (B-021): without them the reviewed-answer library stays empty and practical questions escalate.
* Privacy policy and consent wording reviewed by counsel (B-022).
* An external audit-anchor location and an off-host encrypted backup target.
