# DRAFT V2 - NOT SENT - requires founder approval

**Do not send this on anyone's behalf.** The sender must read, edit and send it personally from the sender's own account. Nothing here has been sent to Photon or anyone else. Every `[PLACEHOLDER]` must be completed or deleted by the sender. This file contains no personal data, no email address and no personal names; keep it that way until the sender fills in their own details.

Supersedes `PHOTON_INQUIRY_DRAFT.md` (V1 is kept unchanged). Context and sources: `docs/research/WHATSAPP_PHASE2.md` (retrieved 2026-12-13).

## What changed from V1

- Re-checked 2026-12-13: Photon's personal WhatsApp docs page is unchanged ("Not yet released... As of October 22, 2026, personal WhatsApp is in internal testing"). The 2026-11-27 weekly update still says rollout is "starting now". The December 4 and December 11 updates do not mention it. The conflict is now question 1.
- New: asks how personal WhatsApp connects and whether WhatsApp/Meta authorises that connection, in writing (question 2). I am not proposing or researching any workaround; the question is whether the channel is authorised.
- New: asks about dedicated-line plan requirements (the API returns `ENTERPRISE_PLAN_REQUIRED` for dedicated WhatsApp lines) and about Photon's "official Meta Business Technology Provider" statement.
- The nine V1 topics are kept, reordered by what decides the outcome. Section A is the gating set.

---

## Where to send (official channels; read from Photon's pages 2026-12-13)

| Channel | Where | Notes |
|---|---|---|
| Photon support | The support / "Talk to our team" contact shown on https://photon.codes/docs/beta/plans-and-billing/plans | Use the contact printed on that page when you send; I have not copied it here. |
| Privacy and data requests | The privacy contact on https://photon.codes/privacy-policy (last updated 2026-09-25) | Use only for data-handling questions, or if support asks you to. |
| Docs index | https://photon.codes/docs/beta/llms.txt | Check it before sending in case something changed. |
| Terms | https://photon.codes/terms-of-services | |

I verified Photon's pages only. I did not test any contact route or open an account.

**Before sending:** (1) re-read https://photon.codes/docs/beta/messaging/whatsapp and the latest weekly update; (2) decide whether counsel should review first; (3) keep a copy of what you send and of every reply; (4) do not describe MyRabbi differently from the text below; (5) do not include passwords, API keys, ID numbers or card details.

---

## Subject

Questions before I sign up: personal WhatsApp release status and Meta authorisation, individual accounts, special-category data, payment and age (project: MyRabbi)

## Message

Hello,

I am [SENDER IDENTITY: individual / representative of an unincorporated educational project / representative of a non-profit - choose the true one], based in [COUNTRY]. I do not currently operate a registered company [SENDER: edit if untrue]. I have not created a Photon account or entered payment details. I would like written answers before I do, so that I stay within your terms and WhatsApp's.

**What I am building.** MyRabbi is a free WhatsApp-based service whose primary functionality is an AI assistant. It answers Torah and halachic study questions, grounded in cited source texts. It declines to answer when it is not sure and refuses unrelated requests. It is not a general-purpose assistant. My application logic would run on my own infrastructure; I would use Photon only to connect WhatsApp conversations to it. Intended users are in [TARGET COUNTRIES], roughly [ESTIMATED USERS] in year one. Users may reveal their religious belief through their questions.

I read these pages today: the WhatsApp (personal) docs page, Connect WhatsApp Business, the Plans page, the Terms of Service, the Privacy Policy and the 2026-11-27, 12-04 and 12-11 weekly updates. Please answer as specifically as you can and tell me if another team should answer an item.

### A. Gating questions (please answer these first)

**A1. Release status of personal WhatsApp.** The docs page says "Not yet released. As of October 22, 2026, personal WhatsApp is in internal testing... Do not depend on this channel for a production integration yet." The November 27, 2026 weekly update says "The rollout is starting now on Photon 2.0" for Free and Pro users. Which statement is current for my account? Is access general, by waitlist, or limited to some countries? Is it intended for production or only evaluation?

**A2. How it connects, and Meta authorisation.** How does a personal WhatsApp line for an agent connect to WhatsApp? Is that connection authorised by WhatsApp/Meta (for example under a Meta programme or agreement), and can you confirm this in writing? What is the risk of account restriction, and who bears it and the loss of users' conversations if that happens? Does the same apply to the "shared line assignment" mechanism?

**A3. Special-category data.** Your Terms define "Prohibited Data" to include "special categories of data enumerated in European Union Regulation 2016/679, Article 9(1)", which includes religious belief, and clause 3.4 says the customer "must not use any of the Services with Prohibited Data". Users of my service may reveal their religious belief in their questions. Would that make such content Prohibited Data? If yes, can a service like mine use Photon at all, on any plan or channel (personal WhatsApp or WhatsApp Business)? Is there an enterprise or data-processing arrangement that allows it?

**A4. Payment method.** Is a payment method (card) required (a) to create an account, (b) to use personal WhatsApp, (c) to connect WhatsApp Business (your docs say a card is required), (d) to stay on the Free plan? Which charges can occur on Free (for example the number fee, SMS usage, Meta's message fees), and can each be switched off or capped at $0?

### B. Follow-up questions (if A is favourable)

**B1. Individual or non-profit account holders.** The Terms say the agreement is with "the entity or individual that accepts". Can an individual, an unincorporated educational project or a non-profit be a customer without a company, LLC or EIN, for both WhatsApp channels? For WhatsApp Business, can an individual complete Meta's sign-up through your flow?

**B2. Meta's AI-provider rule.** Meta Terms section 4.7 restrict "AI Providers" whose AI is the "primary (rather than incidental or ancillary) functionality", and the rule applies "directly or indirectly". Does Photon have its own position or an approval process for a domain-specific AI service? Does Photon ask customers for written confirmation from Meta? I am asking Meta separately and ask you only for Photon's position and experience. Does it apply equally to personal WhatsApp?

**B3. One number, many independent users.** On the Free plan, what does a "shared WhatsApp assignment" mean in practice? Can many independent users message the same line, how do they find and start a chat with their assigned line, and what happens to a user beyond the limit (25 on Free, 100 on Pro)? Is a dedicated line (which returns `ENTERPRISE_PLAN_REQUIRED` in the API) the only way to serve an open public audience?

**B4. Public and free use.** Clause 18 limits free or beta use to "internal evaluation", and clause 3.4(c) bars use "on behalf of, or to provide any product or service to, third parties". Do these bar a free, public service? Which plan and platform (Stable or Beta) are intended for one?

**B5. Retention, location and data role.** How long is end-user message content retained, where is it stored, can I delete it or set retention, and is Photon a processor for message content with a data processing agreement available? Is any part of the path end-to-end encrypted?

**B6. "Meta Business Technology Provider".** Your WhatsApp page says Photon is "an official Meta Business Technology Provider". Does this cover personal WhatsApp, or only WhatsApp Business through Meta's Cloud API?

**B7. Minimum age.** What is the minimum age to hold an account? The Privacy Policy says the Service is "not directed to individuals under the age of 18" and I found no minimum age in the Terms. Is 18 the requirement? Is there a minimum age for end users who chat with an agent, and how does Photon treat users under 18 given the "Prohibited Data" definition mentions children's data laws?

Please reply to [CONTACT METHOD: to be filled in by the sender].

Thank you,
[SENDER NAME / PROJECT NAME: "MyRabbi" is the project name; sender identity to be filled in by the sender]

---

## Sender's notes (not part of the message; delete before sending)

- Photon cannot decide Meta's classification. A2 and B2 only ask what Photon permits and whether the channel is authorised. The Meta question is in `META_INQUIRY_DRAFT_V2.md`.
- A3 may rule Photon out regardless of the other answers; consider sending it alone first if you want a fast yes/no.
- Do not attempt to create several accounts to get past the plan limits: Photon's terms prohibit routing around limits (clause 3.4(l)) and multiple accounts (as recorded in the earlier research).
- If Photon cannot confirm in writing that personal WhatsApp is an authorised integration, do not rely on it for a public service.
- Nothing in this draft is legal advice. [LEGAL REVIEW] A3 and B7 benefit from counsel before relying on any answer.
