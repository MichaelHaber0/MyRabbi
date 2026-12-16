# WhatsApp Business Platform eligibility for an individual - Phase 3 (section 13)

**NO account was created. NO inquiry was sent. NO form was submitted. NO API was called. NO payment method
was entered.** Only public documentation pages were read (curl, Firecrawl scrape of public pages, web
search). Access date for every "VERIFIED" item: **2026-12-16**. "UNVERIFIED" = not stated on a public page
read today; it is analysis or needs Meta's answer. Quotes are short paraphrases or short verbatim excerpts.

Status vocabulary (CLAUDE.md): IMPLEMENTED / TESTED / PROPOSED / BLOCKED. Everything below is RESEARCH;
nothing is implemented against Meta. B-028/B-029/B-034 follow-ups remain engineering items.

---------------------------------------------------------------------------------------------------
## 1. Short answer

Can an INDIVIDUAL with no registered business get Cloud API test access? **Probably technically yes for a
throw-away test number, but the legal footing is weak and production is doubtful.**
- Test access is created through a Meta developer app plus a **business portfolio** ("You must have a
  business portfolio to use the platform"); the portfolio can be created during onboarding ("Select an
  existing business portfolio or create a new one"). No registered company document is requested to create a
  portfolio or a test number (VERIFIED from docs; whether Meta blocks a portfolio with no real business
  attributes at creation is UNVERIFIED).
- But the WhatsApp/Meta terms are written for businesses: the Platform Terms say the services are "solely
  for your business or commercial use" and the user warrants use "solely for business, commercial, and
  authorized purposes, and not for personal use" (VERIFIED). The Meta Terms speak of "you and the company
  that you are authorized to represent" (§1.2). Whether a non-commercial, individual-run learning project
  qualifies is **UNVERIFIED -> needs Meta confirmation (inquiry NOT sent)**.
- Production needs a display name "with a clear relationship to the business's legal name" and (for scaling)
  business verification with registration/tax/bank documents. An unregistered individual cannot supply
  those (VERIFIED requirement; Meta's handling of individuals UNVERIFIED).
- The biggest risk is not eligibility of the person but **scope of the AI policy (section 3)**.

---------------------------------------------------------------------------------------------------
## 2. Facts from Meta public documentation (VERIFIED 2026-12-16 unless noted)

| Topic | Finding | Source URL (public) |
|---|---|---|
| Legal terms version | Meta Terms for WhatsApp Business Platform: "Last Modified: September 23, 2026". `whatsapp.com/legal/business-solution-terms/` redirects to it. | `https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform` |
| Business portfolio | §2.2: you must have a business portfolio with Meta Business Suite. Docs "about the platform": a business portfolio is required; portfolios "can be verified" (optional). | terms page; `https://developers.facebook.com/docs/whatsapp/cloud-api/about-the-platform` |
| Test environment | On app creation a test WhatsApp account, test messaging account and **test business phone number are created automatically**; "relaxed messaging limits and don't require a payment method on file in order to send template messages". | about-the-platform |
| Recipient allowlist (5 numbers) | The "up to 5 recipient phone numbers" and error `(#131030) Recipient phone number not in allowed list` appear on the **Calling sandbox page, which says sandbox accounts are only available to Tech Partners**. For an ordinary developer's test number the 5-recipient cap is **UNVERIFIED** from public docs today (get-started only says add a "To" phone number; no numeric cap text found). | `https://developers.facebook.com/docs/whatsapp/cloud-api/calling/sandbox`, get-started |
| Get started prerequisites | Facebook account / managed Meta account, developer registration, a WhatsApp-enabled device; create Meta app with use case "Connect with customers through WhatsApp". | `https://developers.facebook.com/docs/whatsapp/cloud-api/get-started` |
| 24-hour window | Timer starts/resets with each user message or call; free-form (service) messages only inside the window; outside it only approved templates. | `.../cloud-api/messages/send-messages` |
| Templates | Categories marketing / utility / authentication; approval required. | pricing page |
| Pricing (as of Oct 1, 2026) | Per business phone number a free tier of **1,000 delivered service messages per month**; Meta charges from the 1,001st; resets 12am in the messaging account's timezone. "If businesses do not have a payment method... Meta will deliver service messages within the free tier but not deliver them after the free tier has been used." Non-profit overlay: service messages stay free beyond the tier only for eligible government/non-profit organisations (through Dec 31, 2027; examples public health, crisis response, disaster relief, civic engagement). Each messaging account has its own billing, payment method, spend limits. Rates for Israel $0.0053 and US/CA $0.0034 per delivered service message come from the earlier phases' rate card (not re-fetched today). | `https://developers.facebook.com/docs/whatsapp/pricing` |
| Messaging limits | New portfolio: 250 unique users per rolling 24 h outside the customer-service window; paths to scale: business verification, partner-led verification, or send 2,000 delivered template messages in 30 days, then automatic tiers 10,000 / 100,000 / unlimited. Help Center says 250 -> 2,000 conversations and quality path "minimum of 1,000 conversations over 30 consecutive days" (minor conflict with dev docs; UNVERIFIED which is current). Before scaling: up to 2 phone numbers; after: 20. | `.../messaging-limits`; `https://www.facebook.com/business/help/595597942906808` |
| Throughput | 80 messages/s default, up to 1,000 mps; pair rate limit (error 130429). | docs |
| Display name | Required at number registration; reviewed; 10 changes per 30 days. Guidelines: comply with Business Messaging Policy, accurately represent the business, not generic/geographic, no "Official"/"Verified", no Meta/WhatsApp, no promo language, no URL/email, "must have a clear relationship with the business's legal name" (e.g. the charity's legal name on its website); a personal name must show the nature of business on external sources; test/demo account display names "must still show an association with the business". | `.../display-names`; `https://www.facebook.com/business/help/757569725593362` |
| Business verification | "Requires that you upload official documents... to prove your business is registered": Certificate/Articles of Incorporation, Business Registration or License, Government-issued business tax document (self-filed tax docs not accepted), Business bank statement, Utility bill (legal business name must be on it). Hebrew documents supported. Verification is optional for sending, needed for display-name approval/more numbers/OBA unless quality path. Decision time 10 minutes - 14 business days. | `https://www.facebook.com/business/help/159334372093366` |
| Opt-in | Business must obtain opt-in that clearly says the person opts in and names the business; methods incl. SMS, website, phone, in person; honour opt-outs. | `.../getting-opt-in`; Business Messaging Policy `https://www.whatsappbusiness.com/policy/` (updated Sept 23, 2026) |
| BSUID / usernames | Required for all businesses: user identified by BSUID (`US.13491208655302741918`), scoped per business portfolio-user pair, regenerated when phone number changes; if a user enables a username, the phone number is omitted from webhooks unless messaged/received in the last 30 days or in contacts. BSUIDs in webhooks since Apr 2026, sending to BSUID since Jul 2026; business usernames reservable since Jun 29, 2026; username change limit 2 per rolling 14 days; error 147006 if the number is also used with the Business app. **Current adapter drops BSUID-only senders (B-029)**. | `https://developers.facebook.com/docs/whatsapp/cloud-api/business-scoped-user-ids` |
| Data processing | Meta acts as processor for Cloud API content; Terms §1.4 incorporate the Meta Global Processor Terms and Data Processing terms (`facebook.com/legal/terms/Meta-Global-Processor-Terms`, `.../Privacy`). 30-day retention noted in Phase 1/2 docs. | terms §1.4 |
| Data sharing limits | **New: §4.1(b)** - platform data may not be shared/transferred "to any third parties, except to a Solution Provider"; §4.1(a) no profiling beyond the message thread; §4.2 prohibited data/not HIPAA; platform data may not be used to train AI models. Whether forwarding a user's message text to a third-party LLM API violates §4.1(b) is **UNVERIFIED -> needs Meta confirmation (inquiry NOT sent)**. | terms page |

---------------------------------------------------------------------------------------------------
## 3. The AI-chatbot policy - is a Torah-learning assistant in scope?

**Text (VERIFIED, terms last modified Sept 23, 2026).** §4.7 "AI Providers": providers and developers of
"artificial intelligence or machine learning technologies, including but not limited to large language
models, generative artificial intelligence platforms, general-purpose artificial intelligence assistants,
or similar technologies as determined by Meta in its sole discretion" are "strictly prohibited from
accessing or using the WhatsApp Business Platform, whether directly or indirectly, for the purposes of
providing, delivering, offering, selling, or otherwise making available such technologies when such
technologies are the primary (rather than incidental or ancillary) functionality being made available for
use, as determined by Meta in its sole discretion; provided, however, that such technologies may be made
available to businesses in certain countries as set forth here."

Pricing/AI-provider page (updated Oct 15, 2026): since Jan 15, 2026 "AI Providers" may offer
general-purpose AI assistants "where Meta is legally required to permit this use case"; permitted markets
listed: Italy, Brazil (charged), Turkey (no charge), 29 EEA/European markets. **Israel, US, Canada, UK are
not listed.** Webhook category `general_purpose_ai`; analytics tag `AI_BOT`.

Business Messaging Policy (updated Sept 23, 2026): a word search found **no** "AI"/"artificial"/"chatbot"
clause (VERIFIED absence); automation is allowed in the 24 h window with "prompt, clear, and direct
escalation paths"; opt-in, published privacy policy, no religious discrimination. No explicit religion or
education restriction found.

Press (TechCrunch, 2025-10-18): Meta said the change "doesn't affect businesses that are using AI to serve
customers" (customer-support bot example). EC interim measures reported 2026-06-09 (no later developments
found).

**Scope analysis (ANALYSIS, not a Meta ruling):**
1. MyRabbi is domain-specific, not a "general-purpose assistant". That favours "out of scope".
2. But §4.7 also covers "LLMs... or similar technologies", the test is whether AI is the **primary**
   functionality being made available, and classification is by Meta "in its sole discretion". MyRabbi's
   primary functionality *is* an AI chat. That favours "in scope".
3. The carve-out is for "general-purpose AI assistants" legally required; MyRabbi is not in a listed
   market anyway.
4. The Meta example of permitted AI is a business using AI to serve **its own customers**. MyRabbi has no
   business serving customers - the AI is the product.
**Conclusion: unsettled and at material risk of being classified as an AI Provider outside listed
markets. Only a written Meta answer settles it - needs Meta confirmation (inquiry NOT sent).** Do not
assume safe. A deterministic, non-LLM, retrieval-only answer mode would be much more defensible but is a
product decision (founder).

---------------------------------------------------------------------------------------------------
## 4. Who must do what

### Founder (human, with identity/legal capacity) - engineering cannot do these
| Action | Documents / inputs | Note |
|---|---|---|
| Create/hold a Facebook account and register as a Meta developer; accept Meta Terms and WhatsApp Platform Terms | personal identity; legal capacity | Acceptance is a legal act: must be the founder, not an agent. |
| Decide the legal identity of the "business": sole individual, unregistered project, registered Israeli sole proprietor ("osek patur"), or non-profit | tax/registration docs if any | Drives display name, verification, non-profit pricing overlay. **founder decision** |
| Create the business portfolio and WhatsApp Business Account; add a test recipient number | a phone number the founder controls | Entering a card is NOT approved (COST_POLICY rule 7). |
| Decide whether to send the Meta inquiry (V2 draft exists in `docs/inquiries/META_INQUIRY_DRAFT_V2.md`) | - | Draft only. NOT sent. |
| Provide verification docs if production is pursued (registration certificate, government tax document, bank statement, utility bill with business legal name) | official documents, Hebrew accepted | Individual without registration cannot satisfy. |
| Privacy policy publication and opt-in text approval | rabbinic/legal review | Required by Business Messaging Policy. |
| Decide cost policy if the 1,000 free messages/number/month is exceeded (no payment method = delivery stops) | - | Stops delivery silently; engineering adds a counter and graceful notice. |

### Engineering (can do now, $0, offline)
- Keep building/testing the adapter against the local fake (no Meta contact): webhook signature verification, 24 h window state machine, template-fallback refusal, opt-in/STOP handling, escalation path, free-tier counter (1,000 per month) with fail-closed stop.
- Fix B-029: handle BSUID-only senders without storing the number; handle 30-day phone-number omission; ensure no PII in logs.
- Draft (not send) privacy policy, opt-in wording, display-name candidates satisfying guidelines.
- Design a "retrieval-only" mode toggle to reduce AI-Provider exposure (PROPOSED).
- Add a policy test that no user text is forwarded to a third party other than a declared processor (relevant to §4.1(b)).

---------------------------------------------------------------------------------------------------
## 5. Alternatives (cited, not re-researched)
See `docs/research/WHATSAPP_PHASE2.md` routes R1-R13 (including Photon, Kapso/Twilio-style BSPs, Agent
Platform, Business app/Coexistence, Channels) and `docs/research/WHATSAPP_RESEARCH.md` / `WHATSAPP_PHASE1.md`.
Nothing in this phase changes those conclusions; the new fact is that the AI-provider restriction in §4.7
(and §4.1(b)) applies to **any** route that uses the WhatsApp Business Platform, including via a Solution
Provider ("directly or indirectly"). Routes outside the Business Platform (e.g. Channels, personal-number
approaches) carry their own terms-of-service risks that are documented in Phase 2 and were not re-checked.

---------------------------------------------------------------------------------------------------
## 6. Decision tree

```
START: Does the founder want WhatsApp production via the Business Platform?
|
+-- No -> keep adapter on local fake; evaluate Phase 2 alternatives (R1-R13). STOP.
|
+-- Yes
    |
    Q1. Is there (or will the founder create) a legal entity / registered sole proprietor / non-profit? [founder decision]
    |   +-- No (individual only)
    |   |     -> Test-only path: Meta developer account + portfolio + auto test number. Production display name
    |   |        and verification likely unobtainable. Ask Meta (inquiry NOT sent) whether individuals are eligible.
    |   +-- Yes -> proceed to Q2.
    |
    Q2. Does Meta confirm in writing that a domain-specific Torah-learning assistant is NOT an "AI Provider" under §4.7? [needs Meta confirmation]
    |   +-- No / no answer -> do not launch on the Business Platform in Israel; consider retrieval-only mode
    |   |                     (non-LLM) or an alternative route; re-check if Israel is added to permitted markets.
    |   +-- Yes -> Q3.
    |
    Q3. Does Meta confirm that sending message text to an external LLM API is allowed under §4.1(b)? [needs Meta confirmation]
    |   +-- No -> use a self-hosted/own-processor model or retrieval-only mode.
    |   +-- Yes -> Q4.
    |
    Q4. Display name has a clear relationship to the legal name; verification documents available? [founder decision]
    |   +-- No -> remain on test number, 250-user limit, no scaling.
    |   +-- Yes -> verify business, publish privacy policy and opt-in, build to production gate (B-028/B-029 fixed).
```

---------------------------------------------------------------------------------------------------
## 7. Open questions

| # | Question | Tag |
|---|---|---|
| 1 | Is a Torah-learning assistant whose primary functionality is AI chat an "AI Provider" under §4.7 outside the EEA/IT/TR/BR carve-outs? | needs Meta confirmation (inquiry NOT sent) |
| 2 | Does forwarding user message text to a third-party LLM API breach §4.1(b) (no sharing except to a Solution Provider)? | needs Meta confirmation (inquiry NOT sent) |
| 3 | May an individual with no registered business hold a portfolio/WABA for a non-commercial project, given "solely for business or commercial use"? | needs Meta confirmation (inquiry NOT sent) |
| 4 | Is the 5-recipient allowlist applicable to a normal developer test number (documented only for Tech-Partner calling sandbox)? | needs Meta confirmation (inquiry NOT sent) |
| 5 | What display name is acceptable for an individual (legal-name relationship; test/demo accounts)? | needs Meta confirmation (inquiry NOT sent) |
| 6 | Does the non-profit overlay (free service messages through 2027) apply to a religious-education project? Which registration is required? | needs Meta confirmation (inquiry NOT sent) |
| 7 | Which scaling figure is current: 2,000 delivered template messages in 30 days (developer docs) vs 1,000 conversations (Help Center)? | needs Meta confirmation (inquiry NOT sent) |
| 8 | Which legal identity to use (individual, sole proprietor, non-profit)? | founder decision |
| 9 | Accept the legal terms as the founder personally (liability, data-processing role)? | founder decision |
| 10 | If the free tier (1,000 msgs/month/number) is exhausted: stop, throttle, or authorise a payment method? (currently NOT authorised) | founder decision |
| 11 | Build/advertise a retrieval-only (no-LLM) mode to reduce §4.7 exposure? | founder decision |
| 12 | Send the Meta inquiry (V2 draft, plus questions 1-7)? | founder decision |
| 13 | Rate card for Israel/US (re-verify before any budgeting; not re-fetched today). | needs Meta confirmation (inquiry NOT sent) |

## 8. Suggested records
- BLOCKERS: new B-035 (Meta AI-provider scope §4.7 unresolved), B-036 (§4.1(b) third-party data sharing and individual eligibility/display-name legal-name requirement unresolved).
- DECISIONS: record that no Meta account/inquiry exists as of 2026-12-16; test-only path is the sole $0 option; engineering continues against the local fake.
