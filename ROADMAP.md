# Roadmap

Phases are gated: ChatGPT (chief architect) approves each before the next begins.

## Phase 0 - Foundations (COMPLETE, awaiting architect review)
Repo, docs, constitution, enforcement skeleton, mock transport, research (sources, WhatsApp, models), tests.

## Phase 1 - Proposed (NOT STARTED; see handoff report section 15)
1. Resolve blockers B-001..B-006 with the founder (repo visibility, WhatsApp path, license policy, rabbinic reviewer).
2. Extend the PoC corpus pipeline: pinned Sefaria-Export snapshot, per-version license gating, Hebrew-aware normalisation (niqqud/cantillation modes).
3. Retrieval: exact-ref + lexical search over the licensed store (Hebrew/Aramaic aware); no embeddings until evaluated.
4. Draft-only reasoning module behind the router with 1-2 evaluated free providers (no real user data until privacy terms are verified).
5. MyRabbi-Bench v0: citation fidelity, abstention correctness, injection resistance, hallucinated-citation rate (automatable, no rabbinic gold needed).
6. Per-user rate limiting + provider quota tracker.
7. Real WhatsApp transport behind the existing ABC (only the option approved by the architect/founder), tested with allowlisted test numbers.
8. Rabbinic review workflow for authority/minhag/escalation policy data.

## Later
Community-specific minhag support; human escalation workflow; wider corpus; Hebrew-first UX; monitoring.
