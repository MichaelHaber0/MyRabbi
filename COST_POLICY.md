# Cost Policy

**Total additional operating budget: $0.** Enforced in code, not by convention.

## Rules
1. Only providers whose free tier is *evidenced* (URL + verification date) may be activated
   (`ProviderSpec` refuses a FREE tier without evidence; OpenRouter ids must end in `:free`).
2. The provider **allowlist ships empty**. Adding a provider is a reviewed change requiring
   evidence in docs/research/MODEL_RESEARCH.md and architect approval.
3. `ModelRouter` raises (does not skip) on any PAID/UNKNOWN spec, never routes outside the
   allowlist, and falls back only between other allowlisted FREE providers. If none can serve, the
   system **abstains** - accuracy is never sacrificed to find a model, and cost is never
   incurred to avoid abstaining.
4. `CostGuard` has budget 0. Any reported charge (even from a "free" provider) trips a
   permanent kill switch. `MYRABBI_BUDGET_USD` must equal `0` or startup fails.
5. No automatic purchases, no payment methods on file for any service used by this project.
6. Free-tier quotas are treated as scarce: Phase 1 adds per-provider quota tracking and
   per-user rate limits; hitting a quota yields abstention/"try later", never a paid upgrade.
7. Any action that could be billable (account creation requiring a card, enabling a paid
   add-on, Meta/Photon production onboarding) requires explicit founder approval first.

## Costs incurred in Phase 0
**$0.** No accounts were created, no API keys used, no inference calls made, no services purchased.
Only public documentation and Sefaria's public read API were fetched (see docs/research/).
CI uses GitHub Actions' included free tier (public repository); if the repository is made private,
free-tier minutes apply - monitor and keep within them.

## Known cost risks
* Free tiers change terms without notice -> evidence must carry a verification date; re-verify before each release.
* Hosting 24/7 at $0 is unresolved (BLOCKERS B-005).
