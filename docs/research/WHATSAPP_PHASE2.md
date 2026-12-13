# MyRabbi WhatsApp research, Phase 2: every legitimate route tested against the full requirement list

**Status:** research report. Every recommendation is **proposed, pending founder/architect approval**. Nothing here is IMPLEMENTED or TESTED.
**Retrieved:** 2026-12-13 (every source below was fetched on this date).
**Not legal advice.** Items marked **[LEGAL REVIEW]** need a lawyer or a written answer from the platform owner.
**Method:** read-only public GET requests, web search and page fetches. No account was created, no form or ticket was submitted, no card was entered, nothing was sent to anyone. The two inquiry files (`docs/inquiries/META_INQUIRY_DRAFT_V2.md`, `PHOTON_INQUIRY_DRAFT_V2.md`) are drafts only.
**Predecessors:** `WHATSAPP_RESEARCH.md` (P0) and `WHATSAPP_PHASE1.md` (P1). Facts established there are cited by section, not re-argued. Where I re-checked a P1 fact today and it still holds, I say so.

Confidence labels: **HIGH** = read in an official primary source today (raw page or raw file). **MED** = official source read through a summarising fetch tool, or consistent secondary sources. **LOW** = inferred or secondary only. **UNVERIFIED** = could not confirm; the reason is given. Text in quotation marks is verbatim from the named page unless I say "via summarizer".

Scope rule: only official, permitted channels are considered. I do not recommend, and did not research how to use, unofficial libraries, QR-code session automation, number-sharing workarounds, or misdescribing the service to anyone. CLAUDE.md makes WhatsApp the only production channel, so non-WhatsApp channels are out of scope.

---

## 0. Executive summary

**Is there a route that satisfies ALL of: one public number; many independent users; no LLC/EIN; no monthly payments; no message charges within permitted usage; eligible account holder (individual, non-profit or educational project); handling of religious-belief data; and authorised AI functionality?**

**Answer: No route is verified to satisfy the whole list. Several satisfy parts; at least three requirements are UNVERIFIED for the most plausible route and can only be settled by written answers from Meta.**

What the evidence shows (details in sections 2 to 5):

1. **The only route with a public number, many users and a free allowance is the official WhatsApp Business Platform (Cloud API), direct or through a partner.** It gives 1,000 free service messages per number per month (P1 s1, re-checked), then $0.0053 (Israel) or $0.0034 (US/Canada) per delivered message (P1 s1.2). That is "no message charges within permitted usage" only inside the free tier, and Meta's pages say delivery stops after the tier unless a payment method exists.
2. **The AI rule is the largest unknown and I found nothing new that resolves it.** I re-read Meta Terms 4.7 today; it is unchanged since P1 (Last Modified September 23, 2026). The test is "primary (rather than incidental or ancillary) functionality", decided "in its sole discretion". Meta has published no examples of permitted domain-specific AI services. One narrow, explicit carve-out exists: AI Providers may send service messages to users in the EEA markets, Italy, Brazil and Turkiye (no charge for the EEA, Italy and Turkiye). **Israel and the US are not listed.** NEW: this makes the user country the deciding fact, and the EEA carve-out is the only place Meta itself writes "permitted".
3. **Meta's own AI products do not fit.** Meta Business Agent (WhatsApp Business Platform) is paid (about 4 to 5 US cents per message, card required to serve everyone), needs a Platform account that "Meets business trust and verification requirements", and runs Meta's agent, not MyRabbi's verified-answer pipeline. Business AI inside the WhatsApp Business **app** is Meta-hosted, limited to "select markets", and Meta says paid subscriptions are coming. Neither lets MyRabbi keep enforcement outside the model.
4. **The WhatsApp Business app and wa.me links are legitimate but are not an AI route.** The Business App Terms bar using "any applications that interact with our Business App Services without our prior written consent". The only Meta-sanctioned way to attach software to a Business app number is Coexistence, which only a Solution Partner or Tech Provider can onboard.
5. **Channels, Communities and Groups cannot host a Q&A bot.** Channels are "one-way broadcasting". The official Groups API is capped at 8 participants and needs an Official Business Account.
6. **Photon personal WhatsApp: no change in the docs** (still "Not yet released", Oct 22 text); the Nov 27 weekly update still contradicts it. How it connects, and whether Meta authorises it, is still undocumented. I do not recommend relying on it.
7. **Account-holder eligibility is a separate unresolved blocker for every business route.** Meta's WhatsApp Business Platform and Business App terms are framed "solely for your business or commercial use" and "not for personal use". Whether a free, individual-run, educational service counts is unanswered. NEW: Meta pays attention to this wording in two separate agreements.
8. **Religious-belief data:** GDPR Article 9(1) lists "religious or philosophical beliefs" (P1). NEW: Israeli law after Amendment 13 (in force 2025-08-14) appears to list "religious beliefs" among "Especially Sensitive Data" (MED, via summarizer of a law-firm guide; primary statute text UNVERIFIED). Photon's terms bar Article 9(1) data outright. Meta's Cloud API documents itself as processor with 30-day message retention (P1 s3.7).

**Recommended next step (proposed):** a single written inquiry to Meta (draft V2) to settle three gating questions (AI classification, individual or non-profit eligibility, payment method and zero-spend). Everything else waits on those answers. Photon is a second-priority inquiry because its terms add blockers on top of Meta's.

---

## 1. What changed or was newly found since Phase 1

| # | Finding | Confidence |
|---|---|---|
| 1 | Meta Terms 4.7 re-read raw; unchanged. "Last Modified: September 23, 2026". | HIGH |
| 2 | Meta Business Agent Platform docs exist and define a Meta-hosted AI agent for WhatsApp Business Platform numbers: paid, card required for everyone-audience, verification and country gating, vertical exclusions (Finance, Government, Health, Alcohol, Gambling, OTC drugs, matrimony; religion not listed). | HIGH |
| 3 | The pricing page now has two non-template categories since 2026-07-01: "Service" (human or third-party AI) and "Meta Business Agent". Third-party AI-powered replies are described as service messages. | HIGH |
| 4 | Business App Terms (effective 2026-09-23): business-only use, 18+, and a prohibition on "applications that interact with" the Business app without written consent. | HIGH |
| 5 | Coexistence is only available through a Solution Partner or Tech Provider; broadcast lists are disabled; fixed 20 mps throughput; Cloud API pricing applies. | HIGH |
| 6 | Tech Provider status requires business verification and App Review, so the individual cannot "become a partner" to self-serve Coexistence. | HIGH |
| 7 | Groups API: 8 participants, Official Business Account only, not available for Business app numbers. | HIGH |
| 8 | Kapso (a third-party platform) advertises a $0 plan, "Meta fees at cost, no markup", a prepaid-credit billing mode that can start at zero balance and pauses potentially paid sends when credits run out, minimum age 16. This is the only structural spend-stop mechanism I found anywhere (vendor claim, not Meta's). | MED (vendor docs, raw) |
| 9 | Twilio: Sandbox is testing only; production needs an upgraded account and, for a new or unverified portfolio, Meta business verification. | MED (via summarizer) |
| 10 | Photon: docs unchanged; llms.txt shows dedicated-line provisioning returning `ENTERPRISE_PLAN_REQUIRED` and Photon describing itself as an "official Meta Business Technology Provider". | HIGH (text), claim UNVERIFIED |
| 11 | Israel Amendment 13 effective 2025-08-14; "religious beliefs" listed among Especially Sensitive Data; DPO and notification triggers tied to scale. | MED |
| 12 | Meta announced Business Agent (WhatsApp Business app and Platform) on 2026-06-03: "getting started is free. In the coming months, businesses will access the agent through paid subscription offerings". | HIGH (newsroom text) |

---

## 2. Route matrix

Columns: **Elig** = who may hold the account; **Cost**; **Cap** = user/number cap; **AI?** = is an AI-driven bot permitted; **Data** = personal and religion-data implications; **Conf** = overall confidence in the cell contents.

| # | Route | Elig | Cost | Cap | AI permitted? | Data / religion | Main risks | Conf |
|---|---|---|---|---|---|---|---|---|
| R1 | **Meta Cloud API, direct, own portfolio** (test number) | Meta developer + portfolio; no entity requirement stated | $0, "don't require a payment method... to send template messages" | Dev only; recipient cap on ordinary test number UNVERIFIED | Not a production AI route | Meta = processor | Testing only | HIGH / cap LOW |
| R2 | **Meta Cloud API, direct, production number** | Business portfolio; verification optional; "solely for your business or commercial use" framing; individual/non-profit eligibility UNVERIFIED | $0 for 1,000 service msgs per number per month; then $0.0053 (IL) / $0.0034 (US,CA); payment method needed after free tier (pricing page) and per Terms 3.5 | Tier 250 unique recipients per day outside the service window; 2 numbers (P1 s3.6); replies inside the 24-hour window do not count against that tier (P1 s3.6 reading, MED) | **UNVERIFIED**: Terms 4.7 "AI Providers", Meta's sole discretion | Meta processor; 30-day retention; GDPR Art. 9 and Israeli law on the operator | 4.7 classification; business-use framing; card; suspension at will | HIGH text / UNVERIFIED outcome |
| R2e | R2 with users in **EEA, Italy, Turkiye** | same as R2 | Service messages to those markets from AI Providers: no charge (EEA and Italy since 2026-05-13; Turkiye through at least 2027-04-11); Brazil charged | same | **Explicitly permitted for those markets** ("AI Providers can send service messages to users in this market") | same | Applies only to users in those markets; interplay with the individual-eligibility and card questions UNVERIFIED | HIGH text / MED application |
| R3 | **Meta Business Agent Platform** (Meta's AI on a Platform number) | Number must be on the Platform (not the Business app), verified, in an eligible country, supported vertical | Meta charges: "$2.00 USD per 1 million (M) tokens" ("approximately 4-5 cents (USD) per message"); card or credit line required for EVERYONE audience | Platform tiers | Yes, but it is Meta's agent, not MyRabbi's pipeline | Meta-hosted agent processes content; DPA terms UNVERIFIED | Fails $0; cannot keep enforcement outside the model; may block other authorised agents | HIGH |
| R4 | **Business AI / Business Agent in the WhatsApp Business app** | Business-use only; "select markets"; eligibility criteria not published | "getting started is free"; paid subscription "in the coming months" | Business app limits | Meta-hosted only; third-party AI "not documented" | Meta-hosted | Israel availability UNVERIFIED; paid later; no custom pipeline | MED |
| R5 | **WhatsApp Business app, human-operated**, plus wa.me / click-to-chat | 18+, "Company", business use only | Free | Business app limits (UNVERIFIED) | **No AI**; third-party apps barred without written consent | Operator = controller (Business App Terms) | Not an automation route | HIGH |
| R6 | **Coexistence** (Business app + Cloud API) | Needs a Solution Partner or Tech Provider to onboard; business customer | Cloud API prices for API messages; app-sent messages free | 20 mps shared; broadcast lists disabled | Same 4.7 question as R2 | Same as R2 | Partner dependency; no individual self-serve | HIGH |
| R7 | **Partner (BSP/Tech Provider) with Embedded Signup**, e.g. Kapso, Twilio, Photon WhatsApp Business | Vendor terms plus Meta's; individual eligibility UNVERIFIED per vendor; Kapso: "at least 16" | Vendor plan (Kapso Free $0, Photon Free $0 + $2/month number, Twilio: upgraded account); Meta fees "at cost" | Vendor caps (Kapso Free 2,000 msgs/month, 1 number) | Same 4.7 question (rule applies "directly or indirectly") | Sub-processor added; vendor terms may bar Art. 9 data (Photon) | Extra party; vendor lock-in; vendor ToS | MED |
| R7p | R7 with **prepaid partner credits** (Kapso) | as R7 | "connect Kapso billing with a zero balance"; paid sends pause at zero | as R7 | as R7 | as R7 | Only a vendor mechanism; settles after delivery so overshoot possible; cannot later move to card without a new WABA | LOW-MED |
| R8 | **Become a Tech Provider / Solution Partner** | "need to verify your business with Meta" and pass App Review | Free to apply; needs verified business | n/a | n/a | n/a | Not available to an unregistered individual | HIGH |
| R9 | **WhatsApp Agent Platform (3P agents)** | Any user 13+ in "limited countries" (list unpublished) | No charge ("WhatsApp currently makes the 3P Platform available at no charge") | Creator-only in manual v1; 5 agents per user | Yes, designed for AI agents | Not E2EE; provider stores unencrypted | Cannot serve the public today; roadmap unknown | HIGH (manual) |
| R10 | **Photon personal WhatsApp** | "individual" customers allowed; Photon privacy policy "not directed to individuals under the age of 18" | Free plan: 25 shared assignments | 25 (Free), 100 (Pro) | Intended for agents; Meta authorisation UNVERIFIED | Photon ToS "Prohibited Data" includes Art. 9(1) data | Not released per docs; mechanism undocumented | HIGH text / UNVERIFIED availability |
| R11 | **WhatsApp Channels** | WhatsApp users (admin); age limits UNVERIFIED | Free | Unlimited followers | Not interactive: "one-way broadcasting" | Follower data limited; no Q&A | Cannot answer questions | HIGH |
| R12 | **Groups / Communities** | Groups API: OBA only | Cloud API prices | **8 participants**; not for Business app numbers | Not a public Q&A route | n/a | Cap kills it | HIGH |
| R13 | **Non-profit service-message exemption** (an overlay on R2) | "eligible government and non-profit organizations", Meta flags eligibility; no application route found | Free beyond tier "through December 31, 2027" | n/a | Orthogonal to 4.7 | n/a | Examples are public health, crisis response, disaster relief, civic engagement; religious education not named | HIGH text / UNVERIFIED eligibility |

---

## 3. Route-by-route evidence

### R1 and R2. Meta Cloud API direct (P1 s1 to s3 apply; only deltas here)

- **4.7 re-verified raw today** from https://m.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform ("Last Modified: September 23, 2026"). Key sentence (verbatim): AI Providers "are strictly prohibited from accessing or using the WhatsApp Business Platform, whether directly or indirectly, for the purposes of providing, delivering, offering, selling, or otherwise making available such technologies when such technologies are the primary (rather than incidental or ancillary) functionality being made available for use, as determined by Meta in its sole discretion; provided, however, that such technologies may be made available to businesses in certain countries as set forth here." **HIGH.**
- **Meta describes third-party AI service messages as ordinary.** https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/non-template-messages: "Service messages – Can be powered by a person, like a customer service representative, or by a 3rd-party AI solution." and "Any non-template message that is not powered by Meta Business Agent is a service message." **HIGH.** This helps a "support-style" bot; it does not say a product-is-the-bot service is permitted.
- **Meta Business Messaging Policy** (https://whatsappbusiness.com/policy/, last updated 2026-09-23): no clause on AI or chatbots. Automation is allowed "when responding during the 24-hour window, but must also have available prompt, clear, and direct escalation paths". It also says "Don't use WhatsApp for telemedicine or to send or request any health related information, if applicable regulations prohibit distribution of such information to systems that do not meet heightened requirements..." and "Organizations must not wrongfully discriminate or suggest a preference for or against people because of a personal characteristic, included but not limited to... religion". Neither obviously bars a Torah-study service. **HIGH** (text); application **[LEGAL REVIEW]**.
- **Escalation-path requirement is real for MyRabbi:** an automated service must offer "prompt, clear, and direct escalation paths" (human transfer, email, etc.). A design question for architecture, not a blocker. **HIGH.**
- **Individual / non-profit holder:** the separate Business Platform agreement says the services are "solely for your business or commercial use" and requires use "solely for business, commercial, and authorized purposes, and not for personal use" (WhatsApp Terms for WhatsApp Business Platform, effective 2026-09-23; P1 s0.6). Meta's help article on verification returned only its title today; third-party guides and one developer-forum anecdote suggest verification expects a legal business or an official document, but I found **no Meta text about individuals or non-profits**. **UNVERIFIED.**
- **Non-profit overlay (R13).** Pricing page (raw): "Service messages remain free beyond the monthly free tier only for eligible government and non-profit organizations using the WhatsApp Business Platform. This pricing policy will be in effect through December 31, 2027." Eligibility is machine-flagged (`paid_exempt`). The page names "Community non-profit organizations, including those in public health, crisis response, disaster relief and non-partisan civic engagement". No application path or definition of "non-profit" was found. **HIGH** (text), eligibility **UNVERIFIED**. A registered non-profit is a legal entity, so this overlay is not available to an unregistered individual and would trade "no LLC/EIN" for a different legal form. Whether that is acceptable is a founder decision. **[LEGAL REVIEW]**

### R2e. The one explicit "permitted" carve-out

https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers (raw, "Updated: Oct 15, 2026"): "Effective January 15, 2026, WhatsApp's Terms of Service update 'AI Providers' are only permitted to offer general-purpose AI assistants on the WhatsApp Business Platform where Meta is legally required to permit this use case." Listed markets: Italy; Brazil (charged); Turkiye (no charge since 2026-10-15, "through at least April 11, 2027" per the changelog); and 29 European markets (no charge as of May 13, 2026). **Israel, the US, Canada and the UK are not on the list** (the list names EU/EEA member states, Iceland, Liechtenstein and Norway; I did not find the UK or Switzerland). The main pricing page adds: "Pricing updates for service messages launching October 1, 2026 do not apply to AI Providers." **HIGH.**

Implications (analysis, not a Meta statement):
- For recipients in listed EEA markets, an AI-first service is expressly allowed and has no per-message service fee (so the 1,000-message cap and the October 2026 charge do not apply there). That matches "no message charges" better than R2 for EEA users.
- The carve-out is by **recipient market** ("to a user in a market"). Whether the business must also be established in that market, and whether a domain-specific service is treated as an "AI Provider" at all in those markets, **UNVERIFIED**.
- The European Commission order (2026-06-09, P1 s2.4) is the legal origin; the merits case is ongoing, so this may change. **HIGH** (P1).
- Ask Meta: does an EEA-only launch settle the AI-classification question? (Q2c in the V2 draft.)

### R3. Meta Business Agent Platform (Meta's AI)

Sources: https://developers.facebook.com/documentation/meta-business-agent/overview.md, .../get-started, .../requirements, https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/non-template-messages (all raw), https://about.fb.com/news/2026/06/meta-business-agent/ (raw, 2026-06-03).

- **Eligibility (overview page):** the number must be "Managed through the WhatsApp Business Platform... not the consumer WhatsApp Business app", "In an eligible country", "Meets business trust and verification requirements", and "In a supported vertical — all verticals are supported except Finance, Government, Health, Alcohol, Gambling, over-the-counter drugs, and matrimony services." A religious-education vertical is not excluded by that list. **HIGH.**
- **Payment:** "Meta charges for Meta Business Agent messages. Turning your agent on for everyone — ai_audience set to EVERYONE — requires a payment method; without one, the settings call to enable the agent for everyone fails with a 400 error." Payment methods: credit line (eligible businesses) or "Credit/debit cards (Visa and Mastercard only)". **HIGH.**
- **Rate:** "One global rate of $2.00 USD per 1 million (M) tokens. One message typically consumes 20,000–25,000 tokens, which translates to approximately 4–5 cents (USD) per message." **HIGH.** That is roughly 8 to 9 times the Israeli service-message rate ($0.0053; my arithmetic) and cannot be $0.
- **Allowlist testing is free:** "an agent whose ai_audience is set to ALLOWLISTED_ONLY can be turned on and will respond to consumers on its allowlist without a payment method attached." Useful only for a small closed test, not for a public number. **HIGH.**
- **Architecture fit:** the agent answers "using your knowledge and instructions" and can call "your own APIs"; the model and its guardrails are Meta's. CLAUDE.md requires enforcement outside the model and abstain-on-doubt. A Meta-hosted agent would need to call MyRabbi's verified pipeline as a tool and still be Meta's model composing the reply. Whether that preserves "never send an unchecked answer" is an architecture question for the architect, **not researched here**. Also "an active authorized-agent integration blocks Meta Business Agent" on the same number.
- **Verdict:** Fails the cost requirement; fails the individual requirement if "business trust and verification" means a verified business; **not recommended** unless the founder drops the $0 rule.

### R4. Business AI and Business Agent in the WhatsApp Business **app**

- Meta India newsroom, May 2026 (raw): "Eligible businesses using the WhatsApp Business app can get started by going to the Tools tab and selecting 'Your Business AI'", "At this time, Indian small and medium-sized businesses must meet certain criteria to be eligible". Meta Business Agent product page (via summarizer, MED): "Available to eligible businesses in select markets, with additional markets launching soon" and requires a number "already registered in the WhatsApp Business app". Newsroom 2026-06-03 (raw): "getting started is free. In the coming months, businesses will access the agent through paid subscription offerings". Secondary reports name India, Brazil and Cambodia as live markets (LOW). **No source confirms Israel or the US.** **UNVERIFIED.**
- It is Meta's agent, "trained on your business content". I found no page saying a business may bring its own model into the Business app (the page says nothing either way).
- **Verdict:** not an authorised route for MyRabbi's own pipeline; may become paid.

### R5. WhatsApp Business app, wa.me, click-to-chat

- **Business App Terms** (https://www.whatsapp.com/legal/WhatsApp-Terms-for-WhatsApp-Business-App, effective 2026-09-23, raw): "We provide our Business App Services solely for your business or commercial use."; "will use our Business App Services solely for business, commercial, and authorized purposes, and not for personal use"; "are authorized to enter into these Business App Terms and are at least 18 years old (or the age of majority in your country of residence)"; Acceptable Use: "Company must not... use our Business App Services for personal, family, or household purposes or without applicable business licenses". **HIGH.**
- **Automation bar:** Restrictions list "(g) develop or use any applications that interact with our Business App Services without our prior written consent". So connecting an AI to a Business app number through a custom app is not permitted unless Meta consents, which Coexistence (R6) provides for partner-onboarded numbers. **HIGH** (text); I found no separate official "AI chatbot on the Business app" policy page. **Absence UNVERIFIED.**
- **wa.me:** "As long as you know this person's phone number and they have an active WhatsApp account" (https://faq.whatsapp.com/5913398998672934, via summarizer, MED). It is only a link format. It works with any WhatsApp number and carries no AI permission by itself. Cost not stated on the page.
- **Data role:** Business App Terms make the business the controller and state the product is not intended for "entities regulated by laws and regulations with heightened confidentiality requirements for personal data, such as healthcare, financial, or legal services" (HIGH).
- **Verdict:** legitimate for human-run use and for linking to the number (R2 or R6); not an AI route.

### R6. Coexistence

https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/onboarding-business-app-users (raw): "You must already be a Solution Partner or Tech Provider." The business customer needs WhatsApp Business app 2.24.17 or higher; "business phone numbers that are in use with both the WhatsApp Business app and Cloud API have a fixed throughput of 20 mps"; "Broadcast lists will be disabled"; group chats not synchronized; "messages sent by the business via the WhatsApp Business app will continue to be free, but messages sent via Cloud API will be subject to Cloud API pricing". An individual cannot onboard themself; they need a partner. Same 4.7 and business-use questions apply. **HIGH.** No AI-specific rule for coexistence numbers found in official docs (vendors describe AI use; not Meta policy). **UNVERIFIED** whether coexistence numbers are subject to any extra AI restriction.

### R7. Partner / BSP routes

- **Meta side (raw):** Embedded Signup is the partner flow. For Tech Providers "your onboarded business customers must add a payment method to their Messaging account"; Solution Partners can share a credit line. If the partner is a Solution Partner "the customer can begin using your or your partner's app for messaging immediately" (no own card); if not, the customer must attach a payment method first. **HIGH.**
- **4.7 applies "directly or indirectly".** Using a partner does not change the classification question. Notably 4.7 lets a business "retain an AI Provider as your Solution Provider" (P1).
- **Kapso** (https://kapso.com/pricing, https://docs.kapso.ai/docs/whatsapp/pricing-faq.md, .../meta-message-billing.md, https://kapso.com/terms effective 2026-09-17; raw): Free plan $0/month, 2,000 messages per month, 1 connected number, "Free pre-verified US number" (one lifetime claim; released if no production messages in 30 days), "Meta fees at cost, no markup". Billing: "You can connect Kapso billing with a zero balance and add credits later. Potentially paid sends pause when the project does not have enough credits." Caveats in the same page: service sends are allowed while balance is positive and settle after delivery; if a sync finds the balance at or below zero **and** a settled service charge exists, paid sends pause on all numbers in the WABA. Moving from Kapso credits to a Meta card requires a new WABA. Terms: "You must be at least 16 years old"; "Your Meta Business Portfolio and WhatsApp Business Account remain yours or your customer's". The terms say nothing on individuals as such and nothing on AI-provider classification. **MED** (vendor docs); I am not endorsing this vendor and have not contacted it.
- **Twilio** (via summarizer, MED): Sandbox "for testing and discovery purposes only. Don't use it in a production environment."; self sign-up needs "administrator access to your Meta Business Portfolio" and, for a new or unverified portfolio, "complete Meta business verification before you can move into production"; sandbox messages "billed at standard Twilio API for WhatsApp pricing"; the account must be upgraded. Not $0.
- **Photon WhatsApp Business** (P1 s4): card on file required; $2/month number; Meta fees extra; ToS bars Article 9(1) data. Photon says it is an "official Meta Business Technology Provider" (marketing page, https://photon.codes/platform/whatsapp; unverified claim).
- **Verdict:** the partner route is how an individual with no Platform expertise would physically get a number (and sometimes a number without an own SIM), but it adds a counterparty whose terms must also allow the use. It does not solve the 4.7 or business-use questions. R7p (prepaid credits) is the only mechanism I found that could provide a structural stop on Meta fees, and it is a vendor feature, not a Meta guarantee.

### R8. Becoming a Tech Provider or Solution Partner

https://developers.facebook.com/documentation/business-messaging/whatsapp/solution-providers/get-started-for-tech-providers (raw): "To become a tech provider you need to verify your business with Meta" and "Your business must be verified before you can start the app review process". **HIGH.** Not viable for an unregistered individual and not needed for a single own number.

### R9. WhatsApp Agent Platform (3P agents), re-checked

- Terms of Service for Use of Third Party Agents (https://www.whatsapp.com/legal/third-party-agents-terms, "Last Updated: August 25, 2026", raw): "3P Agents are built, owned, and operated by independent third-parties ('Agent Providers') — not by WhatsApp."; "WhatsApp currently makes the 3P Platform available at no charge."; "You may connect up to five (5) 3P Agents at any time"; "The communications you exchange with 3P Agents are not end-to-end encrypted... the Agent Provider receives, processes, and stores your messages in an unencrypted form". Eligibility: not under 13 "(or a greater age required by law in your country or territory)". **HIGH.**
- Developer manual v1 (2026-08-25, PDF read raw): "An agent may only message its creator" (403 for any other recipient); 12 requests per minute. WABetaInfo (secondary, LOW-MED): "testing this feature with a very limited number of users in select countries", individual chats only, no groups.
- The Agent Terms' framing (a user "chooses to connect with" an Agent Provider's agent) shows Meta contemplates provider-operated agents serving other users; the manual's creator-only rule shows that is **not enabled today**. Whether and when it will open is **UNVERIFIED**. This is the one official place where "AI agent run by an independent provider for other individuals" is anticipated, so it is the best question to ask Meta about a future route (Q6 in V2).
- **Verdict:** $0 and authorised for AI, but cannot serve independent users now. Monitor.

### R10. Photon personal WhatsApp (re-checked 2026-12-13)

- https://photon.codes/docs/beta/messaging/whatsapp (raw): "Not yet released. As of October 22, 2026, personal WhatsApp is in internal testing. We expect to release it in the coming weeks, but timing may change. Do not depend on this channel for a production integration yet." **Unchanged.**
- https://photon.codes/weekly-update/november-27-2026 (raw): "We're starting to roll out WhatsApp Personal on Photon 2.0 for all Free and Pro users... Your AI agents have their own WhatsApp number." December 4 and December 11 updates do not mention it again; December 12 and 13 pages do not exist (404). **Conflict unresolved.**
- No page explains how a "personal WhatsApp number" for an agent connects to WhatsApp, or whether Meta authorises it. **UNVERIFIED.** I did not research or test unofficial methods and do not recommend any workaround. If Photon cannot state in writing that this channel is a Meta-authorised integration, it should not carry a public MyRabbi service.
- Pricing page claim (https://photon.codes/pricing, raw): "Photon Cloud, which is free for personal use with up to 25 users." ToS clause 18 limits free/beta use to "internal evaluation"; clause 3.4 "Prohibited Data" includes "special categories of data enumerated in European Union Regulation 2016/679, Article 9(1)" and clause 3.4(c) bars use "on behalf of, or to provide any product or service to, third parties". **HIGH** (P1).

### R11 and R12. Channels, Communities, Groups

- Channels Guidelines (https://www.whatsapp.com/legal/channels-guidelines, last updated 2024-02-16, raw): "WhatsApp Channels is an optional, one-way broadcasting feature within WhatsApp, separate from private messaging". Channels Supplemental Terms (https://www.whatsapp.com/legal/channels-terms-of-service, raw): "Channels is a one-to-many broadcast service that allows you to view and interact with relevant and timely updates". Neither document mentions bots, AI or automated replies (**absence, MED**). Followers cannot ask private questions through a Channel. Possible use: a human-operated Channel that announces the service's number. That is human-curated broadcasting and needs no AI permission. **HIGH.**
- Groups API (raw): "The Groups API is now open to all businesses with an Official Business Account (OBA)"; "Max group participants: 8"; "Groups are not available for WhatsApp Business app phone numbers and phone numbers onboarded to Multi-solution Conversations." Consumer Communities and groups cannot host an official bot. **HIGH.** Not viable.

---

## 4. Eligibility and data summary by requirement

| Requirement | Best status among routes | Evidence |
|---|---|---|
| One public number, many users | R2 / R7 (production Cloud API). R9 and R10 fail today | HIGH |
| No LLC / EIN | No page requires one for R2; **business-use framing unresolved**; Tech Provider and Business Agent need verification | HIGH text / UNVERIFIED outcome |
| No monthly payments | Possible: R2 and R7 have no subscription; Photon Free needs a $2/month number for Business; Meta Business Agent per-message | HIGH |
| No message charges within permitted usage | Free only up to 1,000 service messages per number per month (R2); EEA, Italy and Turkiye AI-provider traffic free (R2e); non-profit overlay (R13, unverified eligibility) | HIGH |
| Payment method not required | **Not satisfiable by a documented route** beyond the free tier (R2); R7p and the Meta Business Agent allowlist are partial; whether registration needs a card is UNVERIFIED | HIGH / UNVERIFIED |
| Account-holder eligibility (individual, non-profit, educational) | **UNVERIFIED for every business route**; R9 and consumer-side routes accept individuals but cannot serve the public | HIGH text |
| Authorised AI functionality | R2e (EEA etc.) explicitly; R2 elsewhere UNVERIFIED; R3 and R4 are Meta's own AI | HIGH text |
| Religious-belief data | See below | MED |

**Religion-data implications (analysis; [LEGAL REVIEW]):**
- **GDPR Art. 9(1)** (https://gdpr-info.eu/art-9-gdpr/, MED): processing data "revealing... religious or philosophical beliefs" is prohibited unless an Art. 9(2) condition applies. Whether a halachic study question "reveals" belief is a legal question, not answered by any platform.
- **Israel:** via summarizer of DLA Piper's Israel page (https://www.dlapiperdataprotection.com/?c=IL, MED): Amendment 13 (approved 2024-08-05, effective 2025-08-14) replaced "Sensitive Data" with "Especially Sensitive Data" and lists "religious beliefs" among examples. A database holding such data on more than 100,000 data subjects triggers notification; a DPO is required where "processing Especially Sensitive Data on a Large Scale". **I did not read the statute or the Privacy Protection Authority guide**; Baker McKenzie and Library of Congress pages returned 403. Treat as MED. **[LEGAL REVIEW]**
- **Meta as processor** (P1 s3.7): "Meta acts as a data processor/service provider on behalf of the business"; "Messages have a maximum retention period of 30 days"; the operator carries GDPR duties. The Business Messaging Policy requires "a published privacy policy". **HIGH.**
- **Agent Platform and any Agent Provider:** unencrypted storage by the provider; the provider is responsible for data handling (Agent Terms). **HIGH.**
- **Photon:** ToS "Prohibited Data" clause is the strictest textual blocker found. **HIGH.**
- **Minors:** WhatsApp minimum age 13 (or higher by law); Business App Terms 18+; Photon privacy policy 18+; Kapso 16+; Photon "Prohibited Data" also lists data "subject to regulation or protection under specific Laws such as the Children's Online Privacy Protection Act". How MyRabbi treats users under 18 is unresolved (P1 s3.7). **[LEGAL REVIEW]**

---

## 5. Recommended path(s), ranked (all proposed)

| Rank | Path | Why | Cost | Gate |
|---|---|---|---|---|
| 1 | **Send the Meta inquiry (V2) through the official developer support channel, written reply, saved** | Settles AI classification, individual/non-profit eligibility, registration payment method, EEA carve-out, non-profit exemption, and Agent Platform roadmap in one document. Everything below depends on it | $0 | Founder reviews, edits, sends personally. Not sent by me |
| 2 | **Prepare technically on the Meta Cloud API test environment** (R1) without a production number | Lets the engineering team build and test the gateway at $0 with no payment method; no policy commitment | $0 | Recipient cap UNVERIFIED; do not onboard real users |
| 3 | **Production Cloud API (R2/R2e), only if Meta's written answers are favourable**; start with a closed, allowlisted launch in the user country that Meta says is clearly allowed | Only route that fits "one number, many users" | $0 within free tier; card needed beyond (per Meta) | Answers to Q1, Q2, Q4 |
| 4 | **Partner with prepaid credits (R7p)** as a cost-control variant of rank 3 | Possible structural stop on Meta fees; also may supply a number | Vendor Free plan $0; deposit may apply for extra numbers | Vendor must confirm individual eligibility and AI use in writing; Meta answers still needed |
| 5 | **Photon (V2 inquiry)** | Useful only if Photon confirms Meta authorisation of personal WhatsApp, a card-free path, no Art. 9 conflict. Likely blocked by "Prohibited Data" | $0 to ask | Written Photon answer |
| 6 | **Monitor** Agent Platform (R9), Business Agent paid tiers (R3/R4) | Not available or not $0 today | n/a | Meta roadmap |
| Not recommended | R3 (paid), R5 as AI route, R11/R12 for Q&A, anything unofficial | See sections 3 and 6 | | |

If the founder is willing to relax a rule, the cheapest clarifying option is to accept a card on file with a $0 expected spend (Meta's own pages tie delivery beyond the free tier to a payment method). That is a founder decision under the $0 budget rule, and I recommend nothing that enters payment details.

---

## 6. What is UNVERIFIED, and the exact question to ask

### 6.1 Questions for Meta (all included in `docs/inquiries/META_INQUIRY_DRAFT_V2.md`)

| Ref | UNVERIFIED item | Exact question |
|---|---|---|
| M1 | Does 4.7 reach a domain-specific religious-study AI service? | "Is a free WhatsApp service whose primary functionality is an AI assistant limited to Torah and halachic study questions, answering from cited texts and abstaining when unsure, an 'AI Provider' under section 4.7 of the Meta Terms for WhatsApp Business Platform, for users in [TARGET COUNTRIES]? If the answer turns on facts, which facts?" |
| M2 | Does the EEA / Italy / Turkiye carve-out apply to this service, and is it by recipient or by business location? | "For recipients in the markets listed on the AI Providers pricing page, may a domain-specific AI service like this operate, and does the business have to be established in that market?" |
| M3 | Can an individual or an unregistered educational project hold a Platform account? | "Does 'solely for your business or commercial use' exclude a free educational service run by an individual or by a non-profit? What account-holder types may register a production number, and which documents does verification accept for them?" |
| M4 | Is a payment method required at registration, and is there a hard $0 cap? | "Is a payment method required (a) to register a production number and (b) to keep delivering after the 1,000-message free tier? Is there any setting that guarantees spend cannot exceed $0, and what happens to delivery when the free tier is used up and no method exists?" |
| M5 | Non-profit exemption eligibility and process | "How is eligibility for the non-profit service-message exemption decided and is there an application route? Does a religious-education non-profit qualify?" |
| M6 | Agent Platform roadmap | "Will the WhatsApp Agent Platform allow an independent Agent Provider to serve users other than the agent's creator, in which countries, and with what approval?" |
| M7 | Coexistence and Business app | "Is a number used with the WhatsApp Business app and Coexistence subject to any additional AI or automation rule? Is there a policy on third-party AI chatbots on a Business app number?" |
| M8 | Data roles | "Is Meta a processor for message content that may reveal religious belief, is a DPA available to small accounts, and what retention applies?" |
| M9 | Minors | "What rules apply when users may be under 18?" |
| M10 | Account-holder age | "What is the minimum age to accept the Platform and Business App Terms?" |

### 6.2 Questions for Photon (included in `docs/inquiries/PHOTON_INQUIRY_DRAFT_V2.md`)

| Ref | UNVERIFIED item | Exact question |
|---|---|---|
| P1 | Is personal WhatsApp released? | "Your docs say 'Not yet released' (Oct 22) while the Nov 27 update says rollout 'is starting now'. Which is current for my account, and what does 'rollout' mean (early access, waitlist, countries)?" |
| P2 | Mechanism and Meta authorisation | "How does Photon's personal WhatsApp line connect to WhatsApp, and is that connection authorised by WhatsApp/Meta? Please state this in writing." |
| P3 | Card requirement | "Is a card required to create an account, claim a shared assignment, or use personal WhatsApp?" |
| P4 | Prohibited Data | "Is a user's religious belief revealed in a message 'Prohibited Data' under the ToS, and can this service use Photon at all?" |
| P5 | Beta / third-party clauses | "Do clauses 18 and 3.4(c) bar a free public service? Which plan and platform permit one?" |
| P6 | Retention | "How long is end-user message content retained, where, and can I delete it?" |
| P7 | Age | "What is the minimum age for the account holder and for end users?" |

### 6.3 Questions for any partner (BSP) the founder may consider, if the Meta answers are favourable
1. May an individual or non-profit open a production account? Which documents?
2. What does your Terms say about AI providers and Meta's section 4.7? Do you require written Meta confirmation?
3. Is there a prepaid mode that guarantees no charge beyond the balance? What happens at zero?
4. Can the number and WABA be moved to direct Meta billing later?
5. Where is message content stored, for how long, under what DPA, and does your Terms prohibit special-category data?
6. What minimum age applies?

Other UNVERIFIED items carried from P1: recipient cap of the ordinary test number; Meta's display-name requirements for an individual; whether an ILS card exists; whether a payment method is demanded at number registration; any Meta statement about enforcement after 2026-12-14; Israeli statutory text and PPA guidance on "religious beliefs" and on controller duties for a free service.

---

## 7. Honest conclusion

- **Route satisfying the whole list today: none that I can verify.** The closest is R2 (direct Cloud API) or R7p (partner with prepaid credits) used for **users in a market where Meta has expressly permitted AI Providers (EEA, Italy, Turkiye)**. For those users, AI is explicitly permitted and service messages carry no per-message fee; the remaining unverified items are the individual or non-profit holder status, payment method at registration, and the 4.7 outcome for the classification of this service outside those markets.
- **For Israel or US/Canada users**, the AI rule remains a sole-discretion call by Meta, the free allowance is 1,000 service messages per number per month, and a payment method is required to continue beyond it.
- The only fully free and fully authorised AI route (Agent Platform, R9) cannot serve independent users today.
- Photon personal WhatsApp does not meet the list on the evidence: unreleased per docs, mechanism and authorisation undocumented, and its terms bar Article 9(1) data.
- A written Meta reply is the cheapest decisive step. Until it exists, no public launch should be assumed to be permitted. **[LEGAL REVIEW]**

---

## 8. Sources consulted (all retrieved 2026-12-13)

**Meta / WhatsApp official (raw unless noted)**
- https://m.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform (static copy of https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform)
- https://www.whatsapp.com/legal/WhatsApp-Terms-for-WhatsApp-Business-App (effective 2026-09-23)
- https://whatsappbusiness.com/policy/ (Business Messaging Policy)
- https://www.whatsapp.com/legal/terms-of-service
- https://www.whatsapp.com/legal/third-party-agents-terms and https://www.whatsapp.com/developer/WhatsApp-Agent-Platform-Developer-Manual.pdf
- https://www.whatsapp.com/legal/channels-guidelines, https://www.whatsapp.com/legal/channels-terms-of-service
- https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing, .../pricing/ai-providers, .../pricing/non-template-messages
- https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/overview, .../onboarding-business-app-users
- https://developers.facebook.com/documentation/business-messaging/whatsapp/solution-providers/get-started-for-tech-providers
- https://developers.facebook.com/documentation/business-messaging/whatsapp/groups
- https://developers.facebook.com/documentation/business-messaging/whatsapp/changelog/
- https://developers.facebook.com/documentation/meta-business-agent/overview.md, .../get-started, .../requirements, .../capabilities, .../changelog/, .../reference/onboard/agent-eligibility
- https://about.fb.com/news/2026/06/meta-business-agent/ and https://about.fb.com/news/2026/05/introducing-business-ai-on-whatsapp-for-small-businesses-in-india/
- Via summarizer (MED): https://www.facebook.com/business/ai/business-ai/whatsapp, https://faq.whatsapp.com/5913398998672934 (click to chat); https://www.facebook.com/business/help/2058515294227817 returned the title only.

**Vendors**
- Photon: https://photon.codes/docs/beta/messaging/whatsapp, .../messaging/index.md, .../llms.txt, .../api-client/sdk/projects/platforms/create-whatsapp-voip-sender.md, .../provision-whatsapp-dedicated-line.md, .../create-whatsapp-shared-line-assignment.md, https://photon.codes/platform/whatsapp, https://photon.codes/pricing, https://photon.codes/terms-of-services, https://photon.codes/privacy-policy (last updated 2026-09-25), weekly updates 2026-11-27, 2026-12-04, 2026-12-11.
- Kapso: https://kapso.com/pricing, https://kapso.com/terms, https://docs.kapso.ai/docs/whatsapp/pricing-faq.md, .../meta-message-billing.md, https://docs.kapso.ai/docs/platform/phone-numbers/instant-setup.md, .../whatsapp/business-verification.md. Listed as an example only, not an endorsement.
- Twilio (via summarizer, MED): https://www.twilio.com/docs/whatsapp/self-sign-up, https://www.twilio.com/docs/whatsapp/sandbox

**Regulatory and secondary**
- https://gdpr-info.eu/art-9-gdpr/ (MED); https://www.dlapiperdataprotection.com/?c=IL (via summarizer, MED); https://wabetainfo.com/whatsapp-is-rolling-out-chats-with-third-party-agents/ (LOW-MED); web-search summaries on Business AI markets and verification (LOW, not relied on).
- Not reachable: Baker McKenzie resource hub, Library of Congress page, TechCrunch 2026-06-03 (403).
