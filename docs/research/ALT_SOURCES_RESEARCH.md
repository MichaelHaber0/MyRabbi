# MyRabbi: Alternative Sources and Sefaria Additional Conditions

Retrieved/verified: 2026-12-13 (every URL below was fetched on this date unless marked otherwise).
Companion to `SOURCE_RESEARCH.md` (Phase 0). Items already established there are not repeated; this file only adds.

**This is research, not legal advice.** `LAWYER` = needs a qualified IP lawyer. `RABBI` = needs a rabbinic decision. `FOUNDER` = product/business decision. `UNVERIFIED` = could not be confirmed (reason given).

Method and politeness record:
- Generic descriptive User-Agent, 1-3 s between requests to the same host, no crawling.
- Sefaria: Terms of Use read in full from the published Google Doc (179 extracted lines; sha256 of the extracted text `0b594acb96fb28b970298948013bf9f1ed845574033260fa07c57a20bc82b5c1`; the Doc says it is "Updated automatically every 5 minutes", so re-check before relying on any quote). About 270 HTTP Range requests (first 1.5 KB) to the public Sefaria-Export GCS bucket (Sefaria's designated bulk channel) to read per-version `license` fields, plus `books.json` (21 MB, one GET from raw.githubusercontent.com).
- Hebrew Wikisource: **2 API requests were answered HTTP 429** ("You are making too many requests to the API"). Cause per WMF docs: a client with no contact info in its User-Agent is "unidentified" and gets 10 requests/minute (see B1). I stopped using the API and read 8 normal HTML pages at 3 s spacing (all HTTP 200). No further API calls were made.
- Cloudflare challenge pages (HTTP 403) blocked `nli.org.il`, `hebrewbooks.org`, `opensiddur.org`, `otzar.org`, `github.com` HTML. **I did not try to bypass them**; those sources are marked UNVERIFIED or taken from search snippets (labelled as such).
- One page (archive.org terms, JavaScript-rendered) was read through the Firecrawl scrape tool. Its response carried an unrelated billing/upsell "hint" aimed at the user; I ignored it.
- No accounts, no API keys requested, no purchases, no messages sent.

---

## 0. Summary of net-new findings

1. **Sefaria ToS has no clause about LLM training, third-party LLM APIs, or embedding.** The only AI language (ToS section 3) is about "generated Content" from Sefaria's own service. Sefaria's own `llms.txt` addresses AI agents and tells them to use Sefaria-Export, not to scrape. Sefaria itself runs a Claude-based assistant.
2. **ToS section 15 helps resolve the "commercial" tension noted in SOURCE_RESEARCH 1.3:** "we (the Sefaria Project) and you agree not to modify the applicable terms and requirements of any free license that is employed on Sefaria when such free license is authorized by these Terms of Use." Reading: per-text CC0/CC-BY/PD grants are not overridden by the blanket commercial sentence. This is still a `LAWYER` reading.
3. **Torat Emet's own terms (read directly) say CC BY-NC-SA 2.5 (not just "CC-BY-NC")**, rights stay with each book's owner "as stated at the top of each book", and Wikisource-derived books are GFDL. Sefaria labels some Torat Emet-sourced versions `Public Domain` (e.g. "Midrash Tanchuma -- Torat Emet", "Torat Emet Freeware Shulchan Aruch"). Those labels contradict the source's own terms. Treat all Torat Emet-sourced text as NC+SA unless a lawyer clears it.
4. **Sefaria's own Hugging Face datasets carry blanket license tags that do not match per-text licenses** (`hebrew_library`, `english_library`, `links`, `database_export`: `gpl-3.0`; `Rabbinic-Hebrew-English-Pairs`: `cc-by-4.0` while its card admits William Davidson (CC-BY-NC) translations). Do not use HF license tags as evidence.
5. **Per-edition trap examples found:** Sefaria labels "Rashba on Berakhot, Gerlitz edition, published by Oraita" as Public Domain (a modern typeset edition; see B0); Mishnah Berurah (author's work expired in Israel) has no permissive typed Hebrew version because the *edition* carries `unknown`.
6. **Hebrew Wikisource covers the gaps** (Bavli, Yerushalmi, Tosefta, Mishneh Torah, Shulchan Arukh, Aruch HaShulchan OC, Mishnah Berurah index) under CC-BY-SA 4.0 + GFDL, but crowd-sourced, partly unchecked, and share-alike (`LAWYER`).
7. **Project Ben-Yehuda** has an explicit "public domain, any use" dump and a free API with a published 50 requests/minute request, but is mostly modern Hebrew literature, not halakhic corpus.
8. **No lawful source found for contemporary poskim** other than a few publisher-permitted Sefaria items (CC-BY or CC-BY-NC).

---

# TASK A. Sefaria additional conditions

## A1. What was read

| Document | URL | Retrieved | Notes |
|---|---|---|---|
| Terms of Use (Active), last updated April 15, 2026 | https://docs.google.com/document/d/e/2PACX-1vQHQfHUVMNugNyPyJRucHa9cEU9VUdFD8DAcLFAsUmBORodDmIO2YG85-m01OtF3FUlIgmaSxW_YWSc/pub (embedded at https://www.sefaria.org/terms) | 2026-12-13 | Read in full (sections 1-18). |
| llms.txt (site) | https://www.sefaria.org/llms.txt | 2026-12-13 | Full. |
| llms.txt (developers) | https://developers.sefaria.org/llms.txt | 2026-12-13 | Index of docs; no "API terms" document is listed. |
| Copyright and Data Use | https://developers.sefaria.org/docs/usage-of-our-name-and-logo.md | 2026-12-13 (page `updatedAt: 2026-11-30`) | Full. |
| Powered by Sefaria acceptance criteria | https://developers.sefaria.org/docs/powered-by-sefaria-acceptance-criteria.md | 2026-12-13 | Full. |
| The Sefaria MCPs | https://developers.sefaria.org/docs/the-sefaria-mcp.md | 2026-12-13 | Full. |
| General FAQ | https://developers.sefaria.org/docs/general-faq.md | 2026-12-13 | Reuse FAQ. |
| AI at Sefaria | https://www.sefaria.org/ai | 2026-12-13 | AI policy page. |
| "Can I reuse a text..." sheet (copy of Help Center guidance) | https://www.sefaria.org/api/sheets/228381 | 2026-12-13 | Help Center article itself is HTTP 403 (Cloudflare). |
| robots.txt | https://www.sefaria.org/robots.txt | 2026-12-13 | Only disallows `/activity/`, `/login?next=*`, `/register?next=*` for `User-agent: *`. No AI-bot directives. |
| Sefaria-Export README | https://raw.githubusercontent.com/Sefaria/Sefaria-Export/master/README.md | 2026-12-13 | Only says "See LICENSE.md" under License; no AI/commercial text. |

**No separate API terms of service exist in what is published.** The docs say "no auth required" for most endpoints (SOURCE_RESEARCH 1.2) and defer to the Terms of Use and llms.txt guidance. `UNVERIFIED` only in the sense of absence: I could not prove no unpublished API agreement exists; a free API key (settings/developer) was not created, so any click-through terms at key issuance are unread.

## A2. Condition-by-condition table

Quotes are exact. "Sec." = Terms of Use section number.

| # | Topic | Source and exact clause | What MyRabbi must do | LAWYER review |
|---|---|---|---|---|
| 1 | Commercial use (blanket) | Sec. 3: "any exploitation of the Service or its Content for any commercial use is strictly prohibited without our express, prior written consent, unless expressly stated otherwise." Sec. 3 also: "All uses of the Service, including all its content ... are permitted subject to restrictions articulated in these Terms of Use, and any relevant licenses." | Treat MyRabbi as non-commercial only while free, ad-free, donation-free. Before any monetisation (paid tier, sponsorship, ads, paid API): get Sefaria's written consent or purge to texts whose own license plainly permits commercial use. Ask developers@sefaria.org (address from llms.txt). | YES. Does a free bot run by a for-profit or by an individual count as "commercial use"? Does donation-funded operation? |
| 2 | Free licenses override? | Sec. 15: "Notwithstanding any provision to the contrary in these Terms of Use, we (the Sefaria Project) and you agree not to modify the applicable terms and requirements of any free license that is employed on Sefaria when such free license is authorized by these Terms of Use." Sec. 4: "Reuse of Content that we host is welcome ... Any reuse must comply with the underlying license(s)." | Rely on per-version PD/CC0/CC-BY, never on the "Service" generally. Keep the fail-closed license loader from SOURCE_RESEARCH 9. | YES: confirm that sec. 15 neutralises sec. 3's commercial sentence for CC0/CC-BY/PD versions. |
| 3 | NC texts | Sec. 4: "When you reuse or redistribute a text hosted by Sefaria with a CC BY-NC (non-commercial license), you agree not to use the material for commercial purposes (commercial advantage or monetary compensation)". Dev docs: "In some cases, the license on a text is designated as unknown ... developers should assume the same legal requirements as CC-BY-NC unless clarified otherwise." | Exclude NC and `unknown` from the core corpus (already in SOURCE_RESEARCH). | YES if NC is ever wanted (see also A4 on commercial LLM vendors). |
| 4 | Scraping / bulk limits | Sec. 3: "Any use of data mining, screen-scraping, robots, or similar data gathering and extraction systems, techniques, or code bases whose primary purpose is simply to crawl the Service for its Content is strictly prohibited." Sec. 3 first sentence of that paragraph expressly permits: "You may download our data directly from the Sefaria Data GitHub Repository at https://github.com/Sefaria/Sefaria-Export or by learning about our API on our developers site." Sec. 5: "Engaging in automated uses of the Service that are abusive or disruptive of the services;" "Disrupting the services by placing a burden on the Service or the networks or servers connected with the Service;" llms.txt: "Do not scrape sefaria.org or flood the API to collect texts in bulk." and "If you find yourself making more than a few dozen requests you almost certainly want Sefaria-Export instead." | Build the corpus from Sefaria-Export only. At runtime use the API only for single-ref, cached lookups, 1-2 s apart, serial. Send a descriptive User-Agent. Never crawl `www.sefaria.org` HTML. Record each fetch for audit. | Low. Optional: ask Sefaria (developers@sefaria.org, per llms.txt) whether a monthly full Export mirror plus cached single-ref API calls is within "appropriate use". |
| 5 | AI/ML/LLM use of Content (input to models, training, embeddings) | **Not addressed.** The only AI text (Sec. 3) concerns "the output generated by our Service" and "generated Content". Sec. 3: "We may use the Content (including your prompts) to provide, maintain, develop, and improve the Service". llms.txt addresses AI agents (use the Export). The AI page says Sefaria's Library Assistant is "Built upon Claude technology" and uses Sefaria data. Searched 2026-12-13 for a training policy and found none (web search; also grep of the ToS: no "train", no "embedding", no "model" in the obligation sense). | No express prohibition or permission. Rely on each text's own license. Keep a written decision record. Do NOT send MyRabbi users' questions to Sefaria's chat MCP (`https://chat.sefaria.org/mcp`), because sec. 3 says Sefaria may use prompts to improve its service (privacy). | YES: confirm "silence = permitted subject to each text's license", and share-alike/NC effect on embeddings and model outputs. |
| 6 | Redistribution / derivative datasets | Sec. 4: "Modifications or additions to material that you reuse: When modifying or making additions to text that you have obtained from Sefaria which is licensed under a CC BY-SA license, you agree to license the modified or added content under CC BY-SA 3.0 or later." Sec. 4 Reuse: "Reuse of Content that we host is welcome, though exceptions exist (1) for Content contributed under "fair use" or similar exemptions under copyright law and (2) per these Terms of Use. Any reuse must comply with the underlying license(s)." Links dataset (dev docs): CC-BY, "any purpose, including commercial use". | Do not republish the corpus as a downloadable dataset unless every row is PD/CC0/CC-BY with attribution. Keep SA text in a droppable partition. Do not re-host Sefaria "fair use" excerpt content (e.g. items Sefaria includes under fair use). | YES: SA scope for embeddings/chunks; whether mixed PD+CC-BY corpus can be redistributed; "fair use" excerpts carve-out. |
| 7 | Attribution | Sec. 4 (for CC BY / CC BY-SA hosted text): "Through hyperlink (where possible) or URL to the page or pages that you are reusing (since each page has a history page that lists all authors and editors);" or a stable alternative copy, or "a list of all known authors". Sheet 228381 (Help Center text): "Texts in the public domain do not need attribution. Texts with a CC BY license must be attributed to the publisher. While there is no legal requirement to credit Sefaria, we always appreciate being acknowledged." Its example: "Text from The William Davidson digital edition of the Koren Noé Talmud, with commentary by Rabbi Adin Even-Israel Steinsaltz License: CC-BY-NC (it should include the link to the license)". llms.txt: "When citing, include text reference, version used, and "via Sefaria.org"." | Per quoted segment: ref + versionTitle + publisher/translator + license (with URL) + "via Sefaria.org" + link to the Sefaria page. Provide a /sources credits list. | Low: wording only. Note sec. 4's page-link method is written for text *hosted on* Sefaria; also state the original `versionSource`. |
| 8 | Name/logo/branding | Sec. 3: "Any use of our trademarks and logos without our express, prior written consent is strictly prohibited, including but not limited to any use of any meta tags or any other "hidden text" utilizing our name or trademarks." Dev docs: "the name Sefaria and associated logos, which are under trademark ... we do offer the following badges for open use. These indicate to users that your project is powered by Sefaria, though not developed by Sefaria." Acceptance criteria: "Selection for Powered by Sefaria is at Sefaria's discretion." | Text credit "via Sefaria.org" is nominative reference; no logo, no "Sefaria" in the product name, no use in WhatsApp profile/hidden metadata. Add "not affiliated with Sefaria". Use badge only if FOUNDER applies and Sefaria accepts. | YES: nominative-use boundary in WhatsApp profile text and templates. |
| 9 | Halakhic-decision use | Sec. 3: "You must not use any generated Content for decisions that could have legal or material consequences for an individual, such as those related to credit, education, employment, housing, insurance, halakhic decision-making, religious practice or permissibility, legal matters or medical issues." llms.txt: "It is a textual library, not a rabbinic authority. For questions of Jewish law and practice, users should consult a qualified rabbi." AI page: "we will not use AI to provide halakhic (Jewish legal) rulings or personal advice." | Scope: the clause is on "generated Content" from Sefaria's Service, not on texts. MyRabbi should still mirror it: sources-only answers, no psak, visible "ask your rabbi" line, and do not feed output of Sefaria's own AI tools into answers. | YES: whether the clause reaches text delivered via the Export/API; RABBI for UX wording. |
| 10 | User-contributed content licenses | Sec. 4: contributors license "Creative Commons Zero License ("CC0") when no indication of a license is present"; "CC BY-SA if the submission is a source sheet. Source sheets may include third-party materials. You are responsible for ensuring you have the right to include such material". Sec. 4: "Content available only under the GNU Free Documentation License is not permissible." | Do not ingest Voices source sheets (CC BY-SA and may embed third-party text). Community Translations (CC0) acceptable but see SOURCE_RESEARCH open Q5 on derivation. | YES (SA sheets only if ever used). |
| 11 | Rate limits / robots | llms.txt: "Fetch only what you need.", "Cache responses.", "Slow down between requests. Add a delay (e.g. 1-2 seconds) between calls; do not run parallel request loops." No numeric limit. robots.txt: no AI-agent blocks. Sec. 13: "We retain the right to create limits on use and storage at our sole discretion at any time with or without notice." | Serial, 1-2 s, cached, exponential back-off on errors. Monthly Export refresh only. | Low |
| 12 | Right to use the Service | Sec. 2: "we hereby grant you a worldwide, limited, revocable, non-exclusive, non-sub-licensable, non-transferable and non-assignable right and license ... Sefaria may revoke this license at any time if you violate these Terms of Use." | Comply with the above; hold a local verified copy so loss of API/Export access is survivable. | YES: does passing quoted text to end users via WhatsApp count as "sub-licensing"? (CC/PD grants run directly to downstream users, so probably no, but ask.) |
| 13 | Termination / change | Sec. 11: "We reserve the right to suspend or end the Service at any time, with or without cause, and with or without notice." Sec. 2: terms may be amended; "Your continued use of the Service following any amendment will signify your assent". Sec. 9: Sefaria may remove texts. | Store the ToS snapshot (hash above) and the per-file GCS `generation`/`md5`; re-run license check on each monthly refresh; keep a purge procedure. Content already received under a CC license generally stays licensed, but ask. | YES |
| 14 | Warranty/liability and takedown | Sec. 13 disclaims "IMPLIED WARRANTIES OF NON-INFRINGEMENT OF THIRD PARTIES' RIGHTS"; sec. 14 caps liability at "$100". Sec. 16 describes notice-and-takedown for infringing Content. | MyRabbi bears the risk if a Sefaria license label is wrong. Build a per-version purge switch and a takedown contact. | YES |
| 15 | Governing law / venue | Sec. 12: US residents: New York law, New York County courts; others: Israel law, Tel-Aviv-Jaffa courts. | Know the venue; choose where MyRabbi's operator "resides". | YES |
| 16 | Permanence of "free" | Sec. 1: "We strive to make and keep educational and informational content related to Jewish texts available on the internet free of charge, in perpetuity." | Aspirational ("strive"), not a promise. Does not resolve the "API free forever" UNVERIFIED item from SOURCE_RESEARCH. | No |
| 17 | Project showcase | Acceptance criteria exclude projects that "Promote a religious tradition other than Judaism, including using Jewish texts for missionary or conversion-oriented purposes". | Only relevant if MyRabbi applies for the showcase. | No |

Additional observations:
- `llms.txt` says "Classical texts are Public Domain. Sefaria translations are CC-BY-SA. Some modern translations are CC-BY-NC." This is a generalisation contradicted by per-version data (e.g. Sefaria Community Translations are CC0 per sec. 4 and General FAQ; many printed translations are CC-BY, `unknown` or `Copyright`). Do not use it as a license basis.
- Dev docs say code is "GPL-3.0"; llms.txt says "GNU AGPLv3" (carried from SOURCE_RESEARCH). Irrelevant unless Sefaria code is copied.
- General FAQ: "Nearly all of our texts can be reused freely!" and "A few can be used only for noncommercial purposes (CC-BY-NC)." Marketing-level; per-version rules still apply.

## A3. Is sending Sefaria-sourced text (PD, CC0, CC-BY) to a third-party hosted LLM API addressed?

**No.** Nothing in the ToS, llms.txt, Copyright and Data Use page, MCP page, General FAQ, or AI page restricts or permits transmitting Sefaria text to third-party hosted LLM APIs. Consequences (my analysis, `LAWYER` to confirm):
- PD and CC0: no obstacle from Sefaria's side.
- CC-BY: the model output that reproduces text must still carry attribution; prompt design should pass `versionTitle`/license through and require the answer to echo it.
- CC-BY-SA: unsettled whether LLM output that closely quotes or paraphrases SA text is an "adaptation". Keep SA out of the LLM path or label output.
- CC-BY-NC/`unknown`: sending to a commercial LLM vendor is arguably "use for commercial advantage" by the vendor. Keep out (already recommended).
- The LLM vendor's own terms (retention, training on API inputs) are a separate contract. User questions are personal data (WhatsApp); that is a privacy matter, not a Sefaria matter.
- Context: Sefaria itself sends its Content to Claude for its Library Assistant ("Built upon Claude technology", https://www.sefaria.org/ai), which shows Sefaria does not regard LLM API processing as inherently improper. That is an inference, not a permission to third parties.

---

# TASK B. Alternative lawful sources

## B0. Principle (applies to every source below)

Public-domain status of an ancient author does **not** make a modern edition, translation, vocalization (nikkud), punctuation, annotation, critical apparatus, or digitization public domain. Rights must be assessed **per edition** and **per layer**:

| Layer | Possible right | Note |
|---|---|---|
| Underlying work (e.g. Rambam d. 1204, Shulchan Arukh 1565) | Expired | Safe. |
| A typeset/printed edition (e.g. Vilna 1883, Lemberg 1893) | Edition expired by age in most places | Check publication date and author death per jurisdiction. |
| A modern critical edition (e.g. Frankel, Kafih, Mechon Mamre) | Copyright in selection, arrangement, textual reconstruction, punctuation | Mechon Mamre says exactly this (see B6). |
| Translation | Own copyright until translator's death + term (Israel: life + 70 years, per Wikisource's copyright page quoting 70 years after the author's death) | A "classical" translation can still be in copyright (e.g. Soncino 1935-52 is not claimed PD anywhere I read). |
| Vocalization / punctuation / formatting added to a PD text | Possibly its own copyright (originality) | Hebrew Wikisource's own style page for Rambam states there is no copyright in the text of old editions but there are restrictions on "design and editing method" in databases. |
| OCR/typing of a PD scan | Possibly "faithful reproduction": US view (Bridgeman line) no copyright; other jurisdictions differ | Commons policy page itself notes some jurisdictions may protect faithful reproductions. |
| Database / sui generis right | EU and some other jurisdictions | `LAWYER`. |
| Labels by an aggregator | Only an assertion | Sefaria disclaims non-infringement warranty (ToS sec. 13). |

Concrete flags found in this research:
- Sefaria labels "Gerlitz edition, published by Oraita" (Rashba on Berakhot, Hebrew) as `Public Domain`, but Oraita is a modern publisher; the underlying Rashba is PD, the Gerlitz *edition* may not be. `LAWYER`/`RABBI`.
- Sefaria labels `Torat Emet`-sourced versions `Public Domain` while Torat Emet's own terms say NC-SA (B4).
- Mishnah Berurah: the work is old enough to be PD in Israel and US (author died 1933, per general knowledge, not retrieved this session), yet every typed Hebrew edition on Sefaria is `unknown` or partial. The block is the digitization/edition, not the author.
- Duration rules are jurisdiction-specific; Wikisource's page states "70 years after author's death" (Israeli framing). US rules depend on publication date. `LAWYER`.

## B1. Hebrew Wikisource (he.wikisource.org)

| Field | Finding | Source |
|---|---|---|
| Operator | Wikimedia Foundation; community-edited. | https://he.wikisource.org/wiki/ויקיטקסט:זכויות_יוצרים |
| Content | Talmud Bavli (page says "הטקסט בספר זה הושלם", category "ספרים מושלמים"; 37 tractate links per Sefaria export); Mishnah (complete per same marker); Tosefta (Vilna edition, listed); Yerushalmi (listed, Seder Kodashim noted as non-extant); Mishneh Torah (marked complete; text initially bulk-loaded from old editions, being corrected from manuscripts); Shulchan Arukh (based on old prints); Aruch HaShulchan (OC "הטקסט המלא הושלם", YD "large parts", EH and CM "individual simanim only"); Mishnah Berurah (index lists simanim 1-697 with no red links; main page marked "הדף הזה לא נבדק" = not checked). | Pages fetched 2026-12-13: /wiki/בבלי, /wiki/משנה, /wiki/תוספתא, /wiki/תלמוד_ירושלמי, /wiki/משנה_תורה_לרמב"ם, /wiki/שולחן_ערוך, /wiki/ערוך_השולחן, /wiki/משנה_ברורה |
| Rights as stated | "כל תרומה שלך לוויקיטקסט מפורסמת תחת רישיון ייחוס ושיתוף זהה 4.0 של Creative Commons והרשיון לשימוש חופשי במסמכים של GNU" (every contribution is published under CC BY-SA 4.0 and the GNU FDL). Page footer: "הטקסט מוגש בכפוף לרישיון Creative Commons ייחוס-שיתוף זהה 4.0; ייתכן שישנם תנאים נוספים." The copyright page also says material is permitted when 70 years have passed since the author's death. | https://he.wikisource.org/wiki/ויקיטקסט:זכויות_יוצרים |
| Underlying-source caveat | The Rambam style page says the early Mishneh Torah chapters were loaded "לפי המהדורות הישנות" (from old editions), calls their text "very flawed", and states that copying from databases is forbidden because editing/design systems of databases are protected. Whether each chapter was independently re-typed is `UNVERIFIED`. | https://he.wikisource.org/wiki/ויקיטקסט:רמב"ם |
| Bulk/automated access | Permitted within WMF rules, not forbidden. Rate limits (mediawiki.org, "new in 2026 and subject to experimentation and change"): unidentified clients 10 req/min; unauthenticated bot with a compliant User-Agent 200 req/min; "limit the number of concurrent requests to 3 or fewer"; respect `Retry-After` on 429, else wait at least 5 s. User-Agent must "include contact information such as an email or full URL". API etiquette: requests in series, use `maxlag` for non-interactive jobs, cache, gzip. Dumps are the bulk route (dumps.wikimedia.org). | https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits ; https://www.mediawiki.org/wiki/API:Etiquette ; https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy |
| Offline storage/indexing | Yes under CC-BY-SA/GFDL; dumps page: Wikimedia content "may be freely shared, copied, remixed, and used for any purpose" subject to licenses and "Those terms are controlling"; dumps may contain undetected infringing material, "Your use of this material is AT YOUR OWN RISK." | https://dumps.wikimedia.org/legal.html |
| Verbatim quotation in a reply | Yes with attribution: ToS sec. 7.7: reusers must give attribution via "hyperlink or URL to the reused page" (or stable copy, or author list), and sec. 7.8 modified work "clearly marked as changed" with licence notice and "a hyperlink or URL to the text of the license". | https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use |
| Attribution | Page URL + CC BY-SA 4.0 link; mention changes. | same |
| Share-alike | Applies to adaptations. Whether embeddings, chunking, translation or LLM paraphrase of SA text is an "adaptation" is `LAWYER`. | SOURCE_RESEARCH 3 |
| Confidence | Rights label: High (WMF-stated). Text accuracy/edition identity: Medium-Low (crowd-sourced; Mishnah Berurah marked unchecked; no stable edition pin). | |
| Operational recommendation | If used, take it from Sefaria-Export (`Wikisource ...` versions, labelled `CC-BY-SA`, already one-time bulk) or from the official dumps, not from live API crawling. Keep in an isolated SA partition. | |

## B2. National Library of Israel (NLI)

NLI blocked automated page fetches with a Cloudflare challenge (HTTP 403) so **most of its terms are UNVERIFIED from first-hand reading**; the points below come from search-result snippets of NLI's own pages and from one unofficial developer mirror.

| Field | Finding | Source / confidence |
|---|---|---|
| Operator | National Library of Israel. | |
| Relevant content | Digitized books, manuscripts (Ktiv), maps, archives; IIIF Presentation/Image APIs; Search API (Primo-based per the mirror). | https://api2.nli.org.il/ (page fetched: "Powered by API Umbrella", "API Key Sign up to use our APIs"); mirror http://nli-dev.webflow.io/ (fetched; says the NLI APIs are "undergoing significant upgrades" and that services are currently unavailable, "(note that in some cases use of items may be subject to copyright terms)"). Medium-Low (mirror is unofficial and stale). |
| Rights labels | Per item. Search snippets: catalog can limit results to Public Domain and to usage categories (free use, educational use, non-commercial); manuscript pages: "if the manuscript is in the Public Domain any use is allowed"; one terms page: where NLI holds the copyright "free use for any purpose" with a credit line "From the collection of the National Library of Israel, courtesy of ..."; "each library defines the terms of use of the manuscripts in its possession". Terms of Use (snippet): copyright in service material belongs to NLI "unless explicitly stated otherwise"; user limited to "fair use"; copying, redistributing or publicly displaying protected material "requires the prior written consent". | Search snippets of https://www.nli.org.il/en/at-your-service/terms-of-use and https://nli.org.il/en/at-your-service/copyright-service/manuscript-reproductions. `UNVERIFIED` (not read directly). |
| API/bulk access | API key by self sign-up (api2.nli.org.il). Bulk/automated terms: `UNVERIFIED`. | |
| OCR text | No evidence found that NLI publishes reusable OCR text; `UNVERIFIED`. Sefaria's `digitizedBySefaria: true` PD scans were digitized from NLI-sourced images (SOURCE_RESEARCH 2.3) - that is Sefaria's work product, labelled by Sefaria. | |
| Offline storage/indexing/quotation | `UNVERIFIED`. Assume page images are not freely redistributable unless item is labelled PD/free use. | |
| Confidence | Low. | |
| Decision | `LAWYER`/FOUNDER: if NLI is wanted, ask NLI's copyright service in writing for the specific collections and for automated/bulk use. | |

## B3. HebrewBooks.org

`UNVERIFIED`. https://hebrewbooks.org/ and /terms.aspx returned HTTP 403 (Cloudflare) to a single polite request on 2026-12-13; I did not retry or bypass. A web search found no terms page. Secondary descriptions (Wikipedia "Torah database" snippet) indicate it hosts page images of books (not keyed text); no API known. Mixed rights (old PD books and in-copyright books) are expected but not verified. Do not scrape; link only.

## B4. Torat Emet (toratemetfreeware.com)

Read directly: https://toratemetfreeware.com/contents/copyrights.html, /contents/copyrights2.html, /contents/cc.html (fetched 2026-12-13; site is a JavaScript/Windows-1255 site; pages located via the site's own menu script `contents/list.js`).

| Field | Finding |
|---|---|
| Operator | Not named on any page I read ("צור קשר" page title only). Site title: "תורת אמת - מאגר תורני חופשי לכבוד ה' יתברך" (a free Torah database). Home-page footer: "כל הזכויות שמורות" (all rights reserved). A search snippet says the project may be unmaintained (secondary, not verified). Operator identity: `UNVERIFIED`. |
| Content | Free Torah database (Mishnah, Mishneh Torah, Shulchan Arukh, Midrash, Ba'er Hetev, etc.; includes books marked as Wikisource-derived). Source URL used by Sefaria: `http://www.toratemetfreeware.com/index.html?downloads` (seen in the Sefaria-Export `versionSource` of "Torat Emet 363"). |
| Rights as stated by the source | copyrights.html: "כל הזכויות על החומר המופיע במאגר שמורות לכותבים ולמוציאים לאור שהסכימו בטובם לפרסום החומר לזיכוי הרבים, שלא למטרות רווח. אין לעשות בתוכן מאגר זה או בחלק ממנו שימוש מסחרי." (all rights remain with the authors and publishers who agreed to publication for the public good, not for profit; no commercial use). copyrights2.html: two groups: (1) books headed "כל הזכויות שמורות ל - 'ויקיטקסט' תחת תנאי רשיון GNU Free Doc"; (2) "כל שאר הספרים במאגר ... הזכויות עליהם שמורות בכפוף לתנאי רשיון CC BY-NC-SA 2.5 לשימוש לא מסחרי" (all other books: CC BY-NC-SA 2.5, non-commercial). Each book's header carries "כל הזכויות שמורות ל ...". |
| What Sefaria says | Sefaria labels many Torat Emet imports `CC-BY-NC` (e.g. "Torat Emet 363" Mishneh Torah; "Torat Emet 357" Mishnah and Ba'er Hetev). This omits the ShareAlike element. Sefaria also labels "Midrash Tanchuma -- Torat Emet" and "Torat Emet Freeware Shulchan Aruch" (Yoreh De'ah, Even HaEzer) as `Public Domain` (sampled 2026-12-13). Those labels conflict with the site's own statement that all non-Wikisource books are NC-SA. |
| Bulk/automated access | Distribution of the whole installer is invited "בכל כמות שהיא" provided it is free; no API; downloads page exists. Automated scraping policy not stated. |
| Offline storage/indexing | Only non-commercially and under NC-SA terms with the attribution/licence notice at the top of each book. |
| Quotation in chat | Under NC-SA with attribution and licence notice. |
| Attribution | Must reproduce "כל הזכויות שמורות ל ... בכפוף לתנאי רשיון CC BY-NC-SA 2.5 - אסור בשימוש מסחרי" at the top of distributed books and publish the licence terms prominently. |
| Confidence | High that Torat Emet claims NC-SA 2.5; Low on the real rights-holders of each book. |
| Decision | Exclude from the core corpus. `LAWYER` if ever wanted. |

## B5. Project Ben-Yehuda (benyehuda.org)

| Field | Finding | Source |
|---|---|---|
| Operator | Project Ben-Yehuda volunteers / the "העמותה למחשוב ספרות עברית" (site menu). | https://benyehuda.org/ pages fetched 2026-12-13 |
| Content | Over 67,000 works by 4,200+ creators, mostly modern/medieval Hebrew literature, poetry, essays; period buckets include "עת עתיקה ופיוט", "ימי הביניים והרנסאנס". Not a halakhic corpus (Sefaria's Kuzari Hebrew "Project Ben-Yehuda" is CC-BY-SA per sample). | |
| Rights as stated | Dump README: "All these works are in the public domain, so you are free to make any use of them, and do not need to ask for permission." Creator pages show "נחלת הכלל" (public domain) vs "יצירות מסוימות מונגשות ברשות" (certain works made available with permission). Per SOURCE_RESEARCH 7, permission-tagged works need further permission. | https://raw.githubusercontent.com/projectbenyehuda/public_domain_dump/master/README.md ; https://benyehuda.org/page/about (read earlier) |
| Bulk/automated | Public-domain dump (plaintext with/without nikkud, HTML; ZIP releases). API page (https://benyehuda.org/page/api): free key by self-service ("המפתחות מונפקים מיידית לכל דכפין", sent by email); "אנו מבקשים שלא תשגרו יותר מ־50 בקשות בדקה, לכל היותר" (no more than 50 requests per minute); abusive users may have the key revoked. Key not requested by me. |
| Offline storage/indexing | Yes for PD-tagged works (dump README: any use). |
| Quotation | Yes. |
| Attribution | Not required; README: "If you would like to give credit, please credit 'Project Ben-Yehuda volunteers', and include a link to the site." |
| Caveat | "Public domain" here is the project's Israeli 70-years-after-death test (SOURCE_RESEARCH 7); US/other status of 20th-century authors may differ, and modern typeset editions/vocalization added by volunteers are per B0. `LAWYER` for any author who died after about 1950. |
| Confidence | High for the stated terms; Medium for fit to MyRabbi (few relevant halakhic texts). |

## B6. Mechon Mamre (mechon-mamre.org)

Read again directly 2026-12-13 (https://www.mechon-mamre.org/copy.htm): "All of the material in this site is copyrighted." ... "You may use materials from this site only for your private study and teaching, not for publishing in any form, including any Web site. Under our liberal understanding of the Fair Use Doctrine, you may use a few short quotations from our site in any other work, including copyrighted publications. Any other use requires written permission from us." Links to text files invited. Hebrew section: rights held by Machon Mamre; some material appears at third-party sites under licence from Mechon Mamre. Bulk/offline/indexing: **not permitted** beyond private study; short quotes allowed. Confidence High. Excluded (as SOURCE_RESEARCH 7). Sefaria's "Mechon-Mamre" Yerushalmi is `unknown`. Note the inherited risk: any text derived from Mechon Mamre (e.g. a Wikisource chapter copied from it) would carry that claim; Wikisource's own policy forbids copying from protected databases.

## B7. Open Siddur Project (opensiddur.org)

Website blocked (Cloudflare 403); read the project's LICENSE from GitHub: https://raw.githubusercontent.com/opensiddur/opensiddur/develop/LICENSE (2026-12-13): "Siddur texts may be under any of the following license statements (see the text file for specifics): Creative Commons Zero 1.0 Universal ... Creative Commons Attribution 3.0 Unported ... Creative Commons Attribution-ShareAlike 3.0 Unported". Code: LGPL 3+; schemas GPL 3+; fonts SIL OFL. A UT Libraries article snippet claims CC BY-SA 4.0 is the default for online content (secondary; conflicts on version). Per-text licence is the unit; bulk-access terms for the live site `UNVERIFIED`. Operator: Open Siddur Project (nonprofit community). Content: siddur and related liturgical texts; JPS 1917 (Sefaria cites opensiddur.org as the source of that version). Use only texts whose own header says CC0/CC-BY. Confidence Medium.

## B8. Wikimedia Commons, archive.org, Google Books (scans of pre-1930 editions)

| Source | Terms as found | Automated/bulk | Caveats |
|---|---|---|---|
| Wikimedia Commons | Per-file licence/PD tag. Commons policy (search snippet of https://commons.wikimedia.org/wiki/Commons:When_to_use_the_PD-scan_tag and Commons:ART): faithful scans of PD works are treated as PD by WMF reasoning ("Bridgeman" case applies "in the United States only"); some jurisdictions (England & Wales, Spain, Nordic countries, Taiwan are named) may protect faithful reproductions. | WMF API rules as in B1. | Scan images are not text; OCR/typing is a separate step with its own rights question (B0). Verify per file. |
| archive.org | Terms (https://archive.org/about/terms.php, read 2026-12-13): "Access to the Archive's Collections is provided at no cost to you and is granted for scholarship and research purposes only." "you certify that your use of any part of the Archive's Collections will be limited to noninfringing or fair use under copyright law." CC/other licences declared on items may be used "to the extent you trust the declaration and declarer (which is rarely the Internet Archive)". It "does not ... guarantee or warrant that the content ... is ... noninfringing". It asks research users to list the Archive as a resource. | Terms mention no specific bulk-download rule; IA has its own API/bulk tools (not read). `UNVERIFIED` for rate rules. | Per-item rights are the uploader's claim. Hebrew Wikisource's Aruch HaShulchan page links IA scans "ברישיון לשימוש חופשי" (free licence) but that is a per-item claim. |
| Google Books | Google's public-domain guidelines (secondary snippets only; Google page not retrieved: books.google.com/googlebooks/using.html returned 404): refrain from automated querying; non-commercial use; keep attribution; "you are responsible for ensuring that what you are doing is legal"; public-domain cut-off is a general US pre-1923 rule that "can differ by country". Exact current wording: `UNVERIFIED`. | Automated querying discouraged/prohibited per snippets. | Do not harvest. |

## B9. Otzar HaChochma (otzar.org)

Site blocked (403). Sources are secondary snippets: it is a commercial subscription library (licences by day/week/month/year or simultaneous users, per institutional listing snippets, e.g. UCSD licence agreement URL; that PDF itself returned 404). Princeton library guide snippet lists restricted activities including "use content and information for commercial purposes" and "perform excessive manual or automated searching or downloading". Otzar says new works are added with permission of authors/publishers (snippet). Treat as **no reuse, no scraping, no storage**. Contact-only. Terms from Otzar's own page: `UNVERIFIED`. Confidence High on "commercial/restricted", Low on exact wording.

## B10. Dicta and Hebrew-NLP corpora with text licences

| Item | Finding | Source | Verdict |
|---|---|---|---|
| Dicta (dicta.org.il) | Nonprofit; "provides its products at no charge for the benefit of the public"; Sefaria uses Dicta algorithms for parallel-text links and Tanakh Hebrew search. No downloadable Sefaria-derived or Ben-Yehuda-derived corpus with a licence found. | https://www.sefaria.org/dicta-thanks | `UNVERIFIED` for corpora; tools only. |
| Dicta models | `dicta-il/BEREL` Apache-2.0; `dicta-il/MsBERT` CC-BY-4.0 ("free download and unrestricted use"); `dicta-il/dictabert` CC-BY-4.0. | HF API/cards, 2026-12-13 | These are models, not texts. Useful as embedding/NLP components; licences are permissive. Whether training data licensing flows to model use is not discussed in the cards read. |
| Dicta datasets on HF | `hebrew_suffix_verbal_forms` CC-BY-4.0; `hebrew-space-restoration-corpus` ODC-BY; `wordlist` CC-BY-NC-4.0; others unrelated. None are Jewish-text corpora. | https://huggingface.co/api/datasets?author=dicta-il | Not relevant. |
| Dicta Vilna Bavli text (CTS, Scaife ATLAS) | Scaife lists "Babylonian Talmud ... Vilna 1875 edition (Hebrew edition)" with version id `dicta` for tractates (e.g. Moed Qatan, Keritot). Page "contains no license or rights statement". Repo `hlapin/ancJewLitCTS` README has no licence file (LICENSE and LICENSE.md return 404). | https://atlas.perseus.tufts.edu/library/urn:cts:ancJewLit:babTalmud.moed_qatan.dicta ; https://github.com/hlapin/ancJewLitCTS | Lead only. `UNVERIFIED`. Ask Dicta/the repo owner about the licence; a PD-scan-derived Vilna text would fill the Bavli gap. |
| Sefaria on HF | `Sefaria/hebrew_library`, `english_library`, `links`, `database_export`: tagged `gpl-3.0` (card for `hebrew_library`: front matter `license: gpl-3.0`, describes "Export of Sefaria's Hebrew library data"). `Rabbinic-Hebrew-English-Pairs`: `cc-by-4.0` and says translations include "William Davidson Talmud (Steinsaltz)", which Sefaria labels CC-BY-NC. `Rabbinic-Embedding-Leaderboard` MIT. | https://huggingface.co/api/datasets?author=Sefaria ; raw READMEs | Do NOT use HF licence tags as legal evidence; the per-version Sefaria-Export `license` field is the authority. |
| Community mirror `mehdie/sefaria` | Tagged `cc-by-4.0`, "interface to the Sefaria database export". | search snippet | Unreliable; not a licence basis. |
| Other HF Hebrew-Talmud sets (`guyhadad01/Talmud-Hebrew`, `-tok`) | Licence not seen. | search snippet | `UNVERIFIED`. |
| Bar-Ilan Responsa Project, Otzar | Commercial. Not investigated. | | `UNVERIFIED`. |

## B11. Comparison table (Task B per-source requested fields)

Legend: Bulk = bulk/automated access permitted; Store = offline local storage and indexing; Quote = verbatim chat quotation.

| Source | Operator | Jewish content | Rights AS STATED by source | Bulk | Store | Quote | Attribution | Confidence |
|---|---|---|---|---|---|---|---|---|
| Hebrew Wikisource | WMF community | Bavli, Mishnah, Tosefta, Yerushalmi, MT, SA, AH, MB (index) | CC BY-SA 4.0 + GFDL for contributions; footer "additional terms may apply" | Yes, within WMF limits (use dumps or Sefaria-Export) | Yes (SA) | Yes with attribution | Page link + licence link + mark changes | High (label), Medium-Low (text quality) |
| NLI | National Library of Israel | Digitized books, manuscripts | Per item; PD items "any use"; others fair use/permission | API key; bulk `UNVERIFIED` | `UNVERIFIED` | `UNVERIFIED` | Credit line for free-use items | Low |
| Torat Emet | Unidentified | Mishnah, MT, SA, Midrash, commentaries | CC BY-NC-SA 2.5; Wikisource-derived books GFDL; owners keep rights | Distribution invited (free only); scraping policy not stated | NC only | NC only | Per-book header + licence notice | High (terms), Low (owners) |
| Project Ben-Yehuda | Volunteers/Amutah | Mostly modern/medieval Hebrew literature | PD-tagged: any use; permission-tagged works restricted | Dump + API, 50 req/min | Yes (PD) | Yes | Optional | High |
| HebrewBooks | Unknown | Scans of books | `UNVERIFIED` | `UNVERIFIED` | No | No | n/a | None |
| Mechon Mamre | Machon Mamre | Tanakh, Mishnah, Bavli, Yerushalmi, MT text | "All of the material ... is copyrighted"; private study only | No | No | Short quotations only | Link | High |
| Open Siddur | Open Siddur Project | Liturgy | Per text: CC0 / CC-BY 3.0 / CC-BY-SA 3.0 | `UNVERIFIED` | Per text | Per text | Per licence | Medium |
| Commons / archive.org / Google Books | WMF / IA / Google | Scans | Per file/item; IA: "scholarship and research purposes only"; Google: non-commercial, no automated queries (snippets) | No (Google); IA `UNVERIFIED` | Scan-by-scan | Scan-by-scan | Per item | Medium-Low |
| Otzar HaChochma | Otzar | Commercial library | Subscription; restricts commercial use/automated download (snippets) | No | No | No | n/a | Low (wording), High (restricted) |
| Dicta | Dicta nonprofit | Tools/models; Vilna Bavli text (CTS, no licence) | Models CC-BY/Apache; Vilna text licence not stated | n/a | Models yes | n/a | Per model card | Medium (models), None (text) |

---

# TASK C. Coverage map

"Permissive" = PD, CC0 or CC-BY *as labelled* (labels are Sefaria's or the source's assertions; B0 per-edition caveats apply to all). CC-BY-SA candidates are shown separately. Sefaria rows come from SOURCE_RESEARCH plus the 2026-12-13 sampling in this file ("this run" = a Range request on the Sefaria-Export per-version JSON; Berakhot or one tractate sampled unless stated; **per-tractate/per-book coverage not exhaustively surveyed**).

| Category | Permissive digital text known? | Best candidate edition | Rights status / confidence | Notes |
|---|---|---|---|---|
| Chumash / Nevi'im / Ketuvim | YES | He: Tanach with Ta'amei Hamikra (tanach.us), present for 39/39 books (this run; licence read for Isaiah, Psalms; Genesis earlier) = PD per Sefaria. En: JPS 1917 PD (41 titles); Metsudah/Silverstein CC-BY | PD, High | tanach.us says free viewing/copying (SOURCE_RESEARCH 7); its License.html unread. |
| Mishnah | YES | He: Romm Vilna 1913 (62/62 tractates, this run), En: Mishnah Yomit (Kulp) CC-BY 62/62 | PD / CC-BY, High (Berakhot, Peah sampled) | Kehati is `Copyright`; Kaufmann Be'eri `PD` (2000s editor; check). |
| Tosefta | PARTIAL | He: "Tosefta B'rachot" PD (Berakhot only sampled); Wikisource has Vilna Tosefta (CC-BY-SA). En: Feuer CC-BY; Community CC0 | PD label Medium; SA Medium | Coverage beyond Berakhot UNVERIFIED. |
| Talmud Bavli | PARTIAL | He main tractates: only Wikisource Talmud Bavli CC-BY-SA (37 tractates in Sefaria) or William Davidson (CC-BY-NC). He PD "Talmud Bavli, Vilna 1883 ed." exists only for 14 titles (minor tractates, e.g. Avot DeRabbi Natan). En: Cohen 1921 (2 titles, PD), Rodkinson (Shabbat sampled PD; Taanit/Moed Rodkinson labelled `unknown`), Goldschmidt German PD, Community CC0 (51 titles) | SA only for Hebrew main text; Medium | Gap confirmed. Possible lead: Dicta Vilna 1875 text on Scaife ATLAS (licence `UNVERIFIED`). Soncino not seen as permissive. |
| Talmud Yerushalmi | YES (limited) | Guggenheimer He/En CC-BY (Berakhot sampled); Wikisource Yerushalmi on he.wikisource (SA) | CC-BY Medium | Mechon Mamre version `unknown`/claims copyright. |
| Midrash Halacha: Mekhilta | PARTIAL | En: Silverstein CC-BY; Community CC0. He: no permissive version in this run (`unknown`, CC-BY-NC) | En Medium; He none | |
| Sifra | PARTIAL | En: Silverstein CC-BY; Community CC0. He: Venice 1545 `unknown` | En Medium; He none | Check Wikisource for He (UNVERIFIED). |
| Sifrei (Devarim, Bamidbar) | YES | Devarim He: Finkelstein JTS 1969 CC-BY; "Sifrei Devarim, Hebrew" PD; Vocalized CC0. Bamidbar He: Wikisource (SA). En: Silverstein CC-BY | CC-BY/PD Medium | Finkelstein CC-BY: per-edition check. |
| Midrash Aggadah: Rabbah | YES (En), SA (He) | En: Sefaria Midrash Rabbah 2022 CC-BY. He: Wikisource SA | CC-BY High; SA Medium | He Torat Emet NC-SA excluded. |
| Tanchuma | PARTIAL | En: Berman, Townsend, Feuer CC-BY. He: "Midrash Tanchuma -- Torat Emet" labelled PD but source says NC-SA (B4) | En High; He **conflicting** | Treat He as excluded pending LAWYER. |
| Rashi | YES | Torah: Vilna-based He PD; En Rosenbaum-Silbermann 1929-34 PD (LAWYER on 1929-34); Metsudah CC-BY. Talmud: Vilna PD (Berakhot) | PD, Medium-High | |
| Tosafot | YES (sample) | He Vilna PD (Berakhot); En: Buckler CC-BY; Community CC0 | Medium | Per-tractate UNVERIFIED. |
| Ramban | YES | He: On Your Way PD / Sefaria Vocalized CC0; En: Chavel CC-BY | Medium-High | From SOURCE_RESEARCH. |
| Rashba | YES (sample) | Chiddushim Berakhot He: "Gerlitz edition, published by Oraita" labelled PD (modern edition, B0 flag); Teshuvot HaRashba I He Wien 1812 PD; En Responsa Anthology CC-BY | Medium-Low for Gerlitz; High for 1812 | LAWYER/RABBI on Oraita edition. |
| Ritva | YES (sample) | Berakhot He: "Berakhah Meshuleshet, Warsaw 1863" PD | Medium | |
| Other Rishonim | YES (varies) | Ibn Ezra Genesis He: Piotrkow 1907-11 PD; Sefer HaChinukh He Minchat Chinuch Vilna 1923 PD, En Nataf CC0; Chovot HaLevavot He Amsterdam 1768 / Warsaw 1875 PD; Sefer Chasidim He Zhitomir 1857 PD | Medium-High | Per-book check required. |
| Rif | YES (sample) | Berakhot He Vilna PD | Medium | |
| Rosh | YES (sample) | Berakhot He Vilna PD; Teshuvot HaRosh Vilna 1881/1885, Venice 1607 PD | Medium-High | |
| Mishneh Torah | PARTIAL | He: Wikisource (SA) only; En: Glazer 1927 PD; Hyamson 1937-49 PD (LAWYER); Soloweyczik 1863, Mandelstamm 1851 PD | En High; He SA Medium | Torat Emet/Touger NC. Gap: no PD/CC-BY Hebrew. |
| Tur | YES | Vilna 1923 PD; En Community CC0 | High | |
| Beit Yosef | YES | Vilna 1923 PD | High | |
| Shulchan Arukh OC | YES | Lemberg 1893 PD (Rema inline) | High | RABBI on edition. |
| Shulchan Arukh YD / EH / CM | YES | YD Lemberg 1888 PD; EH Lemberg 1886 PD; CM Lemberg 1898 PD (labels this run); also Wikisource SA; "Torat Emet Freeware SA" labelled PD but see B4 | PD Medium-High | Torat Emet labelled versions excluded. |
| Rema | YES | Glosses inline in SA text; Responsa of Rema Warsaw 1883 PD | Medium | Separate Darkhei Moshe PD. |
| Shach (Siftei Kohen) | YES | YD Lemberg 1888 PD | Medium-High | |
| Taz (Turei Zahav) | YES | Lemberg 1893 PD | Medium-High | |
| Magen Avraham | YES | "Magen Avraham" PD | Medium-High | |
| Mishnah Berurah | PARTIAL / NO Hebrew | He: Wikitext (he.wikisource) labelled `unknown` on Sefaria though Wikisource itself says CC-BY-SA; On Your Way PD from siman 187 only; En Community CC0 partial | He: **no cleared text**; En CC0 partial | Author's work should be PD (general knowledge: author d. 1933), block is edition. Option: ask Wikisource contributors/Sefaria to clarify; `LAWYER`. |
| Aruch HaShulchan | YES | He Vilna 1923-29 PD; Wikisource OC complete (SA) | PD Medium-High | |
| Kaf HaChaim | YES | Jerusalem 1910-33 PD | Medium-High (LAWYER dates) | |
| Ben Ish Chai | YES | He Jerusalem 1898 PD; En Wikisource (SA) | Medium-High | |
| Kitzur Shulchan Arukh | YES | He: On Your Way PD; En: Metsudah (Davis 1996) CC-BY; German Bamberger PD | Medium | CC-BY on 1996 work: verify grant. |
| Responsa (Rashba, Rosh, Rambam, Rema, Chatam Sofer) | YES (pre-1900 He) | See rows above; Chatam Sofer Pressburg 1855 PD | Medium-High | |
| Igrot Moshe | NO | Only excerpts in "Care of the Critically Ill" (CC-BY, publisher grant) | In copyright; author died 1986 (general knowledge, unverified here), term to at least 2056 in life+70 jurisdictions | Link/cite only. |
| Yabia Omer / Yalkut Yosef | NO | Not on Sefaria | In copyright (author d. 2013, general knowledge) | Permission only. |
| Siddurim | YES | En: Singer 1915 PD; Metsudah linear He/En CC-BY (Ashkenaz, Sefard); He "Daat Siddur Ashkenaz" PD; Community CC0. Open Siddur per-text CC0/CC-BY/SA | Medium | 19 Ashkenaz and 6 Sefard versions `unknown`. |
| Machzorim | PARTIAL | Rosh Hashanah Ashkenaz: Metsudah Machzor He/En CC-BY; Sefard: only Community CC0 En | Medium-Low | Other holidays: UNVERIFIED. |
| Minhagim works | PARTIAL | Sefer Chasidim He 1857 PD; Kitzur SA; community-specific works: Chabad NC; others not found | RABBI: which communities/customs | Ask communities. |
| Mussar | YES | Mesillat Yesharim He PD/CC0 vocalized, En Sebag CC-BY; Chovot HaLevavot; Orchot Tzadikim He (Wikitext/Vocalized SA), En Cohen CC-BY; Chafetz Chaim He SA, En Silverstein CC-BY | Medium | |
| Jewish philosophy | YES | Guide: Friedlander 1903 PD, Ibn Tibbon He PD; Kuzari: Hirschfeld 1905 PD, He Project Ben-Yehuda SA, Arabic PD | High (PD En) | |
| Kabbalistic texts (Zohar etc.) | PARTIAL | Zohar En: Soncino 1933 PD; Community CC0; 13 other versions `unknown` (this run). He/Aramaic permissive: none seen. Tanya: Community CC0; Kehot NC | Low-Medium | Which kabbalistic texts are "authorized" is a **RABBI** decision (not decided here). |
| Contemporary poskim | NO (mostly) | Lawfully available only via publisher permission on Sefaria: Gray Matter (Jachter) CC-BY; B'Mareh HaBazak (Eretz Hemdah) He CC-BY; Igrot Moshe excerpts CC-BY (Care of the Critically Ill); Peninei Halakhah, Mishpetei Uziel, Nishmat HaBayit CC-BY-NC | Almost certainly in copyright otherwise | Verify each grant's scope with the publisher. |

---

# Open questions

**LAWYER**
1. Does ToS sec. 15 make per-text free licences prevail over sec. 3's commercial-use sentence? What counts as "commercial" for a free WhatsApp bot (donations, sponsor, paid tier)?
2. Is silence on AI/LLM use enough to send PD/CC0/CC-BY text to third-party LLM APIs and to embed it? Effect of SA/NC on embeddings, retrieval chunks and LLM paraphrase.
3. Edition-level PD status of: Gerlitz/Oraita Rashba, Hyamson 1937-49, Rosenbaum-Silbermann 1929-34, Cohen 1921, Rodkinson, Kaf HaChaim 1910-33, Soncino Zohar 1933, Sefer HaChinukh/Minchat Chinuch 1923, Vilna 1923 editions, any Project Ben-Yehuda author after c. 1950. Jurisdictions: US, Israel, UK, EU (database right).
4. Torat Emet: labels conflict between Sefaria (`Public Domain`/`CC-BY-NC`) and the source (CC BY-NC-SA 2.5 and per-owner rights). Who is liable if a label is wrong (Sefaria disclaims non-infringement warranty)?
5. Wikisource Mishneh Torah/Bavli typed text: independent of Mechon Mamre or other claimed databases? Share-alike and attribution implementation for chat replies.
6. NLI, HebrewBooks, Otzar HaChochma: written permission route and whether they would allow even link-based/short-quote use.
7. Nominative use of "Sefaria" in credits, profile text and WhatsApp templates; "Powered by Sefaria" badge.
8. Whether quoting text through WhatsApp to end users is "sub-licensing" under ToS sec. 2.

**RABBI**
1. Is Wikisource Bavli/Mishnah Berurah (crowd-typed, "not checked") acceptable as a quoted source, or only scanned Vilna?
2. Which kabbalistic texts and which community customs (Chabad, Yemenite, Moroccan, Baghdadi) are acceptable; who authorizes them (not decided here).
3. Acceptability of Lemberg-based SA with inline Rema, and of CC0 Community Translations of Mishnah Berurah.

**FOUNDER**
1. Written inquiry to Sefaria (developers@sefaria.org) on commercial/non-commercial, LLM use, and Export mirroring.
2. Whether to request written licences from NLI, Dicta (Vilna Bavli CTS), Wikisource editors (Mishnah Berurah licence clarification), Eretz Hemdah/Peninei Halakhah publishers.
3. Whether to pay for a lawyer's review before launch vs launching only PD/CC0/CC-BY with SA excluded.

# Unverified list (could not confirm, with reason)

- NLI terms, rights-label taxonomy, API/bulk terms, OCR availability (Cloudflare 403; only search snippets and an unofficial stale mirror).
- HebrewBooks.org terms (Cloudflare 403; no terms page found).
- Otzar HaChochma own terms (403; secondary snippets only; UCSD licence PDF URL returned 404).
- Open Siddur website terms (403); only GitHub LICENSE read.
- Google Books exact current guideline wording (official page 404; secondary snippets).
- Internet Archive bulk/automated access rules (terms silent; not otherwise read).
- Torat Emet operator identity and the true rights holders of each book; whether the project is maintained.
- Dicta's Vilna Bavli text licence and provenance (no licence on Scaife ATLAS page or repo).
- Whether every Wikisource page matches its claimed edition; Mishnah Berurah text completeness (index lists 697 simanim, page content not sampled).
- Per-tractate/per-book licence coverage (only sampled: Berakhot, Peah, Isaiah, Psalms, Shabbat, Taanit, Arakhin, one ADRN, one Tamid; per-book first-version samples listed in the survey rows).
- The Help Center article text (403) and any API-key click-through terms (no key created).
- Dates of death of Moshe Feinstein (1986), Ovadia Yosef (2013), Chofetz Chaim (1933): stated from general knowledge, not retrieved this session; the Israeli life+70 rule is from the WIPO/Commons snippets only.
- Section-by-section Israeli law on editions and "published works" (not retrieved).
- That Sefaria's licence labels on `Torat Emet` and `Wikitext` versions are mistaken (inferred from conflict; Sefaria not asked).
- Current CC-BY grant scope for Metsudah, Silverstein, Davis translations (labels only).

# Sources consulted (all retrieved 2026-12-13)

Sefaria and Sefaria data
- https://docs.google.com/document/d/e/2PACX-1vQHQfHUVMNugNyPyJRucHa9cEU9VUdFD8DAcLFAsUmBORodDmIO2YG85-m01OtF3FUlIgmaSxW_YWSc/pub
- https://www.sefaria.org/llms.txt ; https://developers.sefaria.org/llms.txt ; https://www.sefaria.org/robots.txt
- https://developers.sefaria.org/docs/usage-of-our-name-and-logo.md ; https://developers.sefaria.org/docs/powered-by-sefaria-acceptance-criteria.md ; https://developers.sefaria.org/docs/the-sefaria-mcp.md ; https://developers.sefaria.org/docs/general-faq.md ; https://developers.sefaria.org/reference/others-have-asked.md ; https://developers.sefaria.org/reference/getting-started.md ; https://developers.sefaria.org/docs/sefaria-export-a-data-puzzle-and-deep-wiki.md
- https://www.sefaria.org/ai ; https://www.sefaria.org/dicta-thanks ; https://www.sefaria.org/api/sheets/228381
- https://help.sefaria.org/hc/en-us/articles/18490043237148 (403; search snippet only)
- https://raw.githubusercontent.com/Sefaria/Sefaria-Export/master/README.md ; .../books.json ; https://storage.googleapis.com/storage/v1/b/sefaria-export/o (listing) ; per-version JSON files under https://storage.googleapis.com/sefaria-export/json/ (Range requests)
- https://huggingface.co/api/datasets?author=Sefaria ; https://huggingface.co/datasets/Sefaria/hebrew_library/raw/main/README.md ; https://huggingface.co/datasets/Sefaria/Rabbinic-Hebrew-English-Pairs/raw/main/README.md

Hebrew Wikisource / Wikimedia
- https://he.wikisource.org/wiki/ויקיטקסט:זכויות_יוצרים ; https://he.wikisource.org/wiki/ויקיטקסט:רמב"ם ; https://he.wikisource.org/wiki/בבלי ; /wiki/משנה ; /wiki/תוספתא ; /wiki/תלמוד_ירושלמי ; /wiki/משנה_תורה_לרמב"ם ; /wiki/שולחן_ערוך ; /wiki/ערוך_השולחן ; /wiki/משנה_ברורה
- https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits ; https://www.mediawiki.org/wiki/API:Etiquette ; https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy ; https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use ; https://dumps.wikimedia.org/legal.html
- Commons PD-scan policy (search snippets): https://commons.wikimedia.org/wiki/Commons:When_to_use_the_PD-scan_tag ; https://commons.wikimedia.org/wiki/Commons:ART

Other sources
- NLI: https://api2.nli.org.il/ ; http://nli-dev.webflow.io/ ; search snippets for https://www.nli.org.il/en/at-your-service/terms-of-use , https://www.nli.org.il/en/research-and-teach/open-library , https://nli.org.il/en/at-your-service/copyright-service/manuscript-reproductions (pages themselves 403)
- Torat Emet: https://toratemetfreeware.com/ , /contents/copyrights.html , /contents/copyrights2.html , /contents/cc.html , /contents/list.js
- Project Ben-Yehuda: https://benyehuda.org/page/about ; https://benyehuda.org/page/api ; https://raw.githubusercontent.com/projectbenyehuda/public_domain_dump/master/README.md
- Mechon Mamre: https://www.mechon-mamre.org/copy.htm
- Open Siddur: https://raw.githubusercontent.com/opensiddur/opensiddur/develop/LICENSE ; (site 403)
- archive.org: https://archive.org/about/terms.php
- Google Books guidelines (search snippets only); Otzar HaChochma (search snippets only); HebrewBooks (403, search found no terms)
- Dicta/HF: https://huggingface.co/api/models/dicta-il/BEREL , /MsBERT , /dictabert ; https://huggingface.co/datasets/mehdie/sefaria (snippet) ; https://atlas.perseus.tufts.edu/library/urn:cts:ancJewLit:babTalmud.moed_qatan.dicta ; https://github.com/hlapin/ancJewLitCTS (raw README)
- Israeli copyright term (search snippets): https://c.enwp.org/wiki/Commons:CRT/Israel ; https://www.wipo.int/wipolex/en/legislation/details/5016
