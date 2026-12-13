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
