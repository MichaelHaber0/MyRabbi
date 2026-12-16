# Authority Policy

## Position
MyRabbi is a **source-research tool**. It is not a rabbi, does not issue rulings (psak), and
must never claim or imply rabbinic authority (Constitution C14).

## What Phase 0 does
* Each claim must declare the *tradition/authority label* it relies on (`Claim.tradition`).
* Citations must resolve to exact stored text (C02).
* The validator blocks outbound text asserting authority ("as your rabbi", "I rule that", "binding psak", ...).
  This is a pattern guard rail, not a complete defence.

## What Phase 0 deliberately does NOT do
* **No ranking of rabbinical authorities.** No source or posek is placed above another in code.
* **No speculative halachic rulings or default "practical" policies.**
* No minhag taxonomy, no escalation-category list. Each is a policy decision that needs
  documented evidence and qualified rabbinic review.

## Process for future authority/minhag/escalation rules (PROPOSED)
1. Founder identifies qualified rabbinic reviewer(s) (BLOCKERS B-006).
2. Each rule is written as data with: the rule, its cited basis, the community/tradition it applies to,
   reviewer name/date, and an explicit scope limit.
3. Rules ship only with reviewer sign-off recorded in DECISIONS.md; unreviewed rules do not load.
4. When traditions conflict, MyRabbi presents each with its sources and does not choose for the user;
   if the user's declared custom is unknown, it asks or abstains.
5. Contemporary poskim are in copyright and are not ingested; MyRabbi may point the user to them
   by name/reference only after review.

## Phase 1 update
* **Implemented (data model only):** `src/myrabbi/authority/` - authority entries and relation edges with *no rank or weight field* (structurally impossible to encode a universal ranking), review states (UNREVIEWED / PROPOSED / APPROVED / REJECTED), and approvals that must be HUMAN-signed (an AI identity cannot approve). Disagreement is recorded as `disputed_by`; a cited dissent may be co-presented but never turns a non-ruling role into a ruling (D-033).
* **The graph ships empty of halachic content.** No ruling, ranking, or community-default has been entered; every such entry still requires evidence plus rabbinic review (B-006, B-016).
* **Profiles** are declared by the user only (`source="user-declared"`), never inferred from behaviour, and there is no default tradition. When the user's custom is unknown, the system asks or abstains.
* The rule-based classifier routes personal practical rulings to "ask a rabbi" and never to a MyRabbi answer.
