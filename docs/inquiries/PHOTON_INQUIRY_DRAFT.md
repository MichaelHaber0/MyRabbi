# DRAFT - NOT SENT - requires founder approval

**Do not send this on anyone's behalf.** The founder must read, edit and send it personally, from the founder's own email address. Nothing here has been sent to Photon or anyone else. Every `[PLACEHOLDER]` must be filled in by the founder or deleted. No personal details have been invented.

---

## Where to send (official channels found 2026-12-13)

| Channel | Address | Source |
|---|---|---|
| Photon support email | support@photon.codes | Photon plans page ("Talk to our team" link and Enterprise paragraph): https://photon.codes/docs/beta/plans-and-billing/plans |
| Photon privacy and data requests | it@photon.codes | Photon Privacy Policy, last updated 2026-09-25: https://photon.codes/privacy-policy. Use for data-handling questions only if support asks you to. |
| Docs index (to check answers first) | https://photon.codes/docs/beta/llms.txt | |
| Terms of Service | https://photon.codes/terms-of-services | |

I verified the addresses by reading Photon's own pages; I did not test delivery. The plans page also says that customers with a shared Slack channel can message Photon there; that applies only after becoming a customer.

**Before sending:** (1) re-read the Photon pages named below to make sure nothing has changed; (2) decide whether you want counsel to review first; (3) keep a copy of what you send and of any reply; (4) do not describe MyRabbi differently from this text.

---

## Subject

Questions before I sign up: WhatsApp channels, individual accounts, data retention and age requirements (MyRabbi)

## Message

Hello,

My name is [FOUNDER NAME]. I am an individual developer in [COUNTRY OF RESIDENCE] with no registered company, LLC or EIN. I have not created a Photon account or entered payment details, and I would like to understand the terms and limits before I do. [FOUNDER: edit if untrue.]

**What I am building.** MyRabbi is a WhatsApp-based service whose primary functionality is an AI assistant. It answers Torah and halachic study questions, grounded in cited source texts. It is designed to abstain when it is unsure, and it declines unrelated requests. It is not a general-purpose assistant. It is free to users. The AI chat is the core of the product. My application logic would run on my own infrastructure; I would use Photon only to connect WhatsApp messages to it. Intended users are in [TARGET COUNTRIES], about [ESTIMATED NUMBER] in the first year. [FOUNDER: fill in or delete.]

I read these pages today: the Beta docs for WhatsApp (https://photon.codes/docs/beta/messaging/whatsapp), Connect WhatsApp Business (https://photon.codes/docs/beta/get-started/whatsapp-business), Plans (https://photon.codes/docs/beta/plans-and-billing/plans), the Terms of Service and the Privacy Policy. Please answer the following as specifically as you can.

1. **Individual without an LLC or EIN.** Can an individual with no registered company or EIN be a Photon customer and use WhatsApp Business and personal WhatsApp through Photon? The Terms say the agreement is with "the entity or individual that accepts". Are there any extra identity, tax or business-registration requirements for an individual, for either WhatsApp channel? For WhatsApp Business, can an individual complete Meta's sign-up inside Photon's flow?

2. **Eligibility as a specialized religious-research AI under Meta's AI-provider terms.** Meta's Terms for WhatsApp Business Platform (section 4.7) restrict "AI Providers" whose AI is the "primary (rather than incidental or ancillary) functionality", and Photon's Terms make the customer responsible for "Platform Terms". Does Photon have its own policy on this? Has Photon seen Meta classify a domain-specific AI service of this kind, and does Photon require or recommend written confirmation from Meta before a customer launches? I am asking Meta separately; I am asking Photon about Photon's position and experience. Does the same question apply to Photon's personal WhatsApp channel?

3. **One number serving multiple independent users.** On the Free plan, does a "shared WhatsApp assignment" mean each end user is assigned to a pooled line, and can many independent users message the same number? How do users find and start a conversation with their assigned line? What are the limits (25 on Free, 100 on Pro) and what happens to a user who is not assigned?

4. **Payment method.** Is a payment method (card) mandatory (a) to create an account, (b) to use the personal WhatsApp channel, (c) to connect WhatsApp Business (the docs say a card is required), and (d) to stay on the Free plan? If a card is not mandatory for some items, which ones?

5. **Guaranteed zero-spend controls.** Can I set a hard spending cap, or run in a mode where nothing can be charged without my confirmation? What happens when a limit is reached? Which charges can occur on the Free plan (SMS number $2 per month, SMS usage, Meta's message charges), and can each be turned off?

6. **Personal WhatsApp for testing.** Is the personal WhatsApp channel available today? Your docs page says "Not yet released ... internal testing" (as of October 22, 2026), while the November 27, 2026 weekly update says rollout "is starting now" for Free and Pro. Which statement is current? How does a personal WhatsApp account connect (for example, whether it uses a Meta-approved interface), and does Meta or WhatsApp authorize that? What risks of account restriction apply, and who bears them? Is it intended for testing only, or for serving the public?

7. **Public multi-user operation.** Is a public, multi-user service permitted on the Free or Pro plan? Section 18 of your Terms says free or beta use "is permitted only for Customer's internal evaluation". Does that apply to the Free plan or to the Beta platform, and if so, which plan and platform (Stable or Beta) is appropriate for a public service? Section 3.4(c) says a customer must not use the Services "on behalf of, or to provide any product or service to, third parties". How does that apply to a service whose users are the public?

8. **Privacy and retention.** (a) How long does Photon retain end-user message content, and can I delete it or set a retention period? The Privacy Policy covers account data but not message content. (b) Where is it stored? (c) Is Photon a processor for the message content, and is a data processing agreement available? (d) The Terms define "Prohibited Data" to include special categories of data under GDPR Article 9(1), which include religious beliefs. Users of my service may reveal religious belief in their questions. Is such content "Prohibited Data" under the Terms, and if so, can a service like mine use Photon at all? (e) Are messages end-to-end encrypted anywhere in the path to my server?

9. **Minimum account-holder age.** What is the minimum age to hold a Photon account? The Privacy Policy says the Service "is not directed to individuals under the age of 18", but I did not find a minimum age in the Terms. Is 18 the requirement? Is there a minimum age for end users who chat with an agent?

Please reply to [CONTACT: EMAIL ADDRESS]. If another team is better placed to answer any item, please say who.

Thank you,
[FOUNDER NAME]
[CONTACT]

---

## Founder notes (not part of the message; delete before sending)

- The nine questions above are the nine items you asked for: (1) individual without LLC/EIN; (2) eligibility as a specialized religious research AI under the AI-provider terms; (3) one number, multiple users; (4) payment method mandatory; (5) zero-spend controls; (6) personal WhatsApp for testing; (7) public multi-user operation; (8) privacy and retention; (9) minimum age.
- Photon cannot decide Meta's classification. Question 2 asks for Photon's position and experience only. The Meta question is in `META_INQUIRY_DRAFT.md`.
- Question 8(d) comes from Photon ToS section 3.4 and the "Prohibited Data" definition (read 2026-12-13). It may rule Photon out for this use case regardless of the answers to the other questions.
- Do not attempt to create multiple accounts to get past the Free-plan limits; Photon ToS section 3.8(g) prohibits that (as P0 recorded) and section 3.4(l) prohibits routing around limits.
- Do not include passwords, API keys, ID numbers or card details.
- Related context is in `docs/research/WHATSAPP_PHASE1.md` (sections 3 and 4).
