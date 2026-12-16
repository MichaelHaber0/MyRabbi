# MyRabbi WhatsApp research, Phase 1: re-verification, AI-provider eligibility analysis, and inquiry drafts

**Status:** research report. Every recommendation or reading here is **proposed, pending founder/architect approval**.
**Retrieved:** 2026-12-13 (every source below was fetched on this date).
**Not legal advice.** Items marked **[LEGAL REVIEW]** need a lawyer or a written answer from the platform owner.
**Method:** read-only public GET requests, web search and page fetches. No accounts were created, no card was entered, no billable API was called, and **nothing was sent to anyone**. The two inquiry files are drafts only.
**Predecessor:** `docs/research/WHATSAPP_RESEARCH.md` (Phase 0). "P0" below means that report.

Confidence labels: **HIGH** = read in an official primary source today (raw page or raw file, not only a summarizer). **MED** = official source read through a summarizing fetch tool, or consistent secondary sources. **LOW** = inferred or secondary only. **UNVERIFIED** = could not confirm; the reason is given.

How to read quotes: text in quotation marks is verbatim from the named page. "Raw" means I downloaded the page HTML or file and read the text myself.

---

## 0. Executive summary: what changed or was corrected versus Phase 0

**Confirmed (upgraded to HIGH where noted):**
1. **The October 2026 pricing change is real and as P0 described.** Meta's pricing page (shows "Updated: Dec 11, 2026") says service messages "became free as of Nov. 1, 2024", that Meta "resumed charging" for them per message from 2026-10-01, and that "Meta provides every business phone number with a free tier of 1,000 service messages per month". The official USD rate card (an XLSX I downloaded and parsed) gives **Israel $0.0053** and **North America (US and Canada) $0.0034** per delivered service message. These match P0's numbers. **HIGH.**
2. **Without a payment method, delivery stops after the free tier.** Quoted on Meta's page; unchanged from P0. **HIGH.**
3. **§4.7 "AI Providers" now read in full from the official page (upgrade from MED to HIGH).** The desktop URL is JavaScript-rendered, but the mobile host `m.facebook.com` serves the same document as plain HTML. The full verbatim clause is in §2.1 below.
4. **Photon personal WhatsApp: no change in its docs.** The docs page still says "Not yet released... As of October 22, 2026, personal WhatsApp is in internal testing." The 2026-11-27 weekly update (rollout "starting now") is the only contrary item; the 2026-12-04 and 2026-12-11 updates say nothing more about it. **HIGH** for what the pages say; actual availability remains **UNVERIFIED**.

**Corrected or newly found:**
5. **CORRECTION, test-number limit.** P0 said the 5-recipient limit appears on the calling-sandbox page. That is true, but the same page now begins "**Sandbox accounts are only available to Tech Partners.**" The current Cloud API Get Started page (updated 2026-12-11) states no recipient limit for the automatic test number. So the "5 recipients" figure is **not confirmed for an ordinary developer's test number**. Downgraded to **LOW-MED**.
6. **NEW, a second Meta agreement frames the platform as business-only.** "WhatsApp Terms for WhatsApp Business Platform" (effective 2026-09-23, raw): "These Platform Services are solely for your business or commercial use" and you warrant you will use them "solely for business, commercial, and authorized purposes, and not for personal use." It does not require an LLC or EIN, but a free education project run by an individual is a real classification question. **HIGH** for the text; its application is **UNVERIFIED**.
7. **NEW, payment is a contractual term.** Meta Terms §3.5 (raw): "you agree to settle fees as either an invoiced or non-invoiced customer... Non-invoiced customers must provide a funding instrument". The pricing page separately says a business without a payment method can still send within the free tier. Both are quoted in §1 and §3. **HIGH.**
8. **NEW, Photon terms bar "Prohibited Data" that includes GDPR Article 9(1) special categories.** Religious beliefs are an Article 9(1) category. Photon ToS §3.4 says "Customer must not use any of the Services with Prohibited Data". Torah-study chats may reveal religious belief. This is a possible Photon-specific blocker for EU/UK users. **HIGH** for the text; **[LEGAL REVIEW]** for the application.
9. **NEW, Photon minimum age.** Photon's Privacy Policy (last updated 2026-09-25): "The Service is not directed to individuals under the age of 18." The Photon ToS contains no minimum-age clause I could find. **HIGH** for the policy text.
10. **NEW, regulatory context for the AI-provider rule.** The European Commission's press release of 2026-06-09 (read via PDF text) says it ordered Meta to restore free access for "third-party general-purpose AI assistants" in the EEA. Meta's AI-providers pricing page lists EEA markets, Italy, Brazil and Türkiye as the only markets where AI Providers may send service messages. Israel and the US are not on that list. **HIGH.**
11. **Meta's own wording targets "general-purpose AI assistants".** Meta's AI-providers page says AI Providers "are only permitted to offer general-purpose AI assistants on the WhatsApp Business Platform where Meta is legally required to permit this use case." The Terms clause itself is wider (see §2). This is the textual hinge for MyRabbi's classification.
12. **The Business Messaging Policy moved.** `whatsapp.com/legal/business-policy` now 301-redirects to `https://whatsappbusiness.com/policy/` (last updated 2026-09-23, unchanged). **HIGH.**

**Still unresolved (the biggest open items):** (a) whether Meta treats MyRabbi as an AI Provider; (b) whether an individual with no registered business can complete Meta onboarding and register a number; (c) whether any hard zero-spend control exists; (d) how Photon's personal WhatsApp connects, and whether it is released.

---

## 1. Task 1: Meta pricing change (October 2026), re-verified

### 1.1 What the official pages say today

Primary pages (all fetched raw on 2026-12-13):
- Pricing: https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing (**"Updated: Dec 11, 2026"**)
- AI Providers pricing policy: https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers ("Updated: Oct 15, 2026")
- Prepaid billing: https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/prepaid-billing ("Updated: Sep 8, 2026")
- Rate cards linked from the pricing page: "USD list rates" (XLSX, header: "Cost per message in USD on the WhatsApp Business Platform, effective October 1, 2026") and "USD rates effective Jan. 1, 2027" (XLSX, header says "This is not our current rate card").

| Question | What the page says (verbatim where quoted) | Confidence |
|---|---|---|
| Effective date of the change | "This page reflects pricing updates that became effective as of October 1, 2026 by Messaging account timezone." "Meta resumed charging, on a per-message basis, for messages that were previously free: Service messages, which became free as of Nov. 1, 2024." | HIGH |
| Are service messages free? | **Partly.** "Meta provides every business phone number with a free tier of 1,000 service messages per month." "Each business phone number has one free tier of 1,000 delivered service messages per month. Meta charges as of the 1,001st service message per month, after the free tier has been used." "Unused service messages in the free tier do not roll over." Reset is at "12am by Messaging account timezone". | HIGH |
| What counts as a service message | "Service – Any non-template message not powered by the Meta Business Agent Platform. These can be powered by a 3rd-party AI solution or people (like customer service representatives)." Non-template messages can only be sent "in an open 24-hour customer service window". | HIGH |
| Messages from users | "Meta does not charge for messages from users to businesses." Charges apply "only when a message is delivered. Meta does not charge for messages sent." | HIGH |
| Utility replies in the window | Also resumed charging on 2026-10-01: "Utility messages sent in response to users (thus in an open customer service window), which became free as of July 1, 2025." | HIGH |
| Free entry point | If a user messages via a click-to-WhatsApp ad on the Android or iOS app, "the FEP window may remain open for up to 7 days. While open, Meta does not charge for marketing, utility, authentication or service messages." Only relevant if MyRabbi ran such ads. | HIGH |
| Customer service window | "a 24-hour timer called a customer service window starts" when the user messages; it resets on each user message; outside it "businesses can only send template messages". | HIGH |
| Payment method after the free tier | "If businesses do not have a payment method for their Messaging account(s), Meta will deliver service messages within the free tier but not deliver them after the free tier has been used." Also: businesses without a payment method on file by 2026-09-30 faced "Meta will stop delivering service messages as of when they become charged on October 1, 2026." | HIGH |
| Non-profit / government exemption | "Service messages remain free beyond the monthly free tier only for eligible government and non-profit organizations", in effect "through December 31, 2027". Examples: "Government departments and agencies" and "Community non-profit organizations, including those in public health, crisis response, disaster relief and non-partisan civic engagement". Eligibility is flagged by Meta (webhook `paid_exempt`, field `service_pricing_policy_info`). A religious-education project is not among the named examples, and the page gives no application route. | HIGH (text); eligibility UNVERIFIED |
| Price-change calendar | "Meta may update pricing only on the 1st day of each quarter... January 1, April 1, July 1, and/or October 1." A further update takes effect 2027-01-01. | HIGH |
| Meta's own AI product | Meta Business Agent messages are charged "$2.00 USD per 1 million (M) tokens"; "approximately 4–5 cents (USD) per message". The pricing page also compares it with "3rd-party AI solutions" for service messages, so third-party AI-powered service messages are an anticipated use. | HIGH |

### 1.2 Per-country rates officially published (USD, per delivered message)

Source: the official USD rate card XLSX linked from the pricing page, effective 2026-10-01, parsed by me. The pricing page itself prints no per-country figures, only links to the files.

| Market | Marketing | Utility | Authentication | **Service** |
|---|---|---|---|---|
| **Israel** (standalone market on the card) | 0.0353 | 0.0053 | 0.0053 | **0.0053** |
| **North America** (the card's market covering US and Canada) | 0.025 | 0.0034 | 0.0034 | **0.0034** |
| United Kingdom (reference) | 0.0635 | 0.022 | 0.022 | 0.022 |
| Germany (reference) | 0.1365 | 0.055 | 0.055 | 0.055 |

- The 2027-01-01 USD card (XLSX, "not our current rate card") shows the same service rates for Israel (0.0053) and North America (0.0034). **HIGH.**
- Meta also publishes cards in other currencies. I did not verify whether an ILS card exists, or which billing currency an Israeli account would get. **UNVERIFIED.**
- Services within the free tier are $0 (1,000 per business phone number per month). My arithmetic, not Meta's: if every answer were split into two delivered messages, that is about 500 answers per number per month before charges begin. **LOW (inference).**

### 1.3 Is a payment method required to keep sending after the free allowance?
- **Yes, per Meta's pricing page**, delivery after the free tier needs a payment method (quote above). **HIGH.**
- Meta Terms §3.5 (raw): "When you use the WhatsApp Business Platform, you agree to settle fees as either an invoiced or non-invoiced customer. Invoiced customers are those for whom Meta sets a maximum spending limit... Non-invoiced customers will have their funding instrument charged for usage. In its sole discretion, Meta may classify you as an invoiced customer or non-invoiced customer". §3.7: non-invoiced customers "must provide a funding instrument". **HIGH.**
- Whether Meta demands a card at the moment a real number is registered is **not stated** in what I read. **UNVERIFIED** (I did not run the flow).
- **Prepaid billing exists only in India (INR, UPI)**: "Prepaid billing is available in India". It does not apply to an Israeli or US account. **HIGH.**

### 1.4 Plain verdict on the Phase 0 pricing claims

| P0 claim | Verdict |
|---|---|
| Service messages not free since 2026-10-01; 1,000 free per number per month | **CONFIRMED** (HIGH) |
| Rates: North America $0.0034, Israel $0.0053, UK $0.022, Germany $0.055 | **CONFIRMED** against the official USD XLSX (HIGH) |
| Marketing to North America $0.025 | **CONFIRMED** (HIGH) |
| Without a payment method, delivery stops after the free tier | **CONFIRMED** (HIGH) |
| Pricing can change only on 1 Jan, 1 Apr, 1 Jul, 1 Oct | **CONFIRMED** (HIGH) |
| Non-profit exemption through 2027-12-31, eligibility set by Meta | **CONFIRMED** (HIGH). MyRabbi's eligibility remains UNVERIFIED |
| Pricing page "Updated Dec 11, 2026" | **CONFIRMED** (raw page header) |
| FEP up to 7 days | **CONFIRMED** (HIGH) |
| "5 recipients on the test number" | **PARTLY CORRECTED**, see §0 item 5 and §3.5 |
| "Service messages remain free inside the 24-hour window" (the pre-October rule) | **No longer true.** Only the 1,000-message monthly tier is free, plus the exemption and FEP cases |
| Any statement that a US or Israeli price is "per conversation" | Not in P0. Meta's page confirms conversation-based pricing is "deprecated", replaced by per-message pricing on 2025-07-01 |

---

## 2. Task 2: eligibility analysis for the AI-provider rule (analysis, not a conclusion) **[LEGAL REVIEW]**

### 2.1 The exact clause (HIGH)

Source: Meta Terms for WhatsApp Business Platform, "Last Modified: September 23, 2026". Canonical URL https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform; `https://www.whatsapp.com/legal/business-solution-terms/` and `...?lang=en` return HTTP 301 to it (checked by response headers). The desktop page is JavaScript-rendered. I obtained the full text as static HTML from `https://m.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform` and read it raw. (The Wayback Machine could not be used: the environment's proxy returned 403 for archive.org snapshots.) The "Last Modified" line and the section numbering are on the page itself.

> **4.7 AI Providers.** "Providers and developers of artificial intelligence or machine learning technologies, including but not limited to large language models, generative artificial intelligence platforms, general-purpose artificial intelligence assistants, or similar technologies as determined by Meta in its sole discretion ("AI Providers"), are strictly prohibited from accessing or using the WhatsApp Business Platform, whether directly or indirectly, for the purposes of providing, delivering, offering, selling, or otherwise making available such technologies when such technologies are the primary (rather than incidental or ancillary) functionality being made available for use, as determined by Meta in its sole discretion; provided, however, that such technologies may be made available to businesses in certain countries as set forth here. Notwithstanding the foregoing, you may retain an AI Provider as your Solution Provider. In such cases, you may not directly or indirectly allow WhatsApp Business Platform Data, including any anonymous, aggregate, or derived forms of WhatsApp Business Platform Data, to be used to create, develop, train, or improve any machine learning or artificial intelligence systems, models, or technologies, including large language models (collectively, "AI Models"); provided that you may use WhatsApp Business Platform Data to fine-tune an AI Model that is for your exclusive use, so long as this does not result in WhatsApp Business Platform Data being used to create, develop, train, or improve any other AI Models. This Section survives termination of these Terms."

Related text, same document (HIGH):
- §1.3: "different or additional terms may apply when you access and use other AI-related technologies in connection with the WhatsApp Business Platform."
- §4.1(c): you must not "distribute, sell, resell, or rent the WhatsApp Business Platform to third parties".
- §5.3: Meta may "immediately suspend or terminate" for a breach. §5.2: Meta "may terminate this Agreement at any time for any reason upon notice".

Note on structure: "general-purpose artificial intelligence assistants" is one item in a list introduced by "including but not limited to", followed by "or similar technologies as determined by Meta in its sole discretion". The limiting test is **"primary (rather than incidental or ancillary) functionality being made available"**, not "general-purpose".

### 2.2 Meta's pricing/policy page for AI Providers (HIGH)
https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers ("Updated: Oct 15, 2026"):
- Defines AI Providers as "Providers and developers of artificial intelligence or machine learning technologies, such as large language models, generative artificial intelligence platforms, general-purpose artificial intelligence assistants, or similar technologies who provide certain services on WhatsApp Business Platform."
- States Meta's reason: "Effective January 15, 2026, WhatsApp's Terms of Service update 'AI Providers' are only permitted to offer general-purpose AI assistants on the WhatsApp Business Platform where Meta is legally required to permit this use case."
- Lists the only markets where AI Providers may send service messages: Italy (+39), Brazil (+55, charged), Türkiye (+90, no charge since 2026-10-15), and 29 European markets (no charge since 2026-05-13). **Israel and the US are not listed.** Webhooks label such traffic `general_purpose_ai` and the pricing-analytics category is `AI_BOT`.
- Also states: "Pricing updates for service messages launching October 1, 2026 do not apply to AI Providers."

### 2.3 WhatsApp Business Messaging Policy (HIGH)
https://whatsappbusiness.com/policy/ (redirect from `whatsapp.com/legal/business-policy`; "Last updated: September 23, 2026"):
- No clause bans or defines AI, chatbots or religion-related services. On automation: "You may use automation when responding during the 24-hour window, but must also have available prompt, clear, and direct escalation paths" (for example "In-Chat Human Agent transfer").
- Opt-in: you may contact people only if "they have given you their mobile phone number or username" and "you have received opt-in permission".
- "You are responsible for and must secure all necessary notices, permissions, and consents... including maintaining a published privacy policy".
- Non-discrimination: "Organizations must not wrongfully discriminate or suggest a preference for or against people because of... religion". This is about unfair treatment of people; it does not bar religious content, but the founder may want it checked. **[LEGAL REVIEW]**
- Age: messages "gated per legal age"; regulated-vertical messaging "may not be sent to people under 18". Religious education is not listed among those verticals in the lines I read.

### 2.4 Meta's published guidance on permitted vs restricted AI use
- **Official, HIGH:** the pricing page treats "3rd-party AI solution" powered service messages as ordinary service messages. The Terms allow you to "retain an AI Provider as your Solution Provider". The Commission's press release (below) describes the policy as aimed at "third-party general-purpose AI assistants".
- **Secondary, MED:** TechCrunch (2025-10-18, https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform/, read in Phase 0) reports Meta saying the change "doesn't affect businesses that are using AI to serve customers on WhatsApp", with a travel company's customer-service bot as the example.
- **Secondary, LOW-MED:** a blog dated 2026-12-13 (https://deniz.in/meta-begins-removing-third-party-ai-agents-from-the-whatsapp-business-api) says Meta removes agents "whose product is the assistant itself", and quotes Meta (via Engadget) as "General purpose AI assistants are not permitted to use the WhatsApp Business API". It names Instinct (removal 2026-12-14) and Twin (stop by 2027-01-04). I could not confirm these in an official Meta source. **UNVERIFIED.**
- **Official, HIGH (EU regulator):** European Commission press release 2026-06-09, https://ec.europa.eu/commission/presscorner/detail/en/ip_26_1276 (PDF text read): the Commission "ordered Meta to restore free access to WhatsApp for rival general-purpose AI assistants", and notes Meta's policy of "15 October 2025... banning third-party general-purpose AI assistants". The case is ongoing and "the substantive investigation on the merits... is still ongoing." The order concerns the EEA only. This shows the rule is contested; it does not help a non-EEA project.
- **I found no official Meta page that lists examples of "specialized" or "domain-specific" AI services that are permitted or prohibited.** **UNVERIFIED.** That absence is why a written answer from Meta matters.

### 2.5 Arguments that MyRabbi qualifies as permitted (honest case for)
1. **Not a general-purpose assistant.** Meta's stated rationale (pricing page, TechCrunch quote, Commission press release) is about general-purpose assistants. MyRabbi is domain-limited (Torah and halachic study questions), answers from cited texts, and is designed to abstain when unsure.
2. **MyRabbi does not develop or sell AI technology.** §4.7 reaches "Providers and developers of artificial intelligence or machine learning technologies". If MyRabbi uses a third-party model through an API, the AI Provider is arguably that model vendor, and the clause itself contemplates a business that "retain[s] an AI Provider as your Solution Provider". [FOUNDER: confirm how MyRabbi uses models; I do not know and did not assume.]
3. **Meta's pricing page expressly contemplates third-party AI-powered service replies** ("These can be powered by a 3rd-party AI solution or people").
4. **The content, not the model, is the product.** The value delivered is cited source material and study help in a narrow domain, with the model as the delivery mechanism.
5. **Free to users, with no resale of AI access.** §4.1(c) bars reselling the platform; a free study service does not do that.
6. **Meta's published concerns (economic: general-purpose chats burn resources without revenue) do not obviously describe a small niche service.** This is an inference from press reports. **LOW.**

### 2.6 Arguments that MyRabbi does NOT qualify (honest case against)
1. **The AI chat is the primary functionality.** The test is "the primary (rather than incidental or ancillary) functionality being made available for use". For MyRabbi the conversational AI is the whole product. It is not a support tool attached to some other business.
2. **The clause is not limited to "general-purpose".** The list says "including but not limited to... generative artificial intelligence platforms... or similar technologies as determined by Meta in its sole discretion". A domain-specific generative AI service can fit "similar technologies". Meta's pricing page uses the narrower "general-purpose" wording; the Terms use the wider test. The Terms control (§1.3 says "these Terms control").
3. **Meta's only stated examples of permitted AI are businesses serving their own customers** (travel-company support bot). MyRabbi has no pre-existing business whose customers it supports.
4. **"Directly or indirectly".** Using a Solution Provider such as Photon does not remove the issue.
5. **Sole discretion, no published appeal.** Meta may also terminate "for any reason upon notice" (§5.2).
6. **Not in an exempt market.** If users are in Israel or the US, the carve-out for markets where Meta is "legally required" does not apply, per the AI Providers page.
7. **"Business or commercial use" framing.** The separate WhatsApp Terms for WhatsApp Business Platform say the services are "solely for your business or commercial use". An individual-run, free religious-education service is not an obvious fit and could draw a separate objection.
8. **Enforcement is current.** Secondary reporting says removals are under way. **LOW-MED.**

### 2.7 Lowest-risk honest framing questions to put to Meta
Principles: describe the product exactly as it is, state that AI is the primary functionality, avoid euphemism, and ask Meta to classify rather than argue.
1. "Is a free WhatsApp service whose primary functionality is an AI assistant that answers Torah and halachic study questions from cited texts, abstaining when unsure and declining unrelated requests, an 'AI Provider' under §4.7 of the Meta Terms for WhatsApp Business Platform?"
2. "If the answer depends on facts, which facts decide it (for example, whether the operator develops or trains the model, whether the assistant is limited to one subject area, whether the service is free)?"
3. "Does Meta consider an operator that uses a third-party model (and does not train or develop one) to be an 'AI Provider' or a business that has retained one?"
4. "Does Meta offer any pre-approval or written classification process for a specialized AI service, and does an answer from developer support bind Meta?"
5. "Are there country-specific differences for [TARGET COUNTRIES] beyond the countries listed on the AI Providers pricing page?"
6. "Is a service like this, run by an individual with no registered business, within 'business or commercial use' in the WhatsApp Terms for WhatsApp Business Platform?"
These are built into the draft in `docs/inquiries/META_INQUIRY_DRAFT.md`.

**Bottom line (analysis only):** The official sources do not settle it. The text of §4.7 is broad, its test is "primary functionality", and the decider is Meta "in its sole discretion". Meta's public rationale and examples point at general-purpose assistants, which helps. The fact that the AI is the product hurts. Risk is materially higher than for a support bot, and only a written Meta answer reduces it. **[LEGAL REVIEW]**

---

## 3. Task 3: operating questions answered from official documentation

### 3.1 Can an individual without an LLC or EIN operate this?
- **No official page says an LLC or EIN is required.** Meta Terms §2.2: "you must have a business portfolio with Meta Business Suite". The Cloud API docs call a business portfolio "a container for your WhatsApp accounts and Messaging accounts" and say "Business portfolios can be verified". Get Started: "Select an existing business portfolio or create a new one." No legal-entity requirement is stated there. **HIGH** (text); consequence **UNVERIFIED** (I did not run the flow).
- **Business verification is optional.** The messaging-limits page lists verification as one of three ways to reach the 2,000 tier; the others are "send 2,000 delivered messages... within a 30-day moving period, using templates with a high quality rating". An alert type also says "Verify your identity" can be requested. **HIGH.**
- **But the framing is business-only.** Meta Terms §1.2: "you and the company that you are authorized to represent". WhatsApp Terms for WhatsApp Business Platform §1 and §3(a): "solely for your business or commercial use" and "not for personal use". The §1.2 authority warranty applies "on behalf of a company or other legal entity". **HIGH.** Whether a free project run by an individual counts as "business or commercial" is not answered. **UNVERIFIED. [LEGAL REVIEW]**
- **What documents Meta accepts from sole proprietors for verification:** Meta's help pages would not load as text. A search summary points to US sole-proprietor tax schedules (Schedule C/E/F) and "government documents that can validate the business legal name and address" for markets without defined requirements. **LOW**; sources: https://www.facebook.com/business/help/497330474385146 (title only), https://www.facebook.com/business/help/2058515294227817.
- **Photon:** its ToS is "between Something Great Inc. ("Photon") and the entity or individual that accepts this Agreement". So an individual may be a Photon customer. **HIGH.** Meta's rules still apply to WhatsApp Business through Photon.

### 3.2 Can one number serve multiple independent users?
- **Production Cloud API number: structurally yes.** A "customer service window" opens "with each user message"; the messaging limit counts only "unique WhatsApp user phone numbers your business can deliver messages to, outside of a customer service window"; limits are set "at the business portfolio level and are shared by all business phone numbers". Throughput: "up to 80 messages per second by default"; pair limit of 1 message per 6 seconds to the same user. **HIGH** for the mechanics; the statement "any user may message it" is my reading of those mechanics (**MED**). Public multi-user use is the platform's purpose per Meta Terms §1.1 ("interact with consumer users on the WhatsApp network"). **HIGH.**
- **Test number:** Get Started says add a "To phone number that will receive the test message". The only documented recipient cap (5) is on the Tech-Partner-only sandbox page. **LOW-MED** for ordinary developers.
- **Agent Platform:** one agent serves only its creator (see §3.5).
- **Photon shared lines:** each end user needs a separate "assignment" (Free plan 25, Pro 100).

### 3.3 Is a payment method mandatory (to register; to continue)?
- **Test environment:** no. "test accounts and test phone numbers... don't require a payment method on file in order to send template messages." (About the platform, updated 2026-12-11.) **HIGH.**
- **To continue past the free tier:** yes, per §1.3. **HIGH.**
- **To register a real number:** not stated in the docs I read. **UNVERIFIED.**
- **Photon WhatsApp Business:** "A card on file for your organization. Connecting is free, but Photon registers a number only after a card is on file." **HIGH.** Photon Free plan: "Add a payment method before you buy resources or turn on paid features." **HIGH.** Whether Photon personal WhatsApp needs one: **UNVERIFIED**.
- **WhatsApp Agent Platform:** "WhatsApp currently makes the 3P Platform available at no charge." (Terms last updated 2026-08-25.) **HIGH.**

### 3.4 Are there guaranteed zero-spend controls?
- **No guaranteed control is documented.** I found no page that promises a hard spend cap, a "no-card" production mode, or an automatic stop for non-invoiced accounts. **UNVERIFIED.**
- What the documents do say:
  - Billing attribution page: "Each Messaging account maintains its own billing relationship, payment method, and spend limits". No setting or limit values are given. **HIGH** (text), mechanism unspecified.
  - Meta Terms §3.2 and §3.5: invoiced customers have "a maximum spending limit for the WhatsApp Business Platform" set by Meta; Meta "may suspend" access if you "approach, reach, or exceed" it. Meta classifies you "in its sole discretion". **HIGH.**
  - **Behavior with no payment method:** delivery continues within the 1,000-message free tier and stops after it (pricing page). This would act as a de facto $0 stop **if** Meta allows a real number to operate with no payment method, which is **UNVERIFIED**. §3.5 also describes settlement as either invoiced or via a funding instrument.
  - **Prepaid** (the only documented hard stop by design) is India-only.
  - **Photon:** no WhatsApp per-message fee ("Photon does not charge per-message usage fees for iMessage, WhatsApp, or Telegram sends"), but a card and a $2/month number are needed for WhatsApp Business, and Meta's charges are billed by Meta. **HIGH** (docs; Photon page checked today).

### 3.5 Is a personal WhatsApp available for testing?
| Route | Status today | Confidence |
|---|---|---|
| **Meta Cloud API test number** | Created automatically in Get Started; "WhatsApp-enabled device for sending and receiving test messages". Free, no payment method for template messages. Recipient cap for ordinary test numbers not stated on the current page; "5" appears only on the Tech-Partner sandbox page. | HIGH / LOW-MED for cap |
| **WhatsApp Agent Platform** | Official, no charge. Each user creates an agent in WhatsApp (Settings, Agents) and reads an API key. "Only you can chat with your agent" (FAQ). Developer manual v1, 2026-08-25: "An agent may only message its creator" (HTTP 403 otherwise); 12 sends per minute. FAQ: "currently only available in limited countries"; the country list is not published. Not end-to-end encrypted. Agent Terms: 13+ or "a greater age required by law". Terms also describe agents "operated by another person or company" ("Agent Providers"), which sits oddly with the creator-only rule in v1; the roadmap is unknown. | HIGH (manual, terms); FAQ via summarizer MED |
| **Photon personal WhatsApp** | See §4. Docs: not released. | HIGH (docs) |

### 3.6 Is public multi-user operation permitted, and under what limits?
- **Messaging tiers (HIGH, updated 2026-05-21):** new portfolios start at 250 unique recipients per moving 24 hours *outside a customer service window*; 2,000 after verification or scaling; then 10,000, 100,000, unlimited. Because MyRabbi replies to user-initiated chats, the cap mainly constrains outbound templates (reminders, broadcasts). That is my reading of the definition. **MED.**
- **Phone-number cap (HIGH):** "New business portfolios are initially capped at two registered business phone numbers."
- **Display name:** "Meta reviews the display name before recipients see it" (Photon page); Meta's display-name page (updated 2026-06-16) governs the rules. Not re-read in full today. **MED.**
- **Business verification:** optional (§3.1).
- **Opt-in and templates (HIGH):** contact people only with opt-in; initiate conversations only with approved templates; automation allowed in the window with an escalation path; published privacy policy required.
- **Throughput:** 80 messages per second default.
- **The AI-provider rule (§2) governs whether public operation is allowed for MyRabbi at all.**

### 3.7 Privacy and retention obligations
- **Meta Cloud API (HIGH, "Updated: Jun 16, 2026"):** Meta "acts as a data processor/service provider on behalf of the business". "Messages have a maximum retention period of 30 days". Identifiers are deleted "within 30 days of the last status update". Cloud API "decrypts the message and forwards it to the business" (so not end-to-end encrypted to the business). "Cloud API customers must meet their own obligations under data protection laws, such as the General Data Protection Regulation (GDPR)." Servers are in Meta data centers; optional Local Storage in another designated country. Meta cites SOC 2 Type II and ISO 27001.
- **Meta Terms (HIGH):** §1.4 processor/controller terms by reference (MGPT and DPA); §2.3 "Company must promptly delete any user's information" obtained improperly; §4.1 no profiling of users from platform data (except message-thread content), no sharing of platform data with third parties except a Solution Provider; §4.2 Meta is "not HIPAA compliant"; §5.4 on termination Meta deletes data from your portfolio and offers no backup, "you are solely responsible for creating backups".
- **WhatsApp Business Messaging Policy (HIGH):** "Don't use any data obtained from us about a person you message within WhatsApp, other than the content of message threads, for any purpose other than as reasonably necessary to support messaging with that person"; published privacy policy required.
- **GDPR role:** Meta documents itself as processor and expects the business to be the controller (§1.4, Cloud API privacy page). Whether religious-study chats are "special category" data: GDPR Article 9(1) lists "religious or philosophical beliefs" (https://gdpr-info.eu/art-9-gdpr/, MED). Whether a question about a halacha reveals belief is a legal question. **[LEGAL REVIEW]**
- **Children's data:** Meta Terms for WhatsApp Business Platform, the WhatsApp Terms for WhatsApp Business Platform and the Cloud API privacy page contain **no child-specific provision** (I searched the raw text). Meta Platform Terms §11.b (via summarizer, MED): "comply with all applicable laws and regulations (including the Children's Online Privacy Protection Act". The Business Messaging Policy requires messages "gated per legal age" and bars regulated-vertical messaging to under-18s. WhatsApp's own minimum age is 13 (below). So MyRabbi has to decide how to handle users aged 13 to 17 and under. **[LEGAL REVIEW]**
- **Photon (HIGH):** ToS §5.3: communications "may not be encrypted end-to-end at every stage, may be accessible to the applicable Third-Party Provider". Privacy policy "Data Retention": data kept "for as long as your account is active"; "delete or anonymize your personal data within 30 days" of account deletion; **it says nothing about the retention period of end-user message content**. **UNVERIFIED.**
- **Agent Platform (HIGH):** "the Agent Provider receives, processes, and stores your messages in an unencrypted form"; the user's rights requests go to the provider.

### 3.8 Minimum age of the account holder
| Rule | Value | Source | Confidence |
|---|---|---|---|
| WhatsApp consumer ToS | "You must be at least 13 years old to register for and use our Services on your own (or such greater age required in your country or territory)." (Effective 2021-01-04 as served. EEA and UK variants exist at `/legal/terms-of-service-eea` and `-uk`; I did not read their age text.) | https://www.whatsapp.com/legal/terms-of-service | HIGH (global version) |
| Facebook ToS §3.1 | 13 | https://www.facebook.com/terms (effective 2025-01-01) | MED |
| Meta business account holder | **Not stated** in Meta Terms for WhatsApp Business Platform, the WhatsApp Terms for WhatsApp Business Platform, or Meta Commercial Terms (summarizer: "doesn't state a minimum age"). Legal capacity to contract is a matter of local law. | | HIGH (absence in raw WABP terms); MED for Commercial Terms |
| WhatsApp Agent Platform users | 13+ "or a greater age required by law in your country" | https://www.whatsapp.com/legal/third-party-agents-terms | HIGH |
| Photon | Privacy Policy: "The Service is not directed to individuals under the age of 18." ToS has no age clause I could find. | https://photon.codes/privacy-policy (2026-09-25) | HIGH (policy), ToS UNVERIFIED |
The founder's own age is not recorded anywhere I read, and I did not assume it.

---

## 4. Task 4: Photon

### 4.1 Personal WhatsApp: current status
- **https://photon.codes/docs/beta/messaging/whatsapp** (raw, fetched 2026-12-13): "**Not yet released.** As of October 22, 2026, personal WhatsApp is in internal testing. We expect to release it in the coming weeks, but timing may change. Do not depend on this channel for a production integration yet." Unchanged since P0. **HIGH.**
- **https://photon.codes/docs/beta/messaging/index.md**: "Coming soon. Personal WhatsApp is in internal testing and is not yet released." **HIGH.**
- **Contrary item:** weekly update 2026-11-27 (https://photon.codes/weekly-update/november-27-2026): "We're starting to roll out WhatsApp Personal on Photon 2.0 for all Free and Pro users... Your AI agents have their own WhatsApp number... The rollout is starting now on Photon 2.0." The updates of 2026-12-04 and 2026-12-11 do not mention WhatsApp Personal again. **HIGH** that the statements conflict. **Status changed since Phase 0? UNVERIFIED**: the docs page did not change, but the weekly update says rollout began. Treat as early access at best.
- **How it connects:** not documented. The shared-line API (https://photon.codes/docs/beta/api-client/sdk/projects/platforms/create-whatsapp-shared-line-assignment.md) "Maps an end user's phone number onto one of the project's pooled shared WhatsApp lines, consuming a seat... The assigned number is allocated by the server." Nothing says whether Photon uses Meta's Business Platform, WhatsApp's agent platform, or another method. **UNVERIFIED.**
- **Plans (HIGH):** Free $0 base, 25 shared WhatsApp assignments; Pro $25/month, 100; Business $250/month minimum, dedicated lines $250 per line per month.

### 4.2 Card requirement
- **WhatsApp Business via Photon:** a card on file is required (quoted in §3.3). **HIGH.**
- **Free plan generally:** "Add a payment method before you buy resources or turn on paid features." **HIGH.**
- **Personal WhatsApp:** not stated. **UNVERIFIED.**

### 4.3 Retention
Photon's docs say "Every message someone sends your agent is stored in your project" (P0 quote, receive-messages page). The Privacy Policy covers account, payment, usage and log data; deletion or anonymization "within 30 days" of account deletion; no stated retention for end-user message content. ToS §12.3 gives 30 days after termination to export data. **UNVERIFIED** for message-content retention.

### 4.4 Age requirement
Privacy Policy: not directed to individuals under 18 (see §3.8). No age clause found in ToS (https://photon.codes/terms-of-services).

### 4.5 Photon terms points that matter for MyRabbi (HIGH; read raw today)
- **§3.4 Restrictions, last sentences:** "Customer must not use any of the Services with Prohibited Data or for High Risk Activities." **"Prohibited Data" includes "special categories of data enumerated in European Union Regulation 2016/679, Article 9(1)"**. Article 9(1) includes religious beliefs. Photon "has no liability for Prohibited Data". If any user message reveals religious belief, the plain wording is problematic. **[LEGAL REVIEW]** and a direct question for Photon.
- **§3.4(c):** the customer must not "use any of the Services on behalf of, or to provide any product or service to, third parties" (while "End Users" are recognised throughout and §3.6 covers them). Ask Photon how this applies to a public service.
- **§3.4(l):** "evade or circumvent any safeguard... or attempt to route around any carrier or platform block". Relevant to anyone tempted to work around the 25-assignment cap. **Not to be done.**
- **§18 Trials and Betas:** free or beta use "is permitted only for Customer's internal evaluation". Public production use on a Free beta plan is doubtful.
- **§3.6 and §6:** the customer is solely responsible for consents, opt-ins, AI disclosure and compliance with "Platform Terms".
- Contacts: support@photon.codes (plans page), it@photon.codes (privacy policy). Photon is "Something Great Inc.", Dover DE address in §21.5.

---

## 5. Summary table: options after Phase 1 (proposed; pending approval)

| Option | Cost now | Card | Entity | Public use | Key blocker |
|---|---|---|---|---|---|
| Meta test number | $0 | No | Portfolio only | Dev only | Recipient cap uncertain |
| Meta production number | $0 within 1,000 service messages per number per month; then $0.0053 (IL) or $0.0034 (US) | Needed after free tier (and contractually, §3.5) | Not required by any page found; business-use framing | Yes mechanically | **§4.7 classification; business-use framing** |
| Photon WhatsApp Business | $0 plan + $2/month number + Meta charges | Yes | Same as Meta | Same as Meta | Same §4.7 problem plus Photon beta and Prohibited Data terms |
| Photon personal WhatsApp | $0 Free (25 assignments) | UNVERIFIED | No | Not yet | Not released per docs; mechanism unknown |
| WhatsApp Agent Platform | $0 | No | No | 1 user per agent | Creator-only in manual v1; limited countries |

Proposed next step: the founder reviews and decides whether to send the two draft inquiries. No other action is implied.

---

## 6. Open questions for the founder or counsel

1. Will the founder personally send `META_INQUIRY_DRAFT.md` and `PHOTON_INQUIRY_DRAFT.md` (each is DRAFT, NOT SENT)? From which account and email address?
2. Which countries will users be in? This changes the AI-provider outcome (EEA, Brazil, Türkiye differ), prices (US/Canada vs Israel), and Agent Platform availability.
3. How exactly does MyRabbi use AI models (own, third-party API, fine-tuned)? The §4.7 analysis depends on it.
4. Is a free, individual-run service "business or commercial use" under the WhatsApp Terms for WhatsApp Business Platform? **[LEGAL REVIEW]**
5. Are users' Torah questions Article 9(1) "religious beliefs" data for GDPR and for Photon's "Prohibited Data"? **[LEGAL REVIEW]**
6. How will users under 18 be handled (WhatsApp minimum 13; Photon account holders 18)? **[LEGAL REVIEW]**
7. Is a card acceptable? Meta's terms contemplate a funding instrument or credit line for any real production use.
8. If MyRabbi ever charges users inside WhatsApp, Meta's policy lists "digital subscriptions" as a prohibited commerce category (P0 §4.4). **[LEGAL REVIEW]**

---

## 7. Things I could not verify

- Whether Meta classifies MyRabbi as an "AI Provider". No official examples of specialized services were found.
- Whether an individual without a registered business can create a portfolio, complete display-name review, and register a real number. I did not run any signup flow (it would create accounts).
- Whether Meta requires a payment method at registration of a real number; any guaranteed hard spend cap for non-invoiced accounts; the content and values of "spend limits" mentioned on the billing page.
- Meta business verification document requirements for a sole proprietor or unregistered individual (help pages return titles only).
- Whether an ILS billing currency or rate card exists for Israel.
- The recipient cap on an ordinary developer's Cloud API test number.
- Photon personal WhatsApp: whether released, how it connects, whether Meta authorizes it, card requirement, message-content retention, and whether the Free plan counts as a "Trial/Beta" under §18. Photon's SOC 2, HIPAA and "Meta Business Technology Provider" claims.
- Meta Platform Terms (developers) age and children's clauses read only via a summarizer. Facebook ToS age read via summarizer.
- The EEA and UK variants of WhatsApp's consumer terms (age text), and the WhatsApp Business Messaging Policy text on children beyond the age-gating lines.
- Meta's actual enforcement actions after 2026-12-14 (secondary sources only; MediaPost returned 403 in Phase 0). The Wayback Machine could not be accessed (proxy 403), so historical versions of §4.7 were not compared; the current text was read directly.
- Support-channel submission flows: I verified only that the URLs respond (HTTP 200). I did not log in or test any form.

---

## 8. Sources consulted (all retrieved 2026-12-13)

**Meta / WhatsApp official (raw unless noted)**
- https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing (+ XLSX rate cards linked there: USD list rates effective 2026-10-01; USD rates effective 2027-01-01)
- https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers
- https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/prepaid-billing
- https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started
- https://developers.facebook.com/docs/whatsapp/cloud-api/get-started/
- https://developers.facebook.com/documentation/business-messaging/whatsapp/about-the-platform
- https://developers.facebook.com/documentation/business-messaging/whatsapp/messaging-limits
- https://developers.facebook.com/documentation/business-messaging/whatsapp/business-phone-numbers/phone-numbers
- https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/sandbox
- https://developers.facebook.com/documentation/business-messaging/whatsapp/changelog/
- https://developers.facebook.com/documentation/business-messaging/whatsapp/data-privacy-and-security
- https://developers.facebook.com/documentation/business-messaging/whatsapp/support
- https://m.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform (static copy of https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform; redirect target of https://www.whatsapp.com/legal/business-solution-terms/)
- https://www.whatsapp.com/legal/WhatsApp-Terms-for-WhatsApp-Business-Platform
- https://whatsappbusiness.com/policy/ (redirect from https://www.whatsapp.com/legal/business-policy)
- https://www.whatsapp.com/legal/terms-of-service
- https://www.whatsapp.com/legal/third-party-agents-terms
- https://www.whatsapp.com/developer/WhatsApp-Agent-Platform-Developer-Manual.pdf
- Via summarizer (MED): https://www.facebook.com/legal/commercial_terms, https://www.facebook.com/terms, https://developers.facebook.com/terms/, https://faq.whatsapp.com/1050934623978152, https://www.whatsapp.com/legal/business-terms, https://www.facebook.com/business/help/497330474385146 (title only)

**Regulator**
- https://ec.europa.eu/commission/presscorner/detail/en/ip_26_1276 (PDF text read: https://ec.europa.eu/commission/presscorner/api/files/document/print/en/ip_26_1276/IP_26_1276_EN.pdf)
- https://gdpr-info.eu/art-9-gdpr/ (MED, for the Article 9(1) wording)

**Photon (raw)**
- https://photon.codes/docs/beta/messaging/whatsapp, .../messaging/index.md, .../messaging/whatsapp-business.md
- https://photon.codes/docs/beta/get-started/whatsapp-business
- https://photon.codes/docs/beta/plans-and-billing/plans and .../billing
- https://photon.codes/docs/beta/api-client/sdk/projects/platforms/create-whatsapp-shared-line-assignment.md
- https://photon.codes/docs/beta/llms.txt
- https://photon.codes/terms-of-services, https://photon.codes/privacy-policy (last updated 2026-09-25)
- https://photon.codes/weekly-update/november-27-2026, .../december-4-2026, .../december-11-2026

**Secondary (LOW to MED)**
- https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform/ (read in Phase 0)
- https://deniz.in/meta-begins-removing-third-party-ai-agents-from-the-whatsapp-business-api (via summarizer)
- Web-search summaries on AI-provider policy and on business verification (not relied on for any HIGH claim)
