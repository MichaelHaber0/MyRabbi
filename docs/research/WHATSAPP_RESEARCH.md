# MyRabbi: zero-cost WhatsApp delivery without an LLC or EIN

**Status:** research report, evidence-based. All recommendations are **proposed, pending founder/architect approval**.
**Retrieved:** 2026-12-13 (every source below was read on this date unless stated otherwise).
**Not legal advice.** Items marked **[LEGAL REVIEW]** need a human or lawyer.
**Method:** read-only research using public GET requests and web search. No accounts were created, no card was entered, and no billable service was called.

Confidence labels: **HIGH** = read directly in an official primary source today. **MED** = official source read through an automated summarizer, or a consistent secondary source. **LOW** = inferred, or secondary only. **UNVERIFIED** = could not confirm; the reason is given.

---

## 0. Executive summary (read this first)

1. **Meta's rules changed materially in 2026. Several common assumptions are now wrong:**
   - **Service messages are no longer free.** Service messages (any non-template reply sent inside the 24-hour window) were free from 2024-11-01. Since **2026-10-01** each business phone number gets **1,000 free delivered service messages per month**. After that, Meta charges per delivered message. Examples (USD, list rate): North America $0.0034, Israel $0.0053, UK $0.022. Without a payment method on file, Meta stops delivering service messages once the free tier is used up.
   - **AI providers are restricted.** The WhatsApp Business Solution Terms §4.7 (effective 2026-01-15) bar "AI Providers" from the Business Platform when AI is the "primary (rather than incidental or ancillary) functionality being made available". Meta's pricing documentation says AI providers are permitted only "where Meta is legally required to permit this use case" (currently EEA countries, Brazil and Türkiye). A secondary source (dated 2026-12-13) says removals of third-party AI agents begin **2026-12-14**.
   - **MyRabbi's classification is the central risk, and it is unresolved.** MyRabbi is a specialized Torah assistant, not a "general-purpose" assistant. But the AI chat is the product itself, not an add-on to an existing business. Whether Meta would treat that as "AI Provider ... primary functionality" is Meta's sole-discretion call. **[LEGAL REVIEW]**
2. **There is one official zero-cost AI-agent path that needs no business entity: the new WhatsApp Agent Platform (Aug 2026).** It has hard limits. An agent can message only its creator, so one MyRabbi number cannot serve many users. Each user would have to create their own "agent" in their WhatsApp app and give MyRabbi the API token. It is also available only in "limited countries", and chats are not end-to-end encrypted. See §6.
3. **Photon "personal WhatsApp" is not a safe base.** Photon's docs (read 2026-12-13) still say "Not yet released ... internal testing ... Do not depend on this channel for a production integration yet." A Photon weekly update dated 2026-11-27 says rollout "is starting now" for Free and Pro. The two statements conflict. The Free plan allows 25 shared assignments. How it connects to WhatsApp is not disclosed. That mechanism is the key terms-of-service question and is **UNVERIFIED**.
4. **Photon WhatsApp Business is not zero-cost and needs a card.** Photon requires a card on file before it registers a number. It also needs a Photon SMS number at $2/month and a Meta WhatsApp Business Account through Meta's signup. The Meta restrictions above apply unchanged, because Photon uses Meta's Cloud API.
5. **Unofficial libraries** (whatsapp-web.js, Baileys and similar) are documented here only as risks. They are not recommended.

---

## 1. Direct answers to the required questions

| # | Question | Answer | Source and confidence |
|---|---|---|---|
| 1 | Is business registration mandatory? | **Meta Cloud API:** a Meta **business portfolio** is mandatory. It is an account container, not a legal entity. Meta's terms say "you must have a business portfolio with Meta Business Suite". The app-creation flow says "Select an existing business portfolio or create a new one". I found no requirement for an LLC or EIN to create one. **Business verification** (which needs legal-entity documents) is optional and only raises limits. Whether an individual with no registered business can create a portfolio and register a real number is **UNVERIFIED**: I did not complete the flow, and Meta's help pages for verification documents would not load. **Agent Platform:** no business needed. **Photon:** none stated beyond Meta's flow. | Meta terms (via fetch tool, MED): https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform. Get started (HIGH): https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started. About the platform (HIGH): https://developers.facebook.com/documentation/business-messaging/whatsapp/about-the-platform |
| 2 | Is a payment card mandatory? | **Test environment:** no. Meta says test accounts "don't require a payment method on file in order to send template messages". **Real number, Meta direct:** Meta does not state that a card is required to *register*. But without a payment method Meta "will deliver service messages within the free tier but not deliver them after the free tier has been used". Template messages that are charged need a payment method. **Photon Business:** **yes**, "Photon registers a number only after a card is on file". **Photon Free plan:** the docs say to "Add a payment method before you buy resources or turn on paid features". Whether Photon's personal-WhatsApp channel needs a card is **UNVERIFIED**. **Agent Platform:** none. | About the platform (HIGH): https://developers.facebook.com/documentation/business-messaging/whatsapp/about-the-platform. Pricing (HIGH): https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing. Photon: https://photon.codes/docs/beta/get-started/whatsapp-business.md and https://photon.codes/docs/beta/plans-and-billing/billing.md (HIGH) |
| 3 | Can ONE number serve MULTIPLE users? | **Meta Cloud API production number:** yes, any user can message it. **Meta test number:** only up to 5 allow-listed recipients. **Photon personal/shared:** each end user is registered individually and the number is "allocated by the server". The Free plan allows 25 assignments and Pro allows 100. That is not a single public number. **Agent Platform:** **no**. "An agent may only message its creator." **Unofficial:** technically yes, but it breaches WhatsApp's terms. | Pricing/limits and sandbox (HIGH): https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/sandbox. Photon API (HIGH): https://photon.codes/docs/beta/api-reference/whatsapp-shared-line-assignments/create-whatsapp-shared-line-assignment.md. Agent manual (HIGH): https://www.whatsapp.com/developer/WhatsApp-Agent-Platform-Developer-Manual.pdf |
| 4 | Free usage limits | **Meta:** user-to-business messages are never charged. Each business phone number gets 1,000 free service messages per month (non-rollover). Messages inside a free-entry-point window (user arrived from a Click-to-WhatsApp ad) are free for up to 7 days. **Photon:** Free plan = 25 shared WhatsApp assignments. "Photon does not charge per-message usage fees for iMessage, WhatsApp, or Telegram sends." **Agent Platform:** "currently ... no charge". | Pricing (HIGH). Photon plans (HIGH): https://photon.codes/docs/beta/plans-and-billing/plans.md. Agent terms (HIGH): https://www.whatsapp.com/legal/third-party-agents-terms |
| 5 | Message charges | **Meta:** per delivered message, by category and recipient country. For service replies after the 1,000 free: North America $0.0034, Israel $0.0053, UK $0.022, Germany $0.055 (USD list rates effective 2026-10-01; changes are possible on 1 Jan, 1 Apr, 1 Jul and 1 Oct). Template categories (marketing, utility, authentication) cost more; marketing to North America is $0.025. **Photon:** no WhatsApp message fee, but Meta's charges pass through to your Meta billing. | Rate card XLSX linked from https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing, "USD list rates" (HIGH) |
| 6 | Registration costs | **Meta:** no registration fee found. You need a number you own that can receive SMS or voice and is not already on WhatsApp. **Photon Business:** SMS number $2/month ("A number costs $2 per month on every plan"). **Agent Platform:** $0. | https://developers.facebook.com/documentation/business-messaging/whatsapp/business-phone-numbers/phone-numbers (HIGH). https://photon.codes/docs/beta/get-started/sms.md (HIGH) |
| 7 | AI-provider restrictions | See §5. The restriction is real, applies to the Business Platform (including via Photon), and is decided by Meta "in its sole discretion". **[LEGAL REVIEW]** | §5 |
| 8 | Account suspension risks | **Meta:** warnings, then temporary blocks (1 or 3 days on templates; 5, 7 or 30 days on all messages), then indefinite lock, then permanent disablement. Meta may also suspend "immediately" for a breach of the terms. **Photon:** beta services can be terminated "at any time for any reason". **Unofficial:** ban risk. | https://developers.facebook.com/documentation/business-messaging/whatsapp/policy-enforcement (HIGH). Photon ToS §18 (HIGH) |
| 9 | User-privacy implications | See §7. None of the intermediary options is end-to-end encrypted to MyRabbi's own servers. Religious-learning content may be sensitive personal data. **[LEGAL REVIEW]** | §7 |
| 10 | Production eligibility | **Meta Cloud API:** yes, public and scalable, with a starting messaging limit of 250 and a 2-number cap. **Photon personal WhatsApp:** no, per Photon's own warning. **Photon Business:** the "Beta is a preview... Use Stable for production agents" warning applies. **Agent Platform:** no for public use, because each user must self-provision. | §3 and §4 |
| 11 | Personal-WhatsApp integration and what it implies for terms | See §2. WhatsApp's own terms prohibit "non-personal use" and "auto-messaging" unless authorized. Photon does not say how it connects. **[LEGAL REVIEW]** | §2 |

---

## 2. Photon "Beta Personal WhatsApp" (priority 1)

### 2.1 What Photon is
- The legal entity is **Something Great Inc.** ("Photon"). It is based in San Francisco and was founded by Daniel Tian and Ryan Zhu (https://photon.codes/about, retrieved 2026-12-13). It reports a $4.5M seed round in October 2026 (same page; TechCrunch is cited there).
- It sells "messaging and voice infrastructure for agents": one API over iMessage, SMS, WhatsApp Business, email, voice and Telegram (https://photon.codes/docs/beta/photon.md). It claims SOC 2 Type II and HIPAA compliance, listed at https://trust.inc/something-great-inc (https://photon.codes/llms.txt). I did not verify the audit reports. **UNVERIFIED.**
- **How it works (docs):** your agent logic stays in your own application. Photon delivers events by signed webhook or WebSocket, "keeps every conversation in one project", and exposes a REST API at `https://api.photon.codes/v1`. "Every message someone sends your agent is stored in your project." (https://photon.codes/docs/beta/get-started/receive-messages.md)
- **Beta caveat (verbatim on the docs pages):** "**Beta is a preview.** The Beta (2.0) platform does not have all the features of Stable yet... Use Stable for production agents, and confirm that Beta supports the features you need before you buy a plan."
- **Links:**
  - Terms of Service: https://photon.codes/terms-of-services
  - Privacy Policy (last updated 2026-09-25): https://photon.codes/privacy-policy
  - Trust centre: https://trust.inc/something-great-inc

### 2.2 Personal WhatsApp: current state
- **Docs page** (https://photon.codes/docs/beta/messaging/whatsapp.md, retrieved 2026-12-13): "**Not yet released.** As of October 22, 2026, personal WhatsApp is in internal testing. We expect to release it in the coming weeks, but timing may change. Do not depend on this channel for a production integration yet."
- **Conflicting evidence:** the Photon weekly update of 2026-11-27 says "We're starting to roll out WhatsApp Personal on Photon 2.0 for all Free and Pro users... Your AI agents have their own WhatsApp number." (https://photon.codes/weekly-update/november-27-2026.md). I could not open the linked X post (HTTP 402). The API reference already lists "WhatsApp Personal" as a send platform (https://photon.codes/docs/beta/api-reference/messages/send-a-message.md). **Conclusion: availability is unclear. Treat it as unreleased or early-access until Photon confirms.**
- **The docs do not say how a personal WhatsApp account is connected or operated.** The mechanism is **UNVERIFIED**.
- **What the docs do imply:**
  - Photon-provided iMessage numbers "are reserved for personal WhatsApp registration", which means it registers consumer WhatsApp accounts on Photon-owned numbers.
  - The shared-line API "maps an end user's phone number onto one of the project's pooled shared WhatsApp lines, consuming a seat". The user must "text the assigned line" first (`optIn.state` goes from `pending` to `received`) before the project may message them. The API says this is not a consent record.
  - Photon filters one-time passcodes on personal lines.
- **Plans and limits** (https://photon.codes/docs/beta/plans-and-billing/plans.md, HIGH):

| Plan | Base fee | Shared WhatsApp assignments |
|---|---|---|
| Free | $0 | 25 |
| Pro | $25/month | 100 |
| Business | $250/month minimum | dedicated lines at $250 per line per month |

- **Implication for scale:** 25 users on Free is a hard ceiling. This fails "can serve the public".
- **Card on Free:** the docs say "Add a payment method before you buy resources or turn on paid features". Whether personal WhatsApp requires one is **UNVERIFIED**.

### 2.3 What this implies for WhatsApp's terms **[LEGAL REVIEW]**
- WhatsApp Terms of Service (effective 2021-01-04 as served; https://www.whatsapp.com/legal/terms-of-service) say you may not use the Services in ways that "(e) involve sending illegal or impermissible communications such as bulk messaging, auto-messaging, auto-dialing, and the like; or (f) involve any non-personal use of our Services unless otherwise authorized by us." They also bar "automated" access that reverse-engineers the service, and creating accounts "through unauthorized or automated means".
- An automated consumer account run by a vendor is exactly what clause (f) addresses. **I cannot confirm whether Photon has any authorization from WhatsApp for this.** Photon's own business product is described as an "official Meta Business Technology Provider" (https://photon.codes/platform/whatsapp); that claim is Photon's marketing and was not checked against Meta's partner list. **UNVERIFIED.**
- **Risk to flag:** if personal WhatsApp is an unofficial integration, the numbers (and therefore MyRabbi's users' conversations) could be banned at any time, and Photon's terms offer no recourse (see §2.4).

### 2.4 Photon terms and privacy points relevant to MyRabbi (HIGH unless noted; https://photon.codes/terms-of-services)
- **§18 Trials and Betas:** "use is permitted only for Customer's internal evaluation during the period designated by Photon (or if not designated, 30 days)... either party may terminate Trials and Betas at any time for any reason... Photon provides no warranty, indemnity, or support... and its liability... will not exceed US$50." It is unclear whether the Free plan or the Beta platform counts as a "Trial/Beta". A public production launch on Beta would sit awkwardly with "internal evaluation only". **[LEGAL REVIEW]**
- **§3.6 / §6:** the customer is solely responsible for "Message Content", for obtaining "all consents, permissions, and opt-ins", and for compliance with "Platform Terms", including AI disclosure ("any required indication that an End User is interacting with an artificial-intelligence or automated agent").
- **§3.8(g):** you must not "create multiple accounts or otherwise act to evade the Services' limits, quotas, filters". This matters if anyone considered multiple free accounts to get past the 25-user cap.
- **§5.3 Communications Privacy:** "communications transmitted through Third-Party Providers may not be encrypted end-to-end at every stage, may be accessible to the applicable Third-Party Provider, and... Photon cannot guarantee the privacy or security of communications".
- **§5.1:** Photon may use Customer Data "only as necessary to... provide Services; derive or generate Usage Data; create... Aggregated Data". **§5.2** lets Photon use Usage and Aggregated Data to "train, fine-tune, evaluate, and improve Photon's machine-learning models". Aggregated Data is defined as de-identified.
- **§15:** the customer indemnifies Photon for claims relating to Customer Data and Message Content, and for any "carrier, aggregator, or supplier claim, demand, suspension... attributable to Customer's traffic".
- **§12.3:** after termination you have 30 days to export data.
- **§3.8(b):** the customer must not "deliver or automate critical advice in legal, health, or financial matters without supervision by a qualified professional and clear disclosure". Torah learning is not in that list, but halachic rulings may be read as "critical advice" by some users. **[LEGAL REVIEW]**
- **Privacy policy** (https://photon.codes/privacy-policy): covers account, payment, usage and log data. It says Photon does not sell personal information and that it deletes or anonymizes account data within 30 days of account deletion. It **does not state a retention period for end-user message content.** That is **UNVERIFIED** and should be asked of Photon (support@photon.codes). The policy also says data may be processed in the US with SCCs for EEA/UK transfers.

---

## 3. Official Meta WhatsApp Cloud API: test environment (priority 2)

Primary sources: https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started and https://developers.facebook.com/documentation/business-messaging/whatsapp/about-the-platform (both "Updated Dec 11, 2026", HIGH).

- **Prerequisites:** a Facebook account, developer registration, and a WhatsApp-enabled device.
- **App creation:** "Select an existing business portfolio or create a new one." A **test WhatsApp account, test Messaging account and test business phone number are created automatically.** "Test accounts and test phone numbers are useful for testing purposes, as they have relaxed messaging limits and don't require a payment method on file in order to send template messages."
- **Recipient allow-list:** "Your sandbox test phone number can only exchange messages and calls with phone numbers on its recipient list... You can add up to **5** recipient phone numbers." Each is verified by a code sent to that phone. Sending to anyone else fails with `(#131030) Recipient phone number not in allowed list`. (https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/sandbox, updated 2026-10-28.) That page describes the *calling sandbox* number; the current Get Started page does not restate the limit. An older Get Started text, seen only in a search-result snippet, also says "free messages to up to 5 recipient phone numbers". Treat 5 as **MED** for the general Cloud API test number.
- **Tokens:** the dashboard's temporary user token "expires quickly"; Meta says that "you have to keep generating a new one every few hours". A longer-lived **system-user token** is created in Business Settings (permissions `business_management`, `whatsapp_business_messaging`, `whatsapp_business_management`). Exact expiry of the temporary token (commonly cited as 24 hours) is **UNVERIFIED**: the current docs say only "quickly" and "every few hours".
- **Webhooks:** a public HTTPS webhook endpoint is needed to receive messages.
- **24-hour window:** the first message a user sends opens a 24-hour customer service window. Non-template messages can be sent only while it is open.
- **Verdict:** the test environment is free and needs no card, but it is for development only (5 recipients). It cannot serve a public audience. Use it to build and validate the integration at $0.

---

## 4. Meta Cloud API onboarding without business verification (priority 3)

### 4.1 What is possible before verification (HIGH)
Source: https://developers.facebook.com/documentation/business-messaging/whatsapp/messaging-limits (updated 2026-05-21) and https://developers.facebook.com/documentation/business-messaging/whatsapp/business-phone-numbers/phone-numbers (updated 2026-12-11).
- **Messaging limit:** "Newly created business portfolios have a messaging limit of **250**." The limit counts "unique WhatsApp user phone numbers your business can deliver messages to, **outside of a customer service window**, within a moving 24-hour period." The limit is per business portfolio and shared by all its numbers.
- **My reading, which Meta's wording supports but does not state in these words:** replies sent inside a user-opened 24-hour window do not count against that limit. MyRabbi's pattern is user-initiated, so the 250 cap mainly constrains outreach such as reminders or "daily parsha" broadcasts, which need approved templates.
- **Raising the limit:** to 2,000 by verifying the business, or by sending 2,000 delivered template messages to unique users in 30 days with high quality. After that it scales automatically (10,000, 100,000, unlimited).
- **Number cap:** "New business portfolios are initially capped at **two** registered business phone numbers" (raised to 20 on verification or at the 2,000 tier).
- **Number requirements:** the number must be "owned by you", have a country and area code (no short codes), be able to receive voice calls or SMS, and not already be in use with WhatsApp unless deleted from it first. VoIP numbers are rated "Not recommended" for SMS OTP, though voice OTP is "Standard".
- **Display name:** required at registration. It is "verified" when you "reach a higher messaging limit". Until then, expect the number to show as a plain phone number, not a branded name. Verified-name status for an unverified portfolio is **UNVERIFIED** in detail.
- **Number-reservation risk:** registering a number on the Cloud API takes it off the consumer WhatsApp app. "Numbers already in use with WhatsApp cannot be registered unless they are deleted first."

### 4.2 Business verification: what needs a legal entity
- Verification is optional and not needed to start. The terms say to use the platform you need "a business portfolio", which is a Meta account container.
- Documents required for verification are **UNVERIFIED** from Meta directly (the help page content would not load). Secondary guides suggest sole proprietors can sometimes verify with government-issued documents showing a legal name and address, but these come from consultants with a commercial interest. Do not rely on them. **[LEGAL REVIEW]**
- Meta's terms §1.2: if you sign "on behalf of a company or other legal entity", you warrant you have authority to bind it. For an individual acting for themselves this does not apply. (Fetch-tool summary of the terms, MED.)

### 4.3 Pricing model (verified today; https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing, updated 2026-12-11)
- "Effective July 1, 2025 – Meta charges on a **per-message** basis... only for messages from businesses to users. Meta does **not** charge for messages from users to businesses." Businesses "are only charged when a message is **delivered**."
- **Five categories:** marketing, utility, authentication, service, and Meta Business Agent. **Service** is defined as "Any non-template message **not** powered by the Meta Business Agent Platform. These can be powered by a 3rd-party AI solution or people."
- **Free:** (a) messages in a free-entry-point window, up to 7 days after a user arrives via a Click-to-WhatsApp ad on the mobile app; (b) "For the first 1,000 service messages each month – For each business phone number... Meta only charges as of the 1,001st service message." Unused free tier does not roll over.
- **Payment method:** "If businesses do not have a payment method for their Messaging account(s), Meta will deliver service messages within the free tier but **not** deliver them after the free tier has been used."
- **Timeline (Meta's page):** service conversations free from 2024-11-01; per-message pricing from 2025-07-01; service messages charged beyond the free tier from **2026-10-01**. Pricing can change only on 1 Jan, 1 Apr, 1 Jul and 1 Oct. A change effective 2027-01-01 is announced for some rates.
- **Non-profit exemption:** service messages "remain free beyond the monthly free tier only for eligible government and non-profit organizations", through 2027-12-31. The eligible examples listed are government bodies and "community non-profit organizations, including those in public health, crisis response, disaster relief and non-partisan civic engagement". Eligibility is determined by Meta. A Torah-learning project is not obviously in those categories, and MyRabbi has no non-profit entity. **UNVERIFIED** whether it could ever qualify.
- **Meta Business Agent:** Meta's own AI-agent product, charged at "$2.00 USD per 1 million tokens" (about 4 to 5 cents per message). It is not usable for a custom Torah engine, but it shows that Meta prices AI service replies separately.
- **Rough cost (illustration, not a quote):** at 1,000 free service messages per number per month, a pilot with a few dozen active users stays at $0. At North America's $0.0034 per message, 10,000 outbound replies in a month cost about $30.60 after the free tier ($0.0034 × 9,000). Each answer that is split into multiple messages counts as multiple messages.

### 4.4 Other operating rules (HIGH)
- **24-hour window and templates:** non-template replies only inside the window. To start a conversation or re-engage after 24 hours you must use an approved **template** (https://www.whatsapp.com/legal/business-policy, section 2).
- **Opt-in:** "You may only contact people on WhatsApp if... you have received opt-in permission from the recipient confirming that they wish to receive subsequent messages" (https://www.whatsapp.com/legal/business-policy, last updated 2026-09-23). Opt-in must "clearly state the business's name" (https://developers.facebook.com/documentation/business-messaging/whatsapp/getting-opt-in).
- **Automation needs a human path:** "You may use automation when responding during the 24-hour window, but must also have available prompt, clear, and direct escalation paths" (human transfer, phone, email, web support or a support form). A published privacy policy is also required ("including maintaining a published privacy policy").
- **Profile:** "Maintain a WhatsApp Business profile with customer support contact information" (email, website or phone).
- **Sensitive data:** "Don't share or ask people to share... personal ID card numbers, or other sensitive identifiers"; no health data where regulations prohibit it; Meta's terms say the platform "is not HIPAA compliant" (fetch-tool summary, MED).
- **Digital goods:** Meta's violations list prohibits transacting "the sale... of digital content, digital subscriptions, or digital accounts" (https://developers.facebook.com/documentation/business-messaging/whatsapp/policy-enforcement-violations). If MyRabbi ever sells subscriptions inside WhatsApp, check this. **[LEGAL REVIEW]**
- **Data retention:** Meta "will delete any data related to the WhatsApp Business Platform from your business portfolio" at termination and offers no archiving; you keep your own copies (terms §5.4, fetch-tool summary, MED).

---

## 5. Third-party and AI-chatbot policies (priority 5)

### 5.1 The Business Solution Terms: §4.7 "AI Providers"
- **Access:** https://www.whatsapp.com/legal/business-solution-terms/ redirects to https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform ("Last Modified: September 23, 2026"). The page is rendered by JavaScript, so I could not download the full text with a plain GET. **I read it only through a page-summarizing fetch tool (MED), cross-checked with Meta's own pricing pages that quote the definition (HIGH).** A human should read §4.7 on the live page.
- **Definition, as quoted by Meta's pricing documentation** (https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers, updated 2026-10-15): "Providers and developers of artificial intelligence or machine learning technologies, such as large language models, generative artificial intelligence platforms, general-purpose artificial intelligence assistants, or similar technologies who provide certain services on WhatsApp Business Platform."
- **Prohibition (fetch-tool quotes from §4.7, MED):** AI Providers "are strictly prohibited from accessing or using the WhatsApp Business Platform, whether directly or indirectly" when such technologies are "the primary (rather than incidental or ancillary) functionality being made available for use", as determined by Meta in its sole discretion.
- **Meta's own statement of the rule** (https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers): "Effective January 15, 2026, WhatsApp's Terms of Service update 'AI Providers' are only permitted to offer general-purpose AI assistants on the WhatsApp Business Platform where Meta is legally required to permit this use case."
- **Exempt markets** (Meta, same page): Italy, Brazil, Türkiye and most EEA countries (listed). In Brazil, AI providers are charged for service messages; in the EEA and Türkiye they are not charged from the dates listed there.
- **Data-use limit (fetch-tool summary, MED):** where an AI Provider is your Solution Provider, platform data cannot be used to train or improve AI models, except fine-tuning "for your exclusive use".
- **What Meta said publicly** (TechCrunch, 2025-10-18, https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform/, read via fetch tool, MED): the change "doesn't affect businesses that are using AI to serve customers on WhatsApp", with a travel company's support bot as the example, and the "purpose of the WhatsApp Business API is to help businesses provide customer support and send relevant updates."
- **Enforcement news (secondary, LOW to MED):** a blog dated 2026-12-13 (https://deniz.in/meta-begins-removing-third-party-ai-agents-from-the-whatsapp-business-api) says Meta begins removing third-party AI agents from the Business API on 2026-12-14, quotes Meta telling Engadget "General purpose AI assistants are not permitted to use the WhatsApp Business API", and describes the exemptions (EEA after a European Commission order, Brazil, Türkiye) and a UK CMA investigation. I could not open MediaPost's article on the same subject (HTTP 403). Treat the specifics as unconfirmed until read in an official source.

### 5.2 Would a specialized, task-specific religious-research assistant fall inside or outside? **[LEGAL REVIEW]**
This is not a legal conclusion. It is a statement of what the sources do and do not settle.
- **Points toward "outside" (permitted):** MyRabbi is not a "general-purpose assistant". It is a domain-specific (Torah research) assistant, and Meta's public examples of permitted AI are businesses using AI to serve their own customers.
- **Points toward "inside" (restricted):** the §4.7 test is whether the AI technology is "the primary (rather than incidental or ancillary) functionality being made available for use". For MyRabbi the AI chat is the whole product. It is not support for some other business. The definition also reaches "large language models, generative artificial intelligence platforms... or similar". Meta decides in its "sole discretion".
- **Conclusion:** the sources do not settle it either way. The risk is materially higher than for a customer-support bot. A written answer from Meta (a developer support ticket, or a request to a Meta partner) would be the only reliable evidence. I did not contact anyone.
- **Note on "third-party AI agents" reporting:** the same enforcement wave named "Instinct" and "Twin". These are general or autonomous agents, not Torah-specific tools, so they are not direct precedents.

### 5.3 WhatsApp Business Messaging Policy (https://www.whatsapp.com/legal/business-policy, last updated 2026-09-23, HIGH)
- No specific rule on religion or AI. It prohibits businesses that "wrongfully discriminate or suggest a preference for or against people because of... religion".
- It requires "Don't use any data obtained from us about a person you message within WhatsApp, other than the content of message threads, for any purpose other than as reasonably necessary to support messaging with that person."
- It prohibits forwarding customer chat information to other customers.

### 5.4 Terms of Service for Use of Third Party Agents (last updated 2026-08-25; https://www.whatsapp.com/legal/third-party-agents-terms, HIGH)
These are consumer-side terms for the new Agent Platform (see §6). Key clauses:
- "3P Agents are built, owned, and operated by independent third-parties ('Agent Providers') — not by WhatsApp."
- "Agent Providers are solely responsible for: (a) the content and accuracy of any outputs or responses generated by their 3P Agents; ... (d) their own compliance with applicable laws and regulations; and (e) their own data handling and privacy practices."
- "WhatsApp currently makes the 3P Platform available at no charge. If this changes in the future, any such fees will require your acceptance before they apply."
- "You may connect up to five (5) 3P Agents at any time."
- **Encryption:** "The communications you exchange with 3P Agents are not end-to-end encrypted... the Agent Provider receives, processes, and stores your messages in an unencrypted form."
- **User rights:** access, deletion and portability requests go to the Agent Provider, which "determines how that data is used and retained once received".
- **Enforcement:** "WhatsApp may also restrict or remove a 3P Agent or Agent Provider from the platform for actions that would violate WhatsApp's terms or policies."
- **Availability:** "WhatsApp does not make any promises with regard to the availability or quality of the 3P Platform"; it may "modify, suspend, or discontinue access ... at any time, with or without notice."
- **No developer-specific agreement found.** The provider-side terms for people who build agents are **UNVERIFIED**. I found only the developer manual (§6).

---

## 6. WhatsApp Agent Platform (official, consumer-side, found during research)

Not on the founder's list but directly relevant: this is Meta's official, no-charge path for AI agents that does not need a business account.

- **How it works** (WhatsApp Agent Platform Developer Manual v1, published 2026-08-25, https://www.whatsapp.com/developer/WhatsApp-Agent-Platform-Developer-Manual.pdf, HIGH):
  1. In WhatsApp: **Settings > Agents > Create an agent**; set a display name and avatar.
  2. Open the agent's chat, then **Chat info > API key**. That key is the API token.
  3. Receive by long-polling `GET https://api.whatsapp.com/agent/v1/updates`; send with `POST /agent/v1/messages`.
- **Hard limits from the manual:**
  - "An agent may only message its creator, and that account must have the agent API enabled." (error 403 text). So **one agent serves one user**.
  - Rate limits are 12 outbound messages per minute per agent.
  - Text is limited to 4096 characters.
  - Update retention is 30 days.
  - Identifiers are account-scoped and "may change".
- **Official consumer description** (https://faq.whatsapp.com/1050934623978152, read via fetch tool, MED): "Only you can chat with your agent and it can't be added to or access other chats." "This experience is currently only available in limited countries and might not be available to you yet." The country list is not published. Chats "are not considered end-to-end encrypted"; "Third-party agents use a secure service from Meta to manage chats."
- **Implication for MyRabbi (a BYO-agent model):** every user would create their own agent and hand MyRabbi the token. This is zero-cost, needs no entity, and is sanctioned by WhatsApp, but it fails as a public "message our number" product. The setup friction is high and the token is a credential (a user's key grants full control over that agent; custody and revocation need careful design). Availability is limited to certain countries. Whether a provider hosting many users' tokens is acceptable under any provider-side terms is **UNVERIFIED**. **[LEGAL REVIEW]**
- **Stability:** Version 1, one month old, with no stability guarantee in the terms. A secondary source (Spur, 2026-12-04, https://www.spurnow.com/en/blogs/whatsapp-third-party-ai-agents) describes an Android and iOS rollout; its details are not independently verified.

---

## 7. Privacy: who sees message content, retention, location, E2EE

| Path | Who can read content | Retention | Data location | E2EE |
|---|---|---|---|---|
| **Meta Cloud API** (https://developers.facebook.com/documentation/business-messaging/whatsapp/data-privacy-and-security, updated 2026-06-16, HIGH) | Meta's Cloud API decrypts messages and forwards them to the business. Meta says it acts as "data processor" and "will not automatically use WhatsApp messages to inform the ads". | "Messages have a maximum retention period of 30 days" at Meta; identifiers deleted within 30 days of the last status update. | Meta data centers; optional Cloud API "Local Storage" in another designated country. | Encrypted (Signal protocol) between the user and Cloud API; Cloud API holds the keys. **Not E2EE to the business.** |
| **Photon WhatsApp Business** | Meta (as above) **plus Photon**, which stores messages in the project ("Every message ... is stored in your project"). Photon's terms say messages "may be accessible to the applicable Third-Party Provider". | Message-retention period at Photon **UNVERIFIED** (the privacy policy covers account data only). | Photon says it "runs on infrastructure we own, including our own data center, alongside cloud providers"; the privacy policy mentions US processing. | Not E2EE to MyRabbi. |
| **Photon personal WhatsApp** | Unknown mechanism. Photon sits between the WhatsApp account and MyRabbi. | **UNVERIFIED** | **UNVERIFIED** | **UNVERIFIED.** Cannot assume. |
| **Agent Platform** | MyRabbi stores unencrypted. A Meta service routes the chat ("The Agent Provider receives, processes, and stores your messages in an unencrypted form"). | Meta keeps updates 30 days; MyRabbi decides its own retention. | MyRabbi's own server. | **Not E2EE** (WhatsApp says so explicitly). |

**Points to flag for the architect:**
- In every option MyRabbi, not WhatsApp, becomes the party responsible for the privacy of user chats ("Agent Providers are solely responsible for... their own data handling"; Meta requires "a published privacy policy").
- Religious practice and belief are widely treated as sensitive personal data (for example, a special category under GDPR). That is my observation, not from the sources above. If EU/UK users are in scope, this needs a lawyer. **[LEGAL REVIEW]**
- Users should be told clearly that these chats are **not** end-to-end encrypted, which WhatsApp's own terms require in the agent case and which is true of the Cloud API path.

---

## 8. Photon WhatsApp Business and plans (priority 4)

Sources: https://photon.codes/docs/beta/get-started/whatsapp-business.md and https://photon.codes/docs/beta/messaging/whatsapp-business.md (HIGH, retrieved 2026-12-13).

- **Prerequisites:** a Photon project; "An SMS number in your project"; "A Facebook account"; "**A card on file for your organization.** Connecting is free, but Photon registers a number only after a card is on file."; a phone with WhatsApp on a different number to send the first message.
- **Flow:** choose a Photon SMS number, sign in through Meta's window, create or connect a WhatsApp Business Account, and Meta may text a code that Photon displays. The number then registers. "Each project connects one WhatsApp Business Account." "Meta reviews the display name before recipients see it."
- **Lock-in:** "A Photon SMS number can be registered for WhatsApp Business only through Photon. You can't register it with another WhatsApp provider." A "bring your own number" option exists. Photon-provided iMessage numbers cannot be used for WhatsApp Business.
- **Billing:** "Photon does not charge for WhatsApp Business itself. It is available on every plan, including Free." But a Photon SMS number costs $2/month, and the Meta verification SMS counts as SMS usage. Meta separately bills sent messages to the payment method in Meta's Billing Hub. "Without a payment method in Billing Hub, Meta stops delivering service messages... once a number's free monthly allowance is used up."
- **Plans:** Free $0 base, Pro $25/month, Business $250/month minimum, Enterprise custom (https://photon.codes/docs/beta/plans-and-billing/plans.md). A $100 welcome credit goes to the first organization on a new account (https://photon.codes/docs/beta/plans-and-billing/invoices-and-payments.md). Whether that credit would cover the $2/month number for a time is possible but **UNVERIFIED** as a workflow; I did not test it.
- **Same Meta limits apply**, including the AI-provider rule (§5), the 250 limit, the 24-hour window and templates. Photon's terms §3.6 make the customer solely responsible for "Platform Terms".
- **Benefit:** Photon removes the need to build webhook and API plumbing, and its SDK ("Spectrum") can also run in "direct mode" with your own Meta credentials, which makes Photon optional for the Meta route (https://photon.codes/docs/spectrum-ts/providers/whatsapp-business/setup.md).
- **Caveats:** Beta is a preview; Photon is a young vendor (the founding team and seed round are described above); the card and the $2/month number mean it is not strictly $0. Whether Photon's embedded sign-up allows an individual with no registered business is **UNVERIFIED**.

---

## 9. Unofficial integrations (priority 6): limitations and risks only. **Not recommended.**

- **whatsapp-web.js** (https://github.com/pedroslopez/whatsapp-web.js, README read 2026-12-13): "This project is not affiliated, associated, authorized, endorsed by, or in any way officially connected with WhatsApp... it is not guaranteed you will not be blocked by using this method. WhatsApp does not allow bots or unofficial clients on their platform, so this shouldn't be considered totally safe."
- **Baileys** (https://github.com/WhiskeySockets/Baileys, README read 2026-12-13): the README I read contained no explicit terms-of-service disclaimer. It is a reverse-engineered WhatsApp Web client, and its maintainer recommends a paid host for production.
- **WhatsApp ToS** (https://www.whatsapp.com/legal/terms-of-service): prohibits "auto-messaging" and "non-personal use" (unless authorized), reverse engineering the service, and creating accounts "through unauthorized or automated means". Meta could ban the number or account at any time, with no appeal path comparable to the Business Platform.
- **Other consequences:** instability when the WhatsApp Web protocol changes; the consumer number is held to the personal-account rules; any user chats pass through a client that bypasses Meta's business protections; no template or opt-in framework; no recourse if the account is lost.
- **Relevance to Photon:** if Photon's personal channel is implemented this way, the same risks would apply and would be hidden behind a vendor. That mechanism is **UNVERIFIED**.

---

## 10. Comparison of options

| Option | Cost (today) | Card needed | Business entity needed | Users supported | Production-ready | ToS risk | Privacy |
|---|---|---|---|---|---|---|---|
| **A. Meta Cloud API test number** | $0 | No (test) | Business portfolio (no legal entity stated) | 5 allow-listed recipients | No (dev only) | Low (dev use) | Meta decrypts; 30-day retention |
| **B. Meta Cloud API production, unverified portfolio** | $0 within 1,000 service messages/number/month; then per message (e.g. $0.0034 N. America, $0.0053 Israel); templates cost more | Not stated for registration; **needed to keep sending after the free tier** | Business portfolio; verification (legal docs) optional | Any user; 250 business-initiated recipients/24h; 2-number cap | Yes technically | **HIGH: AI-provider §4.7 may apply to MyRabbi** [LEGAL REVIEW] | Not E2EE; Meta 30-day |
| **C. Photon WhatsApp Business (Beta)** | $0 plan + $2/month number + Meta message charges | **Yes** (Photon and Meta) | Business portfolio via Meta flow | Same as B | "Preview"; Photon says use Stable for production | Same as B, plus Photon beta terms (§18) | Meta plus Photon store unencrypted |
| **D. Photon personal WhatsApp** | $0 on Free (25 assignments) | UNVERIFIED | No | 25 (Free), 100 (Pro $25/month) | **No** (Photon: not released, do not depend) | **Unknown/high**: mechanism undisclosed; WhatsApp bars "non-personal use" | UNVERIFIED |
| **E. WhatsApp Agent Platform (BYO agent per user)** | $0 | No | No | **1 user per agent**; each user self-provisions | Not for a public number; availability "limited countries" | Low if per WhatsApp terms; provider-side terms UNVERIFIED | Not E2EE; provider stores plaintext |
| **F. Unofficial (Baileys, whatsapp-web.js)** | $0 | No | No | Technically many | No | **Very high**: ban risk | Not E2EE; outside Meta's protections |

---

## 11. Proposed recommendation (**proposed, pending founder/architect approval**)

1. **Build against the Meta Cloud API test environment now (Option A).** It is $0, needs no card, and lets the team prototype the full WhatsApp flow (webhook, 24-hour window, reply logic) with up to 5 testers. Keep the WhatsApp layer behind an adapter interface so the transport can be swapped without touching the Torah engine.
2. **Before any public launch, get a written answer on the AI-provider question** (Meta developer support, or counsel). If Meta treats MyRabbi as an "AI Provider", the Business Platform path (B and C) is closed in most countries, and the plan has to change. This is the biggest open risk. **[LEGAL REVIEW]**
3. **Evaluate Option E (Agent Platform) as a fallback pilot** for a small trusted group. It is $0, needs no business entity, and is WhatsApp-sanctioned. It cannot scale as a public number, and the country limit is unknown.
4. **Do not rely on Photon personal WhatsApp (D)** until Photon documents how it connects to WhatsApp and states its terms position. Do not use unofficial libraries (F).
5. **Treat Photon WhatsApp Business (C) as a convenience layer, not a way around any Meta rule.** It adds a card requirement and a $2/month number. The Meta route (B) can be built directly, and Photon's own SDK supports a "direct mode".
6. **Budget a card.** A $0 plan with no card is realistic only for the test environment and Option E. Any real WhatsApp Business number will eventually need a payment method, at the latest once the 1,000-message monthly free tier is exceeded.
7. **If a pilot goes ahead, design for:** explicit opt-in with the MyRabbi name, a visible AI disclosure, a human escalation path (email/web), a published privacy policy, no retention of chats beyond what is needed, and a clear "not end-to-end encrypted" notice.

---

## 12. Open questions needing human decision

1. Will the founder accept contacting Meta (developer support) to ask directly whether a task-specific Torah assistant counts as an "AI Provider"? Who sends it, and from which account?
2. Is a card acceptable for production? If not, the production options are limited to Option E (single-user) or staying within the test environment.
3. Which countries are the target users in? This affects: AI-provider exemptions (EEA, Brazil, Türkiye), per-message rates (US/Canada vs Israel vs UK), and Agent Platform availability.
4. Is the founder willing to create a Meta business portfolio personally (no legal entity), and is that acceptable to counsel? Does this create personal liability? **[LEGAL REVIEW]**
5. Should MyRabbi ever charge users inside WhatsApp? Meta's policy lists "digital subscriptions" as a prohibited commerce category. **[LEGAL REVIEW]**
6. Is Torah/halachic guidance in scope of "critical advice" terms (Photon §3.8(b))? **[LEGAL REVIEW]**
7. Data protection: do religious-learning chats trigger special-category rules for the target jurisdictions, and what retention policy applies? **[LEGAL REVIEW]**
8. Does Photon (support@photon.codes) answer: how is personal WhatsApp connected, is it authorized by Meta, what is message retention, and is a card required on Free? Who contacts them?
9. Does the project need the Meta non-profit service-message exemption? It likely does not qualify (no entity, and the listed examples are not religious education), but that is Meta's call.

---

## 13. Things I could NOT verify

- The **exact full text of Business Solution Terms §4.7** from the official page (JavaScript-rendered; read via a summarizing fetch tool plus quotes in Meta's pricing pages).
- **How Photon's personal WhatsApp connects to WhatsApp**, whether Meta/WhatsApp authorizes it, whether it needs a card, its message retention, and whether it is actually released (docs and the weekly update conflict).
- Whether an **individual with no registered business** can create a business portfolio, register a real number and finish Photon/Meta onboarding. I did not run the flows (they create accounts).
- **Meta business-verification document requirements** and sole-proprietor eligibility (Meta help page would not load).
- **Exact lifetime of the temporary Cloud API access token** (current docs say only "expires quickly... every few hours").
- Whether the **5-recipient test limit** applies identically to the general Cloud API test number (confirmed only on the calling-sandbox page; older text seen via a search snippet).
- Whether Meta will **actually enforce** against MyRabbi-type bots, and the 2026-12-14 enforcement details (secondary sources only; MediaPost returned 403).
- **Agent Platform:** the list of supported countries, provider-side terms for developers hosting many users' tokens, and whether the platform is general availability.
- **Photon claims:** SOC 2 and HIPAA reports, and "official Meta Business Technology Provider" status.
- The Meta Help Center article "How to add, remove, and manage third-party agents" (page body did not load).

---

## 14. Sources consulted (all retrieved 2026-12-13 unless noted)

**Photon**
- https://photon.codes/docs/beta/messaging/whatsapp (.md)
- https://photon.codes/docs/beta/get-started/whatsapp-business (.md)
- https://photon.codes/docs/beta/messaging/whatsapp-business.md
- https://photon.codes/docs/beta/messaging/index.md
- https://photon.codes/docs/beta/messaging/sms.md
- https://photon.codes/docs/beta/get-started/sms.md
- https://photon.codes/docs/beta/get-started/receive-messages.md
- https://photon.codes/docs/beta/photon.md
- https://photon.codes/docs/beta/plans-and-billing/plans (.md)
- https://photon.codes/docs/beta/plans-and-billing/billing.md
- https://photon.codes/docs/beta/plans-and-billing/invoices-and-payments.md
- https://photon.codes/docs/beta/llms.txt
- https://photon.codes/docs/beta/api-reference/messages/send-a-message.md
- https://photon.codes/docs/beta/api-reference/whatsapp-shared-line-assignments/create-whatsapp-shared-line-assignment.md
- https://photon.codes/docs/spectrum-ts/providers/whatsapp-business.md
- https://photon.codes/docs/spectrum-ts/providers/whatsapp-business/setup.md
- https://photon.codes/pricing.md
- https://photon.codes/llms.txt
- https://photon.codes/about
- https://photon.codes/platform/whatsapp
- https://photon.codes/weekly-update/november-27-2026.md
- https://photon.codes/terms-of-services
- https://photon.codes/privacy-policy

**Meta / WhatsApp official**
- https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing
- https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers
- https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started
- https://developers.facebook.com/docs/whatsapp/cloud-api/get-started/
- https://developers.facebook.com/documentation/business-messaging/whatsapp/about-the-platform
- https://developers.facebook.com/documentation/business-messaging/whatsapp/messaging-limits
- https://developers.facebook.com/documentation/business-messaging/whatsapp/business-phone-numbers/phone-numbers
- https://developers.facebook.com/documentation/business-messaging/whatsapp/display-names
- https://developers.facebook.com/documentation/business-messaging/whatsapp/getting-opt-in
- https://developers.facebook.com/documentation/business-messaging/whatsapp/access-tokens
- https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/sandbox
- https://developers.facebook.com/documentation/business-messaging/whatsapp/data-privacy-and-security
- https://developers.facebook.com/documentation/business-messaging/whatsapp/policy-enforcement
- https://developers.facebook.com/documentation/business-messaging/whatsapp/policy-enforcement-violations
- https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/prepaid-billing
- Rate card (USD, effective 2026-10-01), linked from the pricing page
- https://www.whatsapp.com/legal/business-solution-terms/ (redirects to https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform; read via summarizer)
- https://www.whatsapp.com/legal/third-party-agents-terms
- https://www.whatsapp.com/legal/business-policy
- https://www.whatsapp.com/legal/terms-of-service
- https://www.whatsapp.com/developer/WhatsApp-Agent-Platform-Developer-Manual.pdf
- https://faq.whatsapp.com/1050934623978152 (via summarizer)
- https://faq.whatsapp.com/1022679690578731 (body did not load)

**Secondary (lower confidence)**
- https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform/
- https://deniz.in/meta-begins-removing-third-party-ai-agents-from-the-whatsapp-business-api
- https://www.spurnow.com/en/blogs/whatsapp-third-party-ai-agents
- https://www.mediapost.com/publications/article/420055/meta-to-ban-third-party-ai-agents-from-whatsapp-bu.html (HTTP 403; headline only)
- https://www.facebook.com/business/help/2058515294227817 (body did not load)
- Web-search snippets on Meta business verification (consultant sites; not relied on)

**Unofficial libraries (risks only)**
- https://github.com/pedroslopez/whatsapp-web.js
- https://github.com/WhiskeySockets/Baileys
