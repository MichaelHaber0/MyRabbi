# Library gaps and lawful alternatives - Phase 3 (section 9)

Status: RESEARCH ONLY. Nothing was ingested, downloaded in bulk, or activated. No account created, no form
submitted, no inquiry sent, no key-requiring API called, no git command run. Access date for every
"VERIFIED" item: **2026-12-16**. Evidence = public web page or public HTTP header/metadata read (Sefaria-Export
objects were read with 2-3 KB `Range` requests for the JSON header only; bucket listings only).
"UNVERIFIED" = not confirmed by a primary page today. Licence labels shown for Sefaria editions are
**provider-asserted** (Sefaria's `license` field), never independently proven.

Rules inherited from CLAUDE.md / SOURCE_POLICY.md: allowlist = Public Domain, CC0, CC-BY; CC-BY-SA, NC,
"unknown", all-rights-reserved stay forbidden. CC-BY-SA collection remains BLOCKED (D-025,
`docs/legal/CCBYSA_AUTHORIZATION.json` = "not-authorized"). Nothing below requires payment.

---------------------------------------------------------------------------------------------------
## 1. Licence spot-check of ingested edition families (25 objects, 24 families)

Method: for each family a Sefaria-Export object was located (`json/<path>/<lang>/merged.json`), the JSON
header (`versionTitle`, `license`, `versionSource`, `digitizedBySefaria`) read by HTTP Range on 2026-12-16,
and compared with `data/library/corpus.lock.jsonl`. Then the upstream provider page named in
`versionSource` was fetched where public.

**Result 1 - label drift vs local lock: none.** All 25 live `license` labels equal the locked labels.
All 25 have a **different GCS generation/md5 than pinned** (expected: the bucket is overwritten monthly -
see existing B-0xx on pin staleness). So pins are stale but labels are stable. (VERIFIED, header reads.)

**Result 2 - label vs upstream/other evidence (discrepancies):**

| # | Family (local label) | Scale in library | Finding | Evidence (URL, 2026-12-16) | Verdict |
|---|---|---|---|---|---|
| D1 | **Friedberg Edition** (Public Domain) | 1,386 usable editions, 47,356 segs, Hebrew commentary under Mishneh Torah | Source portal `https://fjms.genizah.org/` Terms of Use say users shall not use images, data or information on the site "for commercial use of any kind", only personal study/research; transcription copyright "belongs to their respective authors". Directly conflicts with the PD label for what Sefaria ingested (applicability of portal terms to the exported text is UNVERIFIED, but the provenance is not clean). | FJMS portal terms page (public text) | **Recommend precautionary RIGHTS_HOLD** + lawyer / Sefaria written confirmation. Largest single family: high impact. |
| D2 | **Mishnah, ed. Dan Be'eri (Kaufmann MS)** (Public Domain) | 61 usable editions, 4,050 segs | versionSource `https://archive.org/details/MishnaCorrectedKaufman00WHOLE`; archive.org metadata JSON: creator Rabbi Dan Be'eri, date 2017-02-20, `licenseurl` = `http://creativecommons.org/licenses/by-sa/3.0/`; description says the text is the "direct basis" of the Hebrew Wikisource Mishnah and includes corrections/formatting. | `https://archive.org/metadata/MishnaCorrectedKaufman00WHOLE` | **PD label contradicted: CC BY-SA 3.0 -> must be RIGHTS_HOLD** (SA collection is BLOCKED). |
| D3 | Eliyahu Munk, HaChut Hameshulash (CC-BY) | small | Sefaria's 2015 announcement says Urim released it under **CC0**; export label CC-BY (stricter). Harmless (label more conservative). | `https://voices.sefaria.org/sheets/299298` | OK / no action |
| D4 | **Eretz Hemdah, B'Mareh HaBazak** (CC-BY, Hebrew) | 34 usable editions | versionSource `http://www.eretzhemdah.org/ebooks.asp?...` now returns 404; no public licence statement found by search. Grant cannot be re-verified. | direct fetch (404) + search | **UNVERIFIED -> candidate precautionary hold / re-verify via Sefaria** |
| D5 | Hyamson, Mishneh Torah (1937-49) (PD) | several | Hyamson d. 1949-06-09 (Wikipedia, MED); book II posthumous. Life+70 jurisdictions (UK/IL) -> PD; **US status of 1937-49 publications is renewal-dependent: UNVERIFIED**. | `https://en.wikipedia.org/wiki/Michael_Hyamson` (MED) | Keep, but lawyer check on US basis |
| D6 | Metsudah (Davis/Yalkut), Judaica Press (Rosenberg Rashi), JTS Tosefta 2001 (CC-BY) | many | Sefaria states it worked "hand in hand with publishers... including Koren, de Gruyter, and Metsudah - paying millions of dollars to make their existing translations available freely online" (supports Metsudah; names no licence). Silverstein page: "Everything that is available on Sefaria is done so under the CC-BY license" (VERIFIED, supports Silverstein). **No public grant found for Judaica Press/Rosenberg or JTS 2001.** | `https://voices.sefaria.org/sheets/497242`, `https://www.sefaria.org/shraga-silverstein` | Metsudah/Silverstein: provider assertion supported; Judaica Press, JTS: UNVERIFIED |
| D7 | Tanach with Ta'amei Hamikra (PD) | Hebrew Bible | `tanach.us/License.html`: all biblical Hebrew text "may be viewed or copied without restriction", citation requested; states text is not the Westminster Leningrad Codex. Free-use statement; "PD" is Sefaria's gloss. | `https://tanach.us/License.html` | Consistent (permissive; recommend label note "free-use, attribution") |
| D8 | Sefaria Vocalized Edition (CC0, 55 editions) | - | Method of vowelisation not found publicly. | search only | Accuracy flag only (UNVERIFIED provenance) |
| D9 | Language labelling | COVERAGE "English" 719,480 segs | Several non-English translations carry `language=en` in the export (German, French, Polish, Esperanto, e.g. Goldschmidt German Talmud, Schwab French Yerushalmi, Mischnajot German). **Inflates English coverage; a model answering in English from a French/German base is an accuracy risk.** | header reads (`versionTitle` contains `[de]`, `[fr]`, `[pl]`, `[eo]`) | Data-quality bug: filter by `actualLanguage`/title suffix, fix COVERAGE |
| D10 | Soncino / Cohen Minor Tractates 1965 (CC-BY in coverage) | - | Object not found in lock sampling; title-based lookup failed. | - | UNVERIFIED (cannot re-trace) |

Additional context (already known/held): ToratEmet (122 editions, NC-SA) and Gerlitz/Oraita (20) held by
rule; Guggenheimer, Amudei Yerushalayim ("Jerusalem 1969-70"), Iggerot Moshe 1985, Gray Matter held.
The Help-Center article for Sefaria licence policy returned Cloudflare 403 (not bypassed) -> UNVERIFIED.
National Library of Israel (NLI) terms (public, fetched today): copyright in material provided by the
service belongs to NLI unless stated otherwise; users "may not copy, redistribute, retransmit, publish...
protected material, without prior written consent". **Implication:** many Sefaria PD editions cite NLI
catalogue records as `versionSource`; the text of a pre-1930s print can be PD while NLI scans/metadata are
under NLI terms. We never ingest from NLI; the PD basis must be the work (author death / publication date),
not NLI's permission. Record this in the licence-evidence notes for any LICENSE_REVIEWED entry.

Families that PASSED (label equal to Sefaria's; no contradicting public evidence found): Sefaria Community
Translation (CC0), Vilna Edition Talmud (PD, NLI NNL_ALEPH001300957 as source), Mishnah ed. Romm Vilna 1913
(PD), Piotrkow 1898-1900 (PD), On Your Way (PD; source `http://mobile.tora.ws/`), Mischnajot German Berlin
1887-1933 (PD), Schwab Yerushalmi French 1878-90 (PD), Jerusalem 1978/Lechem Shamayim (PD), Mishnah Yomit
Kulp (CC-BY; source `learn.conservativeyeshiva.org/mishnah/` now 404 -> provenance unrecheckable),
Rabbi Mike Feuer Jerusalem Anthology (CC-BY), Senlake Ben Yehoyada 2019 (CC0), Alpert Bartenura 2020
(CC-BY), Silverstein Bartenura (CC-BY), Sefaria Responsa Anthology (CC-BY), Talmud Bavli Vilna 1883 (PD).
"Passed" only means "no contradiction found", not "licence proven".

**Recommended immediate actions from the spot-check (engineering, no payment):**
1. Add `rights_holds.json` rules for (a) Friedberg/`fjms.genizah.org` source and (b) Be'eri/`MishnaCorrectedKaufman` source, reason strings citing D1/D2. Impact: -1,386 and -61 usable editions (-47,356 / -4,050 segs). Requires founder approval because it shrinks the corpus (accuracy over coverage: abstain when unsure).
2. Fix `language` handling (D9) so non-English versions are not counted/served as English.
3. Add a pinned-generation refresh job (B-0xx) - labels stable, pins stale.

---------------------------------------------------------------------------------------------------
## 2. Gap analysis

Priority key: P1 = high user value and a lawful path exists now; P2 = useful, needs legal/founder step;
P3 = low value or blocked.

### G1. Hebrew Talmud Bavli (full Vilna text)
- Missing: no usable Hebrew base text for Bavli. Sefaria Berakhot Hebrew versions: Wikisource (CC-BY-SA, blocked), William Davidson Aramaic and Vocalized (CC-BY-NC, blocked), merged (no single licence). Library has English Bavli editions only.
- Candidates: (a) **Dicta/Scaife** Vilna-1875 text (`urn:cts:ancJewLit:babTalmud.*.dicta`; repo `hlapin/ancJewLitCTS`; raw README only: "A repository to develop and test a canonical text service for classical Jewish sources"; **no LICENSE file (404)** -> licence UNVERIFIED; GitHub API not accessible). (b) The Vilna print itself is PD by age (first printed 1880-86; any 19th-century edition) - but a clean digital text with PD/CC0 licence was **not found**; Hugging Face mirrors (`mehdie/sefaria`, `guyhadad01/Talmud-Hebrew`) are not licence evidence.
- Blocked: Wikisource (SA), Davidson (NC), anything scraped from Mechon Mamre/Torat Emet/Hebrewbooks.
- Ingestion notes: if Dicta confirms CC0/CC-BY in writing: JSON/CTS XML, folio-level; label to pass `LicensePolicy` = exact grant text recorded in `LICENSE_REVIEWED`.
- Priority: **P1 for the permission ask, P3 for ingestion** until a grant exists. The ask is a founder action (inquiry NOT sent; draft needed).
- Risks: Dicta's output is machine-corrected OCR/model text -> accuracy risk even if licence allowed.

### G2. Hebrew Mishneh Torah
- Missing: only Torat Emet (CC-BY-NC) and Wikisource (CC-BY-SA) Hebrew texts.
- Candidates: Friedberg commentary exists (but see D1 - hold). 19th-century printed Hebrew editions are PD (author d. 1204) but no clean open digital text found. English: Mandelstamm 1851 (PD), Soloweyczik 1863 (PD), Glazer 1927 (PD), Hyamson (PD with D5 caveat), Community CC0 - **already usable** and English is what users mostly need.
- Blocked: Hebrew text (SA/NC); Touger (NC); Birnbaum (unknown).
- Priority: P2 (English adequate for launch; Hebrew needed for quote-verification of rulings).
- Risk: old English translations use archaic/inaccurate renderings; require abstention when English and Hebrew cannot be cross-checked.

### G3. English Bavli quality
- Missing: modern English Bavli is Davidson/Steinsaltz (CC-BY-NC, blocked). Usable: A. Cohen "Tractate Berakot" (Cambridge University Press 1921; PD label; NLI NNL_ALEPH002182132; author Abraham Cohen 1887-1957 per NLI catalogue (search result): UK/IL life+70 -> protected to end of 2027 in a life+70 jurisdiction; **US: pre-1931 publication -> PD; the safe basis is US publication date**; jurisdiction question for the bot -> lawyer), Goldschmidt German 1929 (not English), Community CC0 (partial, 45 KB), Feuer anthology CC-BY (13 KB). Rodkinson (b.1845 d.1904-01-04; "New edition of the Babylonian Talmud" 1901) PD by author death; availability on Sefaria not found; incomplete work.
- Blocked: Davidson English (NC), Soncino (all-rights-reserved in general; Cohen's Soncino Minor Tractates 1965 is labelled CC-BY on Sefaria but could not be re-traced - D10).
- Priority: P2. Gate: any answer built on Cohen 1921 must flag older translation wording.
- Risk: the PD basis for Cohen is jurisdiction-dependent (author alive until 1957). Recommend LICENSE_REVIEWED with US publication-date basis plus lawyer sign-off, because the bot is used in Israel (life+70 -> 2027).

### G4. Shulchan Arukh (English and Hebrew) and Kitzur
- Missing: complete Shulchan Arukh English except the Community CC0 translation (1.78 MB, OC, substantial but partial) and HUC Brahms 1976 (CC-BY; Yom Kippur laws only, 348 KB). Hebrew OC: Maginei Eretz Lemberg 1893 (PD, 4.6 MB, NLI NNL_ALEPH002084080) vs Torat Emet (NC, held).
- **New lawful lead: Kitzur Shulchan Arukh.** Hebrew "On Your Way" (PD; 1.5 MB; source `http://tora.ws`; library has 6 editions/5,356 segs); English Metsudah (Rabbi Avrohom Davis 1996) CC-BY (2.5 MB; library has 1 edition/2,738 segs) - the label is provider-asserted; Metsudah's partnership with Sefaria is supported by the Sefaria text cited under D6; German Ganzfried translation PD (1.66 MB); Community CC0 (71 KB). Kitzur is the best-fit practical halacha code for a WhatsApp assistant and is already in the library: **action = verify coverage report lists it and tune retrieval to it** (no new ingestion needed).
- Shulchan Arukh HaRav: Hebrew Kehot (NC), Wikisource (SA); English Community CC0 only (18 segs locally).
- Priority: P1 (Kitzur already present: engineering; Maginei Eretz Hebrew for OC: P2 verify and ingest).
- Risk: Maginei Eretz Lemberg 1893 is a print including glosses; Hebrew-only; Sefaria text OCR quality UNVERIFIED.

### G5. Mishnah Berurah
- Missing: Simanim 1-186 have no text; usable Hebrew only simanim 187-697 ("On Your Way", PD, 4.86 MB). English: Community Translation CC0 (584 KB) - partial.
- Candidates: PD print (Chafetz Chaim d. 1933 -> PD in life+70 jurisdictions from 2004; US status of 1892-1907 prints = PD by age). No clean open digital text of simanim 1-186 found.
- Blocked: Wikitext/other versions with unknown or SA licences.
- Priority: P2. Until closed the bot **must abstain or say "not covered"** for OC 1-186 (B-0xx gap report).
- Risk: partial coverage can yield confidently wrong "MB says" claims for simanim not in the corpus - the retrieval layer must never fall back on a different siman.

### G6. Aramaic Targum
- Missing: Onkelos Aramaic - Metsudah (NC), Wikisource Yemenite Taj (SA), Torat Emet (NC) -> **no usable Onkelos text**. Targum Jonathan Prophets "Mikraot Gedolot" (PD) is present (29 editions/14,553 segs). Targum Jonathan Torah: Torat Emet labelled PD but held by rule; "Pentateuchal Targumim" (targum.info) unknown.
- Candidates (English): J. W. Etheridge, *Targums of Onkelos and Jonathan ben Uzziel* (1862/1865) - **PD** (Etheridge b.1804 d.1866, Wikipedia VERIFIED); library already has 5 editions/5,816 segs. "London Chaldee Paraphrase" 1871 (Isaiah) PD, Google Books source (provenance UNVERIFIED).
- Priority: P3 (English Etheridge already usable; Aramaic needs a source that does not exist lawfully today).
- Risk: Etheridge is a 19th-century paraphrase.

### G7. Jerusalem Talmud (Yerushalmi)
- Missing: Hebrew base text: Mechon-Mamre (unknown; private-study only: `mechon-mamre.org/copy.htm`), Guggenheimer (CC-BY, on hold), Venice Edition (unknown; NLI NNL_ALEPH001936038). COVERAGE: 0 usable Hebrew base editions. English: Schwab French 1878-90 (PD; 78 library editions **but language is French**, D9), Community CC0, Guggenheimer (held).
- Candidates: the Venice 1523 print is PD by age; digital text licence unknown -> LICENSE_REVIEWED by Sefaria permission statement only if public.
- Blocked: Guggenheimer (held pending label/evidence), Mamre.
- Priority: P2 (low user demand versus Bavli); fix D9 first so French is not served as English.

### G8. Contemporary halacha and responsa
- Missing: modern Sephardic and Ashkenazi works (Yalkut Yosef, Igrot Moshe Orach Chayim 1985 held, Peninei Halakhah (NC), Gray Matter (held)).
- Candidates: only openly licensed works; Sefaria Responsa Anthology (CC-BY; passed); Eretz Hemdah (CC-BY; D4 unverifiable); Sefaria Community. Nothing else lawful found.
- Strategy (agree with Phase 2): **pointers-only** (citation to a work, no text) for contemporary/Sephardic/Syrian works; seek permission programs from publishers (founder action, NOT done).
- Priority: P3 for text ingestion; P2 for pointer entries.

### G9. Minhag sources
- Present: Kol Bo (he 5,007 segs, PD), Sefer Chasidim, Machzor Vitry, Shibbolei HaLeket, Abudarham, Chayei Adam/Chokhmat Adam (PD), Orchot Chaim (Brauner 2014 CC-BY English).
- Missing: Ta'amei HaMinhagim (Hebrew; Lemberg 1928; NLI NNL_ALEPH990011458680205171; label `unknown`; library only has 9 English segs) - **candidate for LICENSE_REVIEWED** (pre-1931 print -> PD by US date; author death date UNVERIFIED -> the Israeli basis is not proven). Maaseh Rav / Chafetz Chaim (Hebrew) only SA/held.
- Priority: P2.

### G10. Daf Yomi / calendar aids
- Gap: library holds texts only, no schedule data. B-032 (parsha data gap) also unresolved.
- **Lawful candidate: Hebcal public REST API.** Page `https://www.hebcal.com/home/developer-apis` and `/home/195/jewish-calendar-rest-api`: "Content generated by the Hebcal.com web APIs is licensed under a Creative Commons Attribution 4.0 International License"; "do not require registration or API keys"; limit 429 above 90 requests/10 s; options include Daf Yomi, Daf-a-Week, Yerushalmi Yomi (Vilna & Schottenstein), Mishna Yomi, Nach Yomi, Tanakh Yomi; attribution page `https://www.hebcal.com/home/4289/giving-appropriate-credit-to-hebcal`: "Most Hebcal content is licensed under... CC BY 4.0... as long as you give appropriate credit". Licence text: `https://creativecommons.org/licenses/by/4.0/legalcode.en`.
- Not verified: whether Hebcal libraries (GPL `@hebcal/core`) may be copied (do not copy code; use the data under CC-BY, or compute the cycle ourselves - the daf cycle is a public fact computable from the start date).
- Note: any API call in production must be **pre-fetched/offline-cached** (privacy: no user data in requests; fail closed if unreachable).
- Priority: **P1** (small, no text ingestion, CC-BY 4.0, closes B-032 and a user-visible feature). Not called today (not needed for research).

---------------------------------------------------------------------------------------------------
## 3. What stays forbidden (and why)

| Source | Reason |
|---|---|
| Wikisource (Mishnah, Bavli, MT, Chafetz Chaim, Onkelos Taj) | CC-BY-SA - blocked collection (D-025) |
| William Davidson Talmud (Steinsaltz) Hebrew-Aramaic and English | CC-BY-NC |
| Torat Emet (all) | NC-SA 2.5 per Phase 2; held |
| Mechon Mamre | private-study only (`mechon-mamre.org/copy.htm`) |
| Touger, Metsudah Aramaic Onkelos (NC) | NC |
| Soncino 1930s English (general) | all rights reserved / unclear |
| FJMS portal data (Friedberg) | commercial-use prohibition (D1) |
| Dicta Vilna text | no licence file (UNVERIFIED) |
| NLI scans/OCR | NLI terms forbid copying/redistribution without written consent (fetched today) |
| HF mirrors | not primary licence evidence |

---------------------------------------------------------------------------------------------------
## 4. Ranked ingestion plan for founder approval (nothing ingested now)

| Rank | Action | Type | Payment | Legal basis | Founder approval needed |
|---|---|---|---|---|---|
| 1 | Add RIGHTS_HOLD rules for Friedberg/fjms (1,386 eds) and Be'eri (61 eds); fix `language` labelling | Safety fix | none | D1, D2, D9 | **Yes** (shrinks corpus) |
| 2 | Hebcal Daf Yomi / parsha data as offline CC-BY 4.0 reference table (small, citation to Hebcal) | New data | none | CC-BY 4.0 | Yes (new dependency decision) |
| 3 | Verify retrieval uses Kitzur Shulchan Arukh (Hebrew PD + English Metsudah CC-BY); update COVERAGE | Config/report | none | provider label; D6 caveat | No |
| 4 | LICENSE_REVIEWED entries (PD basis documented) for Ta'amei HaMinhagim (Hebrew) and Maginei Eretz Lemberg 1893 | Targeted ingestion | none | pre-1931 print; author-death dates to verify | Yes |
| 5 | Etheridge Targum / existing PD English Bavli (Cohen 1921) - already ingested; document PD basis and jurisdiction caveat | Documentation | none | publication date/author death | Lawyer sign-off |
| 6 | Pointers-only entries for contemporary halacha | Metadata only | none | no text | Rabbinic review |
| 7 | Draft (do not send) permission request to Dicta (Hebrew Bavli) and to Sefaria (clarify Friedberg/Be'eri/Judaica Press/JTS provenance) | Inquiry draft | none | n/a | **Founder must send** |
| 8 | Yerushalmi Hebrew, Hebrew Mishneh Torah, Mishnah Berurah 1-186 | Wait | none | no lawful source today | SA decision (D-025) |

Total cost of the plan: $0.

## 5. Open questions
- [founder decision] Approve ranks 1, 2, 4.
- [founder decision] Approve sending a permission request to Dicta and to Sefaria (draft only prepared by engineering; NOT sent).
- [needs legal advice] PD basis in Israel vs US for Cohen 1921, Hyamson 1937-49 and similar.
- [needs Sefaria confirmation (inquiry NOT sent)] Provenance and licence of Friedberg text, Judaica Press/Rosenberg, JTS Tosefta 2001, Eretz Hemdah, Vocalized edition method.
