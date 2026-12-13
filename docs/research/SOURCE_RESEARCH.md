# MyRabbi: Source and Licensing Research

Retrieved/verified: 2026-12-13 (every URL below was retrieved on this date unless stated otherwise).
Scope: which Jewish texts MyRabbi may store locally, index/embed, and reproduce in WhatsApp replies.

**This is research, not legal advice.** Anything marked `LAWYER` or `RABBI` needs a human decision. Anything marked `UNVERIFIED` could not be confirmed, and the reason is given.

Method note: about 36 requests to the live Sefaria site/API (well under the 60-call budget, with a 2 s delay between calls, descriptive User-Agent) plus ~250 HTTP Range requests (first 9 KB only) to the public Sefaria-Export GCS bucket, which Sefaria designates as the bulk channel, to read per-version `license` fields. No accounts were created and nothing was purchased.

---

## 0. Executive summary

1. **Sefaria API is free and keyless for the endpoints we need**, but its guidance is explicit: do not bulk-walk the API; for anything beyond "a few dozen requests" use Sefaria-Export. Retrieve specific refs, cache, wait 1-2 s between calls, no parallel loops. No numeric rate limit is published.
2. **Licensing is per version (per edition, per language), not per book and not per repo.** Sefaria-Export has no repo-wide license; each version's JSON carries a `license` field.
3. **Observed `license` strings are messier than Sefaria's docs say.** Besides `Public Domain`, `CC0`, `CC-BY`, `CC-BY-SA`, `CC-BY-NC` we saw `unknown`, empty string, a missing field, `PD`, `Copyright`, `Copyright: Schocken`, `Copyright: Chabad House Publications`, and `CC-BY-NC-ND`. A loader must whitelist and fail closed.
4. **Sefaria's own rule for `unknown`:** "developers should assume the same legal requirements as CC-BY-NC unless clarified otherwise."
5. **The "default" or "primary" version is a trap.** Default `Mishnah Berakhot 1:1` Hebrew is Kehati, licensed `Copyright`. Default English Genesis is JPS Gender-Sensitive, `CC-BY-NC`. Pin explicit `versionTitle`s and check the license at fetch time.
6. **Sefaria's Terms of Use (updated April 15, 2026) contain a blanket sentence** that "any exploitation of the Service or its Content for any commercial use is strictly prohibited without our express, prior written consent, unless expressly stated otherwise." This sits in tension with per-text CC-BY/CC0 grants. `LAWYER`, and probably ask Sefaria (developers@sefaria.org) if MyRabbi may ever be commercial.
7. **A strong permissive core exists** (Public Domain, CC0, CC-BY): Tanakh Hebrew and JPS 1917; Mishnah Romm Vilna and Kulp; Vilna-edition Rashi/Tosafot/Rif/Rambam on Mishnah; Tur, Beit Yosef, Darkhei Moshe; Shulchan Arukh OC (Lemberg 1893, with Rema glosses inline); Magen Avraham, Turei Zahav, Kaf HaChayim, Ben Ish Chai Hebrew (all PD per Sefaria); Sefaria Community Translations (CC0).
8. **Gaps in permissive coverage:**
   - Hebrew Bavli: only Wikisource (CC-BY-SA) or William Davidson (CC-BY-NC).
   - Hebrew Mishneh Torah: Torat Emet (CC-BY-NC) or Wikisource (CC-BY-SA).
   - Mishnah Berurah Hebrew: only `unknown` or partial PD.
   - Yalkut Yosef, Yabia Omer, and the full Igrot Moshe are not in Sefaria's index.
9. **Contemporary poskim: assume copyrighted. No ingestion without written permission; link and cite only.** A few modern works are on Sefaria by publisher permission, but under CC-BY-NC or per-book terms (see §6).

---

## 1. Sefaria API

Sources: https://developers.sefaria.org/reference/getting-started (and `.md` version), https://developers.sefaria.org/reference/get-v3-texts.md, https://developers.sefaria.org/docs/general-faq.md, https://www.sefaria.org/llms.txt, https://developers.sefaria.org/docs/usage-of-our-name-and-logo.md (retrieved 2026-12-13).

### 1.1 Endpoints useful to MyRabbi (base `https://www.sefaria.org`)

| Purpose | Endpoint | Notes (verified live unless marked) |
|---|---|---|
| Table of contents | `GET /api/index` | 4 MB JSON, ~6,677 titles. Fetch once and cache. |
| Index metadata for one book | `GET /api/v2/raw/index/{title}` (docs: "Index (v2)") | Structure, categories, schema. Not called live, only in docs. |
| Text(s) | `GET /api/v3/texts/{tref}?version=...` | Main endpoint. Returns `versions[]` (requested) and `available_versions[]` (all editions at that ref, with license metadata but no text). |
| All versions of a book | `GET /api/texts/versions/{index}` | Called for `Mishnah_Berurah` and `Ben_Ish_Hai`. Returns a list with `versionTitle`, `language`, `license`, `firstSectionRef`, `versionSource`. |
| Links/commentary/topics | `GET /api/related/{tref}` | Called for `Genesis.1.1`: keys `links, sheets, notes, topics, manuscripts, media, guides`; 1,873 links. Links dataset is CC-BY 4.0 (see §1.3). |
| Calendars, topics, lexicon, manuscripts, search proxy | documented in the API reference | Not tested. |

`version` parameter (from the OpenAPI text in the v3 doc):
- Forms: `language` or `language|versionTitle`. Language is the full English name, case-insensitive.
- Special values: `source`, `translation`, `primary`, `all`.
- Default is `primary`.
- Multiple `version` params are allowed.
- Missing versions are reported in `warnings` (e.g. code 101 when `hebrew|On Your Way` did not exist at Mishnah Berurah 1:1).
- `return_format` is one of `default`, `text_only`, `strip_only_footnotes`, `wrap_all_entities`.
- `fill_in_missing_segments=1` back-fills missing segments from other versions of the same language. **Do not use it for a licensed corpus**, because it can mix in other licenses.

Ref syntax: `Genesis.1.1`, `Berakhot.2a.1`, `Shulchan_Arukh,_Orach_Chayim.1.1`. Spaces become `_`, and the comma is part of the title. Book-level refs to complex texts fail with HTTP 400 (observed with `Ben_Ish_Hai`).

### 1.2 Auth, rate limits, cost

- **Auth:** "Most endpoints need no key." A free key from https://www.sefaria.org/settings/developer (header `x-api-key`, prefix `sfr_`) "identifies your project", and "today that is only `POST /api/knn-search`" requires one. (OpenAPI description, v3 doc.)
- **Rate limits:** no numeric limit published (the docs searched contain no "429"/"rate limit"). The `llms.txt` guidance says: "Slow down between requests", "Add a delay (e.g. 1-2 seconds)", "do not run parallel request loops", "Cache responses", "Retrieve specific references rather than walking the library sequentially", and "If you find yourself making more than a few dozen requests you almost certainly want Sefaria-Export instead." Questions to developers@sefaria.org.
- **Response headers seen:** Cloudflare-fronted, `access-control-allow-origin: *`, `cf-cache-status: DYNAMIC`. No rate-limit headers were exposed.
- **Cost:** no pricing is listed anywhere in the docs read. Sefaria is a nonprofit (General FAQ says apps are free and it relies on donations). "Free forever" is **UNVERIFIED**: no such promise was found.
- **Scraping:** `llms.txt`: "Do not scrape sefaria.org or flood the API to collect texts in bulk. Use the Sefaria-Export repository instead." Terms of Use also prohibit "screen-scraping, robots, or similar data gathering ... whose primary purpose is simply to crawl the Service for its Content."
- **MCP:** Sefaria publishes no-auth MCP servers (`https://chat.sefaria.org/mcp` for texts, `https://developers.sefaria.org/mcp` for API help). Not tested. Their docs say a paid Claude/ChatGPT account is needed to connect them. Not suitable as a runtime dependency for a WhatsApp bot.

### 1.3 Terms, attribution, name and logo

Sefaria Terms of Use, last updated April 15, 2026 (published Google Doc embedded at https://www.sefaria.org/terms: https://docs.google.com/document/d/e/2PACX-1vQHQfHUVMNugNyPyJRucHa9cEU9VUdFD8DAcLFAsUmBORodDmIO2YG85-m01OtF3FUlIgmaSxW_YWSc/pub). Quoted points:
- "The Sefaria Project is a free culture project and our intention is to grant broad permission to reuse ... Content", but uses are "subject to restrictions articulated in these Terms of Use, and any relevant licenses."
- "any exploitation of the Service or its Content for any commercial use is strictly prohibited without our express, prior written consent, unless expressly stated otherwise." `LAWYER`: the per-text licenses (CC-BY, CC0, Public Domain) are presumably the "expressly stated otherwise", but this should be confirmed with Sefaria in writing before any monetisation.
- "You must not use any generated Content for decisions that could have legal or material consequences ... such as ... halakhic decision-making, religious practice or permissibility." This is written about Sefaria's own AI-generated output, but it signals Sefaria's stance. It matters for MyRabbi's disclaimers and design.
- User contributions (e.g. community translations) are licensed CC0 "when no indication of a license is present", and CC-BY-SA / CC-BY where a choice is given.

Copyright and Data Use (https://developers.sefaria.org/docs/usage-of-our-name-and-logo.md):
- "Each version of a text has its own license." "Different languages are considered individual editions."
- Three kinds: public domain (reuse "without restriction"); Creative Commons ("may carry requirements to give attribution, share derived work, or limit usage in commercial contexts"); no noted license (Sefaria "has not verified" status).
- **"In some cases, the license on a text is designated as unknown. ... developers should assume the same legal requirements as CC-BY-NC unless clarified otherwise."**
- **Links dataset: CC-BY 4.0**, "any purpose, including commercial use", with attribution ("crediting Sefaria as the source, linking to the license, and saying whether you made changes").
- **Name and logo:** "the name Sefaria and associated logos ... are under trademark"; Sefaria offers badges "for open use" meaning "powered by Sefaria, though not developed by Sefaria." Terms: use of trademarks/logos without written consent is prohibited. Recommendation: text-only credit "via Sefaria.org" (the format `llms.txt` asks for: "text reference, version used, and 'via Sefaria.org'"), no logo, no name in the bot's own name, and an explicit "not affiliated with Sefaria" line. Whether the official badge may be used is a human decision (badge terms not read in detail).
- **Code license:** developer docs say GPL-3.0; `llms.txt` and the OpenAPI block say AGPLv3. They disagree. Irrelevant unless we copy Sefaria code.
- **Attribution rule of thumb** (Sefaria sheet "Can I reuse a text...", https://www.sefaria.org/sheets/228381 via the API, 2026-12-13): public-domain texts need no attribution; CC-BY texts must be attributed to the publisher/translator with license type; "there is no legal requirement to credit Sefaria". Sefaria "currently restricts texts available under" Public Domain, CC0, CC-BY, CC-BY-SA, and CC-BY-NC, "adding NC texts on a case by case basis".
- The Sefaria Help Center article (https://help.sefaria.org/hc/en-us/articles/18490043237148) returned HTTP 403 (Cloudflare challenge) to automated fetches. Its content was only seen via search snippets and the sheet above. **UNVERIFIED** directly.

---

## 2. Sefaria-Export

Sources: https://github.com/Sefaria/Sefaria-Export (README and LICENSE.md via raw.githubusercontent.com), https://storage.googleapis.com/sefaria-export/ listing, `books.json` and `last_export.txt` (2026-12-13).

### 2.1 Structure

- The GitHub repo is only an index plus tools (~25 MB): `books.json`, `scripts/generate_books_json.py`, `examples/`, a GitHub Action regenerating `books.json` monthly, `tests/`, `LICENSE.md`.
- **The data (~26 GB, ~85K files) lives in a public GCS bucket `gs://sefaria-export`, no authentication**, base URL `https://storage.googleapis.com/sefaria-export`.
- Layout: `{format}/{categories}/{title}/{language}/{versionTitle}.{ext}` with formats:
  - `json/` (structured, verse-level arrays)
  - `txt/`
  - `cltk-full/`, `cltk-flat/`
  - `schemas/{title}.json`
  - `links/links0.csv ... links12.csv` (links0 is ~35 MB)
  - `table_of_contents.json`
  - `last_export.txt`
- **Observed `last_export.txt` = `2026-11-30T23:37:23`; `books.json` `generated_at` = `2026-12-02T06:04:40Z`, `total_texts` = 19,875** (JSON/other per-version entries).
- The `{language}` directory is only `English` or `Hebrew`. **All non-Hebrew translations (French, German, Yiddish...) sit under `English/`**, and some Hebrew-script translations sit under `Hebrew/`. Use the per-file `actualLanguage` instead.
- Each text directory also has `merged.json`/`merged.txt`, "the maximal content available from all versions". **Do not use merged files for a licensed corpus**: they mix versions and carry no single license (the merged Genesis JSON has `versionTitle: "merged"`, a `versions` list, and no `license` field).
- No CSV is exposed per version; CSV is only for `links/`. (The README lists json/txt/cltk/schemas/links. Sefaria's older "Text, CSV, or JSON" per-version download is in the website UI, not seen in the bucket.)
- Top-level categories in `books.json` (version counts): Halakhah 5278, Talmud 4528, Mishnah 3280, Tanakh 3273, Tosefta 610, Jewish Thought 495, Midrash 476, Chasidut 459, Responsa 390, Liturgy 352, Kabbalah 319, Musar 188, Second Temple 181, Reference 46.

### 2.2 License statement

`LICENSE.md` in full: "Each text is licensed separately, so there is no overall license for this repository. You can find the license for each text in their JSON versions under the `license` field. This is generally either "Public Domain", "CC0", "CC-BY", "CC-BY-SA" or "CC-BY-NC"."

`books.json` does **not** include license; you must read each version JSON. A 9 KB Range request reaches the `license` field because the metadata precedes `text`.

### 2.3 Per-version metadata fields (exact, observed)

Per-version JSON (e.g. `.../Genesis/Hebrew/Miqra according to the Masorah.json`) begins with: `language, title, versionSource, versionTitle, actualLanguage, languageFamilyName, isSource, isPrimary, direction, status, priority, license, versionNotes, versionTitleInHebrew, heTitle, categories, sectionNames`, then `text` (nested arrays). `digitizedBySefaria` appears only when set (seen `true` in the Cohen 1921 file). The v3 API additionally returns `digitizedBySefaria, method, versionUrl, purchaseInformationURL, shortVersionTitle, extendedNotes` etc. (empty strings when unset).

Notes:
- `license` is per Index+Version; the same `versionTitle` can have a different license under a different book (e.g. `Tanach with Nikkud` is `Public Domain` under Genesis but `unknown` as a Siddur Ashkenaz Hebrew version).
- `priority` is a display ranking, not legal.
- `status: "locked"` is editorial, not legal.
- `digitizedBySefaria: true` appears on PD scans digitized from NLI.
- Strings seen in `license`, all to be normalised or rejected: `Public Domain`, `PD`, `CC0`, `CC-BY`, `CC-BY-SA`, `CC-BY-NC`, `CC-BY-NC-ND`, `Copyright`, `Copyright: Schocken`, `Copyright: Chabad House Publications`, `unknown`, `""`, and missing.

### 2.4 Reproducibility and pinning

- **Pinning a git commit pins only `books.json` and tooling, not the text.** The bucket is overwritten monthly ("Each month, the data will be automatically updated", Developers on Sefaria digest, April 2026: https://developers.sefaria.org/docs/sefaria-export-a-data-puzzle-and-deep-wiki.md).
- Git history was reset in September 2026; pre-reset history is in the read-only https://github.com/Sefaria/Sefaria-Export-Archive (it holds old `books.json` snapshots, not text).
- Anonymous object listing works: `https://storage.googleapis.com/storage/v1/b/sefaria-export/o?prefix=...&fields=items(name,generation,size,md5Hash,updated)`. Each object has an immutable `generation` and `md5Hash` (e.g. `Tanach with Ta'amei Hamikra.json` generation `1796096782604577`, updated `2026-12-01T03:46:22Z`). Fetching `...?generation=<n>` works for the current generation.
- **Whether old generations are retained is UNVERIFIED** (bucket-level metadata is denied to anonymous callers, so object versioning could not be checked). Assume they are not.
- **Recommended pinning recipe:** (1) record `books.json` commit SHA and `last_export.txt`; (2) for each file used, record GCS `generation`, `md5Hash`, and a SHA-256 of the downloaded bytes in a committed `corpus.lock.json`; (3) copy the exact files (or the extracted segments) into our own storage, since the upstream will change monthly. Redistributing PD/CC0/CC-BY content with attribution is generally within those licenses. SA/NC files need extra care (§3).

---

## 3. What each license means for MyRabbi

| License string | What it allows | Implications for a free WhatsApp bot (now / if monetised later) |
|---|---|---|
| `Public Domain` / `PD` | Anything. Per Sefaria, "without restriction". | Fine to store, index, embed, quote. This is Sefaria's classification. The legal basis (author death date, edition date, jurisdiction) is not independently checked. Late-20th-century PD labels deserve a second look (§8). |
| `CC0` | Dedication, no conditions. | Fine. Most `Sefaria Community Translation` versions are CC0 per Sefaria Terms. |
| `CC-BY` | Any use incl. commercial; must credit, link license, indicate changes. | Fine with an attribution line per quotation or in a sources/credits page. |
| `CC-BY-SA` | Any use incl. commercial; attribution plus "must distribute your contributions under the same license" for adaptations (CC deed, https://creativecommons.org/licenses/by-sa/4.0/). | Verbatim short quotation with credit is the low-risk path. Whether a *derived corpus* (chunked/cleaned/translated/summarised text, embeddings, LLM paraphrase) is an "adaptation" that must itself be CC-BY-SA is unsettled. `LAWYER`. Keep SA text segregated and labelled so it can be dropped. Note the SA versions on Sefaria are mostly Wikisource-derived (MAM, Wikisource Talmud, Wikisource Mishneh Torah). |
| `CC-BY-NC` | Non-commercial only; the CC deed defines commercial as "primarily intended for commercial advantage or monetary compensation" (https://creativecommons.org/licenses/by-nc/4.0/). Also attribution and no added restrictions. | A free, ad-free, donation-free bot may arguably qualify, but "may or may not be commercial in future" means anything NC would need to be purged on monetisation. Also uncertain: sponsorship, paid tiers, paid API, and whether a nonprofit-run service counts. **Recommendation: keep NC text out of the core corpus.** `LAWYER` if ever wanted. |
| `CC-BY-NC-ND` | No commercial use and no derivatives (seen on a 2026 Spanish Tanakh). | Exclude. |
| `unknown` / empty / missing | Sefaria: treat as CC-BY-NC. | Exclude from the store unless a human clears it. Many English translations of famous works (e.g. Mishnah Berurah Feldheim) are `unknown`. |
| `Copyright*` | All rights reserved. | Exclude. Do not store, embed or quote beyond what law independently allows. `LAWYER` for fair use or fair dealing questions. |

Two further cautions:
- **License vs. ToS sentence:** see §1.3. A written clarification from Sefaria would remove the ambiguity.
- **Sefaria's PD/CC labels are Sefaria's assertions about upstream rights.** Sefaria states texts with no license "have not yet had their copyright status verified". That implies there is no warranty either way.

---

## 4. Live API sampling (2026-12-13)

`GET /api/v3/texts/{ref}?version=source&version=translation` returned default versions plus `available_versions`. Below are the available versions per ref with `language` as returned (note `language: "en"` is used for French/German/etc. translations too; the real language is in `actualLanguage` and the `[xx]` suffix).

### 4.1 Genesis 1:1 (52 versions available; permissive ones shown)

| Lang | versionTitle | license | Notes |
|---|---|---|---|
| he | Tanach with Ta'amei Hamikra | Public Domain | versionSource http://www.tanach.us/Tanach.xml; tanach.us states "All biblical Hebrew text, in any format, may be viewed or copied without restriction" (https://www.tanach.us/Tanach.xml?Genesis); its License.html was not read. |
| he | Tanach with Text Only / Tanach with Nikkud | Public Domain | same family |
| he | Miqra according to the Masorah (MAM) | CC-BY-SA | the API's `version=source` default; contains `<big>` tags |
| he | Miqra Mevoar, trans. and edited by David Kokhav, Jerusalem 2020 | `PD` | variant string; unusual for a 2020 work, so check |
| en | The Holy Scriptures: A New Translation (JPS 1917) | Public Domain | source opensiddur.org |
| en | Metsudah Chumash 2009 | CC-BY | |
| en | The Rashi chumash by Rabbi Shraga Silverstein | CC-BY | |
| en | Modernized Tanakh (based on JPS 1917), Adam Cohn | CC-BY | |
| en | Jewish English Torah | CC-BY-SA | |
| en | Sefaria Community Translation [es]/[pt] | unknown | |
| en | THE JPS TANAKH: Gender-Sensitive Edition (default translation) | CC-BY-NC | has footnote HTML |
| en | The Contemporary Torah, JPS 2006; Koren Jerusalem Bible; Tanakh JPS | CC-BY-NC | |
| en | Everett Fox (Schocken); Kehot Chumash | `Copyright: Schocken`, `Copyright: Chabad House Publications` | |
| en | Tanaj Español, 2026 | CC-BY-NC-ND | |
| (many) | Bible du Rabbinat 1899 [fr], Wohlgemuth 1899 [de], Hirsch [de], Luzzatto 1872 [it], Cylkow [pl], Zamenhof [eo], Zunz [de] | Public Domain | other-language PD translations exist |

### 4.2 Mishnah Berakhot 1:1 (14 versions)

| Lang | versionTitle | license |
|---|---|---|
| he | **Kehati Mishna; Jerusalem, 2016 (the default!)** | **Copyright** |
| he | Mishnah, ed. Romm, Vilna 1913 (digitizedBySefaria) | Public Domain |
| he | Mishnah based on the Kaufmann manuscript, ed. Dan Be'eri | `PD` |
| he | Torat Emet 357 | CC-BY-NC |
| en | Mishnah Yomit by Dr. Joshua Kulp | CC-BY |
| en | The Mishna with Obadiah Bartenura by Rabbi Shraga Silverstein | CC-BY |
| en | Eighteen Treatises from the Mishna (sacred-texts.com) | Public Domain |
| en | Open Mishnah | CC-BY-SA |
| en | William Davidson Edition - English (the default) | CC-BY-NC |
| en | Mischnajot (Berlin 1887-1933) [de], Talmud Bavli German (Goldschmidt 1929) [de], Schwab [fr] | Public Domain |

### 4.3 Berakhot 2a:1 (Bavli, 8 versions)

| Lang | versionTitle | license |
|---|---|---|
| he | William Davidson Edition - Vocalized Aramaic (default) / - Aramaic | CC-BY-NC |
| he | Wikisource Talmud Bavli | CC-BY-SA |
| en | William Davidson Edition - English (Steinsaltz/Koren Noé; default) | CC-BY-NC |
| en | Tractate Berakot by A. Cohen, Cambridge University Press, 1921 (digitizedBySefaria) | Public Domain |
| en | Sefaria Community Translation | CC0 |
| en | Talmud Bavli German, Goldschmidt 1929 [de] | Public Domain |
| en | Publicado em 5784, Saymon Pires da Silva [pt] | unknown |

No PD Hebrew/Aramaic Vilna text was available for this ref. Per-tractate coverage was **not** surveyed (only Berakhot).

### 4.4 Jerusalem Talmud Berakhot 1:1:1 (7 versions)

Hebrew/English Guggenheimer (De Gruyter 1999-2015): **CC-BY**. Hebrew "Mechon-Mamre" and "Venice Edition": `unknown`. English Schwab [fr] PD; Sefaria Community Translation CC0.

### 4.5 Midrash

- Bereshit Rabbah 1:1: Hebrew "Midrash Rabbah -- TE" CC-BY-NC; Hebrew Wikisource CC-BY-SA; English **The Sefaria Midrash Rabbah, 2022 CC-BY** (digitizedBySefaria); English Soncino/Freedman `unknown`; German translation (Der Midrasch Bereschit Rabba) labelled PD.
- Midrash Tanchuma (from export survey): Hebrew "Midrash Tanchuma -- Torat Emet" labelled `Public Domain` (note: other Torat Emet files are CC-BY-NC, so check); Hebrew Tsel `unknown`; English Berman CC-BY; Townsend CC-BY; Feuer CC-BY; Community CC0.
- Sifrei Devarim: Hebrew Finkelstein JTS 1969 CC-BY, Sefaria Vocalized CC0, Sifrei Devarim Hebrew PD; English Silverstein CC-BY, Jaffee 2015 CC-BY-NC.

### 4.6 Rishonim

- Rashi on Genesis 1:1:1: Hebrew and English Rosenbaum-Silbermann 1929-34 **PD**; Metsudah 2009 CC-BY; Wikisource Mikraot Gedolot CC-BY-SA; "On Your Way" (Hebrew) PD.
- Ramban on Genesis (export survey): Hebrew "On Your Way" PD, Sefaria Vocalized Edition CC0; English Chavel's translation **CC-BY** (Charles Chavel's translation), Feuer CC-BY, Metsudah CC-BY, others `unknown`.
- Rashi/Tosafot/Rif on Berakhot, Rambam on Mishnah Berakhot: Hebrew Vilna edition **PD**; English Community CC0 (Tosafot Buckler CC-BY).
- Teshuvot haRashba I: Hebrew Wien 1812 PD (Bnei Brak 1958 `unknown`); English Responsa Anthology CC-BY, Community CC0. Teshuvot HaRambam: Hebrew Leipzig 1859 PD; English Responsa Anthology CC-BY.
- Sefer HaChinukh: Hebrew Minchat Chinuch Vilna 1923 PD; Sefaria Vocalized CC0; English Nataf (Sefaria 2018) CC0.
- Kuzari: Hebrew Project Ben-Yehuda CC-BY-SA; English Hirschfeld 1905 PD; Community CC0.

### 4.7 Mishneh Torah (Foundations of the Torah 1:1; 11 versions)

| Lang | versionTitle | license |
|---|---|---|
| he | Torat Emet 363 (the default) | CC-BY-NC |
| he | Wikisource Mishneh Torah | CC-BY-SA |
| en | Touger, Moznaim (default) | CC-BY-NC |
| en | Glazer 1927 (digitizedBySefaria) | Public Domain |
| en | Hyamson 1937-1949 (digitizedBySefaria) | Public Domain (**RABBI/LAWYER: 1937-49 publication, check**) |
| en | Soloweyczik, London 1863; Mandelstamm 1851 | Public Domain |
| en | Wikisource Mishneh Torah | CC-BY-SA |
| en | Birnbaum 1967 | unknown |

Hebrew side has no PD/CC0/CC-BY option, only CC-BY-NC or CC-BY-SA. (The related site Mechon Mamre is not usable; §7.)

### 4.8 Tur, Shulchan Arukh and commentaries

| Item | Lang | versionTitle | license |
|---|---|---|---|
| Tur OC 1:1 | he | Orach Chaim, Vilna, 1923 (digitizedBySefaria) | Public Domain |
| | he | Warsaw 1861 (digitized) / OnYourWay | Public Domain |
| | en | Sefaria Community Translation | CC0 |
| Shulchan Arukh OC 1:1 | he | Maginei Eretz: Shulchan Aruch Orach Chaim, Lemberg, 1893 | Public Domain |
| | he | Torat Emet 363 | CC-BY-NC |
| | en | Translated by Jay Dinovitser (shulchanarach.com) | unknown |
| | en | "Mishnah Berurah", "Shulchan Arukh, Orach Chayim temp", Spanish/French/Portuguese | unknown |
| Beit Yosef (Orach Chaim 1:1) | he | Tur Orach Chaim, Vilna 1923 | Public Domain |
| Darkhei Moshe | he | Tur OC/YD/EH/CM Vilna 1923; Fürth 1760 | PD; Fürth 1760 `unknown` |
| Magen Avraham 1:1 | he | "Magen Avraham" | Public Domain |
| | he | Dyhernfurth 1692 | unknown |
| | en | Sefaria Community Translation | CC0 |
| Turei Zahav OC | he | Maginei Eretz Lemberg 1893 | Public Domain |
| Ba'er Hetev OC | he | Torat Emet 357 | **CC-BY-NC** |
| | en | Community | CC0 |
| Kaf HaChayim OC | he | Kaf Hachayim OC vols I-IV and V-VIII, Jerusalem 1910-1933 | Public Domain |
| | he | Kol Yaakov References | unknown |
| | en | Community | CC0 |
| Mishnah Berurah 1:1 | he | Wikitext (he.wikisource) | **unknown** |
| | he | On Your Way (tora.ws) | PD, but starts at Mishnah Berurah 187, not available at 1:1 (API `warnings` code 101) |
| | he | eu5 text; Amud Yomi | unknown |
| | en | Sefaria Community Translation | CC0 |
| | en | Feldheim, Waingortin, Amud Yomi, "English" (translate.google.com), etc. | unknown |
| Siftei Kohen (Shakh) YD | he | Lemberg 1888 | Public Domain |
| | en | Community | CC0 |
| | en | Schwartz 2019 | unknown |
| Aruch HaShulchan | he | Vilna 1923-29 | Public Domain |
| | he | Wikisource OC/YD | CC-BY-SA |
| | he | other scans | unknown |
| | en | Roman, HUC 1975 (Hupah veKiddushin) | CC-BY |
| | en | Wikisource | CC-BY-SA |
| | en | Community | CC0 |
| Shulchan Arukh HaRav | he | Kehot (plain and vocalized) | CC-BY-NC |
| | en | Community | CC0 |
| Ben Ish Hai | he | Jerusalem 1898; Wikisource | Public Domain |
| | en | Wikisource translation | CC-BY-SA |
| | en | Community | CC0 |
| | en | Spanish/Portuguese | unknown |
| Responsa of Rema | he | Warsaw 1883 | Public Domain |

**Rema (Ashkenazic glosses)** are not a separate book on Sefaria: they are inline in the Hebrew Shulchan Arukh text inside `<small>` tags starting with `הגה` (observed in `Shulchan Arukh OC 1:1`). **Sephardic vs Ashkenazic weighting must therefore be done by parsing `<small>` or by comparing to the Beit Yosef / Kaf HaChayim / Ben Ish Chai sources**, not by a book selector.

The raw HTML of the SA OC 1:1 Hebrew also contains `<i data-commentator="..." data-order="..."></i>` markers (some malformed, e.g. `data-commentator=Mishnah Berurah" data-label=...` with an unbalanced quote). Strip with `return_format=text_only` or sanitise carefully.

---

## 5. Hebrew vs English availability, quick map

| Corpus | Best permissive Hebrew/Aramaic | Best permissive English |
|---|---|---|
| Tanakh | Ta'amei Hamikra, Text Only, Nikkud (PD) | JPS 1917 (PD); Metsudah, Silverstein (CC-BY) |
| Mishnah | Romm Vilna 1913 (PD) | Kulp (CC-BY); Silverstein-Bartenura (CC-BY) |
| Bavli | Wikisource (CC-BY-SA) only; Steinsaltz/WD is NC | Cohen 1921 Berakhot (PD); Community CC0 (partial?) |
| Yerushalmi | Guggenheimer (CC-BY) | Guggenheimer (CC-BY) |
| Rabbah | Wikisource (CC-BY-SA) | Sefaria Midrash Rabbah 2022 (CC-BY) |
| Rashi/Tosafot/Rif/Rambam-on-Mishnah | Vilna (PD) | Community CC0 (partial?) |
| Mishneh Torah | Wikisource (CC-BY-SA) | Glazer 1927 (PD) |
| Tur/Beit Yosef/Darkhei Moshe | Vilna 1923 (PD) | Community CC0 |
| Shulchan Arukh OC (+Rema) | Lemberg 1893 (PD) | none permissive verified |
| Magen Avraham, Turei Zahav, Kaf HaChayim, Ben Ish Chai | PD (see above) | Community CC0 |
| Mishnah Berurah | none permissive at 1:1 | Community CC0 |
| Aruch HaShulchan | Vilna 1923-29 (PD) | Roman 1975 (CC-BY, Hilkhot Chuppah only) |

Coverage of "Sefaria Community Translation" is partial for most books (the API `firstSectionRef` / actual hits vary). Segment-level availability must be tested per ref. Only the refs in §10 were tested.

---

## 6. Responsa, modern works and contemporary poskim

Verified by title search of the Sefaria TOC (2026-12-13):
- **Not in the Sefaria index:** Yalkut Yosef, Yabia Omer (no titles matching "Yalkut Yosef"/"Yabia"/"Ovadia"), and a full Igrot Moshe.
- **Igrot Moshe excerpts** exist inside "Care of the Critically Ill" (Hebrew `Iggerot Moshe, New York, 1985` CC-BY; English Tendler translation CC-BY). These are excerpts included under the publisher/translator's grant, not the whole work. A web search result (https://traditiononline.org/?p=22888) discusses Iggerot IP/copyright; its content was not read, so the copyright status of the full Igrot Moshe is **UNVERIFIED**.
- **Classical responsa on Sefaria** (Teshuvot haRashba, HaRambam, Rema, Chatam Sofer, Noda BiYehudah, Rabbi Akiva Eiger, etc.): Hebrew editions mostly PD (19th century or earlier); some modern re-typings `unknown`; English translations a mix of CC-BY/CC0/unknown.
- **Modern works on Sefaria with publisher permission (all fetched via export Range requests):**

| Work | license seen |
|---|---|
| Peninei Halakhah (Berakhot, Prayer, Shabbat), Har Bracha | Hebrew and English CC-BY-NC; Community Berakhot English CC0 |
| Mishpetei Uziel | Hebrew CC-BY-NC |
| Nishmat HaBayit (Maggid 2017), Sefer Puah, Responsa Benei Banim (Henkin), Rabbinic Authority I, She Is Life (2025) | CC-BY-NC |
| Gray Matter (Jachter) | CC-BY |
| B'Mareh HaBazak (Eretz Hemdah) | Hebrew CC-BY; English Community CC0 |
| Contemporary Halakhic Problems (Bleich) | English `unknown`; Community CC0 |
| Jewish Legal Writings by Women | missing field |
| Collected Responsa in Wartime | Public Domain (**surprising; check**) |

**Contemporary poskim (living or died in the last ~70 years: e.g. Rav Ovadia Yosef, Rav Moshe Feinstein, Rav Elyashiv, Rav Kook-era and later, Rav Soloveitchik, Rav Aviner, Rav Lau, Rav Schachter, Rav Mordechai Eliyahu) are almost certainly in copyright. Position: no ingestion, no embedding, no reproduction beyond a minimal, attributed quotation that a lawyer has cleared; otherwise only a link and a citation ("see Yabia Omer vol. 3 OC 12"), plus a "ask your own rabbi" handoff.** If MyRabbi wants this material, ask the publisher/author's institution (e.g. Yad HaRav Ovadia, Machon Yerushalayim, Feinstein estate, Har Bracha, Eretz Hemdah) for written permission. Copyright terms differ by jurisdiction (Israel and many countries: life + 70; US: publication-date rules). `LAWYER`.

Community-specific customs sources (e.g. Chabad minhagim, Yemenite, Moroccan, Ashkenazic communities' local takkanot): the only ones seen on Sefaria are Chabad (Shulchan Arukh HaRav, Tanya Kehot: CC-BY-NC), Ben Ish Chai (Baghdadi; PD Hebrew), Kaf HaChayim (Aleppo/Jerusalem Sephardic; PD Hebrew). Community-specific works generally have a publisher/community owner. Ask the community before use. `RABBI`.

---

## 7. Other sources

Only terms I actually read are stated.

| Source | Verified status (2026-12-13) |
|---|---|
| **Project Ben-Yehuda** (https://benyehuda.org/page/about) | Page states: all works may be read, printed, downloaded, studied and taught; works tagged "נחלת הכלל" (public domain) "may be used for any use, including commercial"; works tagged "מוגש ברשות פרסום" are published with explicit rights-holder permission and need further permission beyond personal/research use. Israeli copyright expires 70 years after the end of the author's death year (as stated on that page). It links an API page (https://benyehuda.org/api, only 237 chars of non-script text retrieved; terms **UNVERIFIED**). Use only PD-tagged items. Sefaria already carries some PBY text (e.g. Kuzari, CC-BY-SA). |
| **Hebrew Wikisource** (https://he.wikisource.org/wiki/ויקיטקסט:זכויות_יוצרים) | Contributions are CC-BY-SA 4.0 (+ GNU FDL) per its copyright page. Sefaria's `Wikisource ...` versions are labelled CC-BY-SA. Underlying source texts' copyright is a separate question. Share-alike applies (see §3). |
| **Mechon Mamre** (https://www.mechon-mamre.org/copy.htm) | **Not freely licensable.** Page says: "All of the material in this site is copyrighted", claims copyright even in Bible text, "You may use materials from this site only for your private study and teaching, not for publishing in any form, including any Web site", short quotations are allowed in other works, "Any other use requires written permission". Do not ingest. The homepage's "free to use, subject to our copyright" line points to the same restrictions. Sefaria's own "Mechon-Mamre" Yerushalmi version is `unknown`. |
| **HebrewBooks.org** | **UNVERIFIED.** The site returned a Cloudflare 403 to automated fetch and a web search found no terms page. It hosts scans of mostly older books, many still in copyright. Do not scrape. Treat as link-only. |
| **Otzar HaChochma** | **UNVERIFIED / not researched.** Commercial subscription library; assume no reuse. |
| **Open Siddur** | **UNVERIFIED** (its license page was not retrieved). Sefaria's JPS 1917 version cites opensiddur.org as source. Secondary sources said Open Siddur treats Mechon Mamre as non-free. |
| **Sefaria's other datasets** | Links dataset: CC-BY 4.0 (developer docs). Sefaria also exposes topics, calendars, and the Linker, but their licenses were not separately verified. `links/links*.csv` (13 files, largest ~35 MB) is the bulk form. |
| **tanach.us** | States "All biblical Hebrew text, in any format, may be viewed or copied without restriction" (https://www.tanach.us/Tanach.xml?Genesis). Its License.html page was not read. |

---

## 8. Decision table

Legend: "Store" = may keep a local copy of the text. "Quote" = may reproduce a short quotation verbatim in a WhatsApp reply with attribution. "Index" = may chunk/embed/search. Confidence is about my reading of the *label*, not of the underlying law. Every "yes" for PD/CC is conditional on the Sefaria label being right and on the §1.3 ToS question.

| Corpus | Source / version | Lang | License (Sefaria label) | Store? | Quote? | Index/embed? | Confidence | Needs human review |
|---|---|---|---|---|---|---|---|---|
| Tanakh | Tanach with Ta'amei Hamikra / Text Only / Nikkud (tanach.us) | he | Public Domain | Yes | Yes | Yes | High | none beyond general |
| Tanakh | MAM | he | CC-BY-SA | Yes with attribution | Yes with attribution | Probably; SA scope unclear | Medium | LAWYER: SA and embeddings/derived text |
| Tanakh | JPS 1917 | en | Public Domain | Yes | Yes | Yes | High | none |
| Tanakh | Metsudah / Silverstein / Modernized Tanakh | en | CC-BY | Yes | Yes with credit | Yes with credit | High | attribution wording |
| Tanakh | JPS 2006/2023, Koren, Gender-Sensitive | en | CC-BY-NC | Only if non-commercial forever | Same | Same | Medium | LAWYER; exclude by default |
| Tanakh | Fox, Kehot, any `Copyright*` | en | Copyright | No | No (beyond fair use) | No | High | LAWYER |
| Mishnah | Romm Vilna 1913 | he | Public Domain | Yes | Yes | Yes | High | none |
| Mishnah | Kehati | he | Copyright | No | No | No | High | n/a |
| Mishnah | Kulp (Mishnah Yomit) / Silverstein-Bartenura | en | CC-BY | Yes | Yes with credit | Yes | High | attribution wording |
| Mishnah | Open Mishnah | en | CC-BY-SA | Yes with attribution | Yes | SA scope unclear | Medium | LAWYER |
| Bavli | William Davidson / Steinsaltz-Koren Noé | he, en | CC-BY-NC | Only if non-commercial forever | Same | Same | High on label | LAWYER; exclude by default |
| Bavli | Wikisource Talmud Bavli | he | CC-BY-SA | Yes with attribution | Yes | SA scope unclear | Medium | LAWYER |
| Bavli | Cohen 1921 (Berakhot) | en | Public Domain | Yes | Yes | Yes | Medium-High | LAWYER/RABBI: confirm 1921 status and per-tractate coverage |
| Bavli | Community Translation | en | CC0 | Yes | Yes | Yes | Medium | RABBI: quality; LAWYER: derivation from an NC source? |
| Yerushalmi | Guggenheimer | he, en | CC-BY | Yes | Yes with credit | Yes | Medium | attribution wording; check completeness |
| Midrash Rabbah | Sefaria Midrash Rabbah 2022 | en | CC-BY | Yes | Yes with credit | Yes | High | none |
| Midrash Rabbah | Torat Emet | he | CC-BY-NC | Exclude | | | | |
| Midrash Rabbah | Wikisource | he | CC-BY-SA | Yes with attribution | Yes | SA unclear | Medium | LAWYER |
| Tanchuma | Torat Emet (labelled PD) | he | Public Domain (suspicious) | Yes (flag) | Yes | Yes | Low-Medium | verify; other Torat Emet files are NC |
| Tanchuma | Berman/Townsend/Feuer | en | CC-BY | Yes | Yes with credit | Yes | High | none |
| Rishonim | Rashi (Rosenbaum-Silbermann 1929-34) | he, en | Public Domain | Yes | Yes | Yes | Medium-High | LAWYER: 1929-34 translation under non-US law |
| Rishonim | Rashi/Tosafot/Rif/Rambam on Mishnah (Vilna) | he | Public Domain | Yes | Yes | Yes | High | none |
| Rishonim | Ramban (On Your Way / Sefaria Vocalized) | he | PD / CC0 | Yes | Yes | Yes | High | none |
| Rishonim | Chavel Ramban translation | en | CC-BY | Yes | Yes with credit | Yes | Medium | verify rights holder authorisation |
| Mishneh Torah | Wikisource | he | CC-BY-SA | Yes with attribution | Yes | SA unclear | Medium | LAWYER |
| Mishneh Torah | Torat Emet; Touger | he; en | CC-BY-NC | Exclude by default | | | | |
| Mishneh Torah | Glazer 1927 | en | Public Domain | Yes | Yes | Yes | High | none |
| Mishneh Torah | Hyamson 1937-49 | en | Public Domain | Yes (flag) | Yes | Yes | Medium | LAWYER/RABBI: copyright renewal or non-US status |
| Tur / Beit Yosef / Darkhei Moshe | Vilna 1923 | he | Public Domain | Yes | Yes | Yes | High | none |
| Tur et al. | Community Translation | en | CC0 | Yes | Yes | Yes | Medium | RABBI: quality |
| Shulchan Arukh OC (+Rema inline) | Lemberg 1893 | he | Public Domain | Yes | Yes | Yes | High | RABBI: text edition quality; Rema in `<small>` |
| SA English | Dinovitser; others | en | unknown | No | No | No | High | n/a |
| Magen Avraham, Turei Zahav, Siftei Kohen | Lemberg/"Magen Avraham" | he | Public Domain | Yes | Yes | Yes | Medium-High | check edition per ref |
| Ba'er Hetev | Torat Emet | he | CC-BY-NC | Exclude | | | | |
| Kaf HaChayim | Jerusalem 1910-33 | he | Public Domain | Yes | Yes | Yes | Medium-High | LAWYER: Hebrew edition text published 1910-33; check |
| Mishnah Berurah | Wikitext (Wikisource) | he | unknown (treat as NC) | No | No | No | High | clarify rights; Wikisource text likely CC-BY-SA but Sefaria says unknown |
| Mishnah Berurah | On Your Way | he | Public Domain, partial from 187 | Yes where present | Yes | Yes | Medium | check coverage per siman |
| Mishnah Berurah | Community Translation | en | CC0 | Yes | Yes | Yes | Medium | RABBI: partial; quality |
| Aruch HaShulchan | Vilna 1923-29; Wikisource | he | PD; CC-BY-SA | Yes | Yes | Yes (SA for Wikisource) | Medium-High | same as above |
| Ben Ish Chai | Jerusalem 1898; Wikisource | he | Public Domain | Yes | Yes | Yes | Medium-High | none |
| Ben Ish Chai | Wikisource trans. | en | CC-BY-SA | Yes with attribution | Yes | SA unclear | Medium | LAWYER |
| Shulchan Arukh HaRav, Tanya | Kehot | he, en | CC-BY-NC | Exclude | | | | |
| Responsa (pre-1900) | Rashba, Rambam, Rema, Chatam Sofer, etc. Hebrew old prints | he | Public Domain | Yes | Yes | Yes | Medium-High | per-edition check |
| Responsa English | Responsa Anthology (Sefaria) | en | CC-BY | Yes | Yes with credit | Yes | Medium | attribution |
| Modern works on Sefaria | Peninei Halakhah, Mishpetei Uziel, Nishmat HaBayit, etc. | he, en | CC-BY-NC | Exclude by default | | | | `LAWYER` + publisher |
| Modern works on Sefaria | Gray Matter; B'Mareh HaBazak Hebrew | en; he | CC-BY | Yes with credit | Yes | Yes | Medium | check scope of grant |
| Contemporary poskim | Yabia Omer, Yalkut Yosef, Igrot Moshe (full), living authors | he | Copyright (not on Sefaria) | **No** | **No** (link/cite only) | **No** | High that it is in copyright | Get written permission |
| Mechon Mamre | any | he, en | Copyright, private study only | No | Only short quotation per site terms | No | High | n/a |
| HebrewBooks / Otzar HaChochma | any | he | UNVERIFIED | No | No | No | n/a | UNVERIFIED |
| Project Ben-Yehuda | PD-tagged works | he | נחלת הכלל | Yes | Yes | Yes | High | verify each work's tag |
| Hebrew Wikisource | any | he | CC-BY-SA | Yes with attribution | Yes | SA unclear | Medium | LAWYER |

Short-quotation point: for PD/CC0/CC-BY a short attributed quote is straightforward. For CC-BY-SA a verbatim quote with credit and license link is the low-risk path, but "adaptation" scope for derived content is `LAWYER`. For NC/unknown/Copyright the safe default is "link only, do not store".

---

## 9. Practical consequences for MyRabbi design (not legal advice)

1. **Fail-closed loader.** Allow only `{Public Domain, PD, CC0, CC-BY}` into the core corpus. Put `CC-BY-SA` in an isolated, droppable "SA" partition. Reject everything else, including `unknown`, empty, and missing.
2. **Pin versions explicitly** (`language|versionTitle`) and verify the returned `versions[0].license` against the allowlist at fetch time. Never call `version=source|primary|translation|all` for corpus building.
3. **Prefer Sefaria-Export for bulk** and the live API only for single-ref, cached lookups. Keep a `corpus.lock.json` with generation/md5/SHA-256.
4. **Store attribution metadata per segment:** `ref`, `versionTitle`, `versionSource`, `license`, `license_normalised`, retrieval date, and the Sefaria export `last_export` timestamp.
5. **Text hygiene:** API/export `text` may be a string or a nested list of strings. It contains HTML (`<b>`, `<i>`, `<big>`, `<small>`, `<sup class="footnote-marker">`, `<i class="footnote">`, `<br>`, and `<i data-commentator=...>` markers, some malformed). Use `return_format=text_only` for plain text (verified to strip `<big><strong>`), or sanitise; keep the original for fidelity when needed.
6. **Reply template:** quote the segment, cite `ref + versionTitle + license + "via Sefaria.org"`, and a "not a halakhic ruling, ask your rabbi" line (consistent with Sefaria's ToS stance on halakhic decision-making).
7. **Do not use** Sefaria name/logo in the product name or branding without written consent.

---

## 10. Proof-of-concept corpus (all PD / CC0 / CC-BY, all verified live on 2026-12-13)

Fetch each URL with a 2 s delay, a descriptive User-Agent, and verify `versions[0].license` and `versions[0].versionTitle` match. URL-encode the `version` value (`|` -> `%7C`, spaces -> `%20`, `'` -> `%27`). Base: `https://www.sefaria.org/api/v3/texts/`. The recommended suffix is `&return_format=text_only` for plain text (omit for original HTML).

| # | Ref (path) | `version` param | Expected license | Expected content start (verified) |
|---|---|---|---|---|
| 1 | `Genesis.1.1` | `hebrew\|Tanach with Ta'amei Hamikra` | Public Domain | `בְּרֵאשִׁ֖ית בָּרָ֣א אֱלֹהִ֑ים ...` (65 chars) |
| 2 | `Genesis.1.1` | `english\|The Holy Scriptures: A New Translation (JPS 1917)` | Public Domain | "In the beginning God created the heaven and the earth." |
| 3 | `Mishnah_Berakhot.1.1` | `hebrew\|Mishnah, ed. Romm, Vilna 1913` | Public Domain | `מאימתי קורין את שמע בערבית...` (470 chars) |
| 4 | `Mishnah_Berakhot.1.1` | `english\|Mishnah Yomit by Dr. Joshua Kulp` | CC-BY (credit Kulp, link the license) | "From what time may one recite the Shema in the evening?..." |
| 5 | `Berakhot.2a.1` | `english\|Tractate Berakot by A. Cohen, Cambridge University Press, 1921` | Public Domain | "From what time may the Shema' be read in the evening?..." (Mishnah portion of the daf) |
| 5b (optional, SA partition) | `Berakhot.2a.1` | `hebrew\|Wikisource Talmud Bavli` | CC-BY-SA | `מתני׳ מאימתי קורין את שמע בערבין...` |
| 6 | `Mishneh_Torah,_Foundations_of_the_Torah.1.1` | `english\|Mishnah Torah, Yod ha-hazakah, trans. by Simon Glazer, 1927` | Public Domain | "The foundation of foundations and firmest pillar of all wisdom is, To know that there is a First Being..." |
| 6b (optional, SA partition) | same ref | `hebrew\|Wikisource Mishneh Torah` | CC-BY-SA | `יסוד היסודות ועמוד החכמות...` |
| 7 | `Shulchan_Arukh,_Orach_Chayim.1.1` | `hebrew\|Maginei Eretz: Shulchan Aruch Orach Chaim, Lemberg, 1893` | Public Domain | `<b>דין השכמת הבוקר...` with Rema gloss in `<small>` (2,283 chars raw) |
| 8 | `Magen_Avraham.1.1` | `hebrew\|Magen Avraham` | Public Domain | `שיהא הוא מעורר השחר...` (91 chars) |
| 9 | `Mishnah_Berurah.1.1` | `english\|Sefaria Community Translation` | CC0 | "In order to serve his Creator - Because for this was man created..." (733 chars). **No permissive Hebrew exists at this ref.** |
| 10 | `Tur,_Orach_Chayim.1.1` | `hebrew\|Orach Chaim, Vilna, 1923` | Public Domain | begins with commentator markers, then `יהודה בן תימא אומר...` (5,748 chars raw) |
| 10b | `Tur,_Orach_Chayim.1.1` | `english\|Sefaria Community Translation` | CC0 | "Judah ben Tema says: 'Be as strong as a leopard...'" |
| 11 (optional, list-typed) | `Kaf_HaChayim_on_Shulchan_Arukh,_Orach_Chayim.1.1` | `hebrew\|Kaf Hachayim, Orach Chayim vol. I-IV, Jerusalem 1910-1933` | Public Domain | text is a **list** of strings: `["<b>א) [סעיף א'] יתגבר כארי וכו' </b>..."` |
| 12 (optional, list-typed) | `Beit_Yosef,_Orach_Chayim.1.1` | `hebrew\|Tur Orach Chaim, Vilna, 1923` | Public Domain | list: `["יהודה בן תימא אומר הוי עז כנמר וכו' ..."` |

Example (row 1):
`https://www.sefaria.org/api/v3/texts/Genesis.1.1?version=hebrew%7CTanach%20with%20Ta%27amei%20Hamikra&return_format=text_only`

Sanity-check notes from the run:
- Rows 1-10b all returned HTTP 200 with `warnings: []`, except the one failed test noted below.
- `hebrew|On Your Way` for `Mishnah_Berurah.1.1` returned `warnings` code 101 (version not present at that ref), so it is not in the PoC.
- The segment shapes differ: rows 1-9 are strings; rows 11-12 are lists. The loader must handle both.
- Plain-API attribution strings to store per row: `versionTitle`, `versionSource`, `license`.
- Equivalent bulk path: `json/Tanakh/Torah/Genesis/Hebrew/Tanach with Ta'amei Hamikra.json` (generation `1796096782604577`) etc. in `gs://sefaria-export`. Rows 5 and 10 correspond to `json/Talmud/Bavli/Seder Zeraim/Berakhot/English/Tractate Berakot by A. Cohen, Cambridge University Press, 1921.json` and a Tur file under `json/Halakhah/Tur/...` (path not checked).

---

## 11. Open questions for human review

1. **LAWYER: ToS vs. CC.** Does Sefaria's ToS sentence on commercial use override the per-text licenses? Get written confirmation from developers@sefaria.org of the intended reading, and whether a possible future paid tier or donations count as "commercial".
2. **LAWYER: share-alike scope.** Is a chunked/embedded/paraphrased CC-BY-SA corpus (MAM, Wikisource Talmud/Mishneh Torah/Rabbah) an "adaptation"? Is a bot reply that quotes it? Decide whether to keep SA out entirely (simplest) or in a partition.
3. **LAWYER: PD labels.** Confirm PD status for items with 20th-century dates: Cohen 1921 (UK, Cambridge), Rosenbaum-Silbermann 1929-34, Glazer 1927, Hyamson 1937-49, Kaf HaChayim 1910-33 print, Vilna 1923 editions, Responsa in Wartime. Decide jurisdictions (US, Israel, UK, EU).
4. **LAWYER: NC strategy.** Is it acceptable to hold NC text (William Davidson Talmud, Torat Emet, Peninei Halakhah, Kehot) while MyRabbi is free, and to purge on monetisation? Probably easier to avoid.
5. **LAWYER: Sefaria Community Translation CC0 of copyrighted works** (e.g. Steinsaltz on Berakhot, Peninei Halakhah Berakhot). Is a CC0 label on a derivative translation of an NC/Copyright work reliable?
6. **LAWYER: attribution and branding.** Exact attribution strings, and whether to use Sefaria's "powered by" badge (and whether MyRabbi qualifies; Sefaria curates at its discretion).
7. **RABBI: edition quality.** Is Lemberg 1893 "Maginei Eretz" an acceptable SA text, with Rema glosses in-line only? Does the Wikisource Talmud match Vilna? Is a partial CC0 community translation of Mishnah Berurah acceptable to quote?
8. **RABBI: community customs.** How to handle Sephardic vs Ashkenazic vs Chabad vs Yemenite positions when permissive text exists mostly for Ashkenazic/classical sources (SA+Rema, Magen Avraham, Aruch HaShulchan) and only partially for Sephardic (Kaf HaChayim, Ben Ish Chai, Beit Yosef)?
9. **RABBI/LAWYER: contemporary poskim.** Permission route for Yalkut Yosef/Yabia Omer/Igrot Moshe/Peninei Halakhah, or accept "link and cite only".
10. **Operational:** record Sefaria-Export `generation`+`md5` pins, decide refresh cadence (monthly), mirror policy, and verify whether GCS keeps old generations (UNVERIFIED).
11. **Coverage survey not done:** per-tractate Bavli, per-siman Mishnah Berurah, per-chapter Mishneh Torah. Only the refs in §10 were tested.

## 12. Claims I could not verify (all marked UNVERIFIED above)

- HebrewBooks.org terms (Cloudflare 403) and Otzar HaChochma terms (not researched). Open Siddur license page (not retrieved).
- Project Ben-Yehuda API/data-dump terms (only the about page and its public-domain statement were read).
- Sefaria Help Center article text (403); read only via the Sefaria sheet 228381 and developer docs.
- Whether Sefaria-Export keeps older GCS object generations.
- That the Sefaria API will remain free, and any numeric rate limit (none published).
- William Davidson / Koren original license instrument (only the Sefaria label `CC-BY-NC` and search-result summaries were seen; the Koren blog post was not opened).
- The copyright status of full Igrot Moshe, Yabia Omer and Yalkut Yosef outside Sefaria (inferred, not researched).
- Sefaria Tanach/Talmud texts' underlying provenance claims (e.g. tanach.us License.html not opened).
- The Sefaria badge terms.

---

## 13. Sources consulted (all retrieved 2026-12-13)

- Sefaria developer docs: https://developers.sefaria.org/reference/getting-started (and `.md`), https://developers.sefaria.org/reference/get-v3-texts.md, https://developers.sefaria.org/reference/get-versions.md, https://developers.sefaria.org/reference/get-related.md, https://developers.sefaria.org/docs/usage-of-our-name-and-logo(.md) ("Copyright and Data Use"), https://developers.sefaria.org/docs/general-faq(.md), https://developers.sefaria.org/docs/welcome, https://developers.sefaria.org/docs/index-and-versions.md, https://developers.sefaria.org/docs/the-sefaria-mcp.md, https://developers.sefaria.org/docs/powered-by-sefaria-acceptance-criteria.md, https://developers.sefaria.org/docs/sefaria-export-a-data-puzzle-and-deep-wiki.md, https://developers.sefaria.org/llms.txt
- https://www.sefaria.org/llms.txt
- Sefaria Terms of Use (Google Doc, last updated April 15, 2026): https://docs.google.com/document/d/e/2PACX-1vQHQfHUVMNugNyPyJRucHa9cEU9VUdFD8DAcLFAsUmBORodDmIO2YG85-m01OtF3FUlIgmaSxW_YWSc/pub (embedded at https://www.sefaria.org/terms; the repo template https://raw.githubusercontent.com/Sefaria/Sefaria-Project/master/templates/static/terms.html)
- https://www.sefaria.org/sheets/228381 (via https://www.sefaria.org/api/sheets/228381), "Can I reuse a text I found on Sefaria for my project?"
- https://help.sefaria.org/hc/en-us/articles/18490043237148 (403; seen only via search)
- Sefaria live API (2026-12-13): `/api/v3/texts/...` (Genesis.1.1, Mishnah_Berakhot.1.1, Berakhot.2a.1, Shulchan_Arukh,_Orach_Chayim.1.1, Mishneh_Torah,_Foundations_of_the_Torah.1.1, Tur,_Orach_Chayim.1.1, Rashi_on_Genesis.1.1.1, Mishnah_Berurah.1.1, Jerusalem_Talmud_Berakhot.1.1.1, Bereshit_Rabbah.1.1, Magen_Avraham.1.1, Kaf_HaChayim..., Beit_Yosef...), `/api/texts/versions/Mishnah_Berurah`, `/api/texts/versions/Ben_Ish_Hai`, `/api/related/Genesis.1.1`, `/api/index`
- Sefaria-Export: https://github.com/Sefaria/Sefaria-Export, https://raw.githubusercontent.com/Sefaria/Sefaria-Export/master/README.md, .../LICENSE.md, .../books.json, https://storage.googleapis.com/sefaria-export/last_export.txt, GCS listing https://storage.googleapis.com/storage/v1/b/sefaria-export/o?prefix=json/Tanakh/Torah/Genesis/, and the per-version JSON files read under `https://storage.googleapis.com/sefaria-export/json/...`
- https://github.com/Sefaria/Sefaria-Export-Archive (referenced in the README, not fetched)
- Creative Commons deeds: https://creativecommons.org/licenses/by-nc/4.0/, https://creativecommons.org/licenses/by-sa/4.0/
- tanach.us: https://www.tanach.us/Tanach.xml?Genesis
- Mechon Mamre: https://mechon-mamre.org/ and https://www.mechon-mamre.org/copy.htm
- Project Ben-Yehuda: https://benyehuda.org/page/about and https://benyehuda.org/page/copyright
- Hebrew Wikisource copyright page: https://he.wikisource.org/wiki/ויקיטקסט:זכויות_יוצרים
- Search-result-only context (not opened): https://korenpub.com/blogs/blog/technology-partnership-with-sefaria, https://traditiononline.org/?p=22888, https://sanglorian.github.io/flow/sefaria
