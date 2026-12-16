# Source Policy

Governs which religious texts MyRabbi may store, index and reproduce. **This is engineering
policy, not legal advice**; items marked LAWYER/RABBI need a human decision (BLOCKERS.md).
Evidence: docs/research/SOURCE_RESEARCH.md (retrieved 2026-12-13).

## Rules (enforced in code unless noted)
1. **Per-edition licensing.** License is evaluated per *edition and language*, never per work
   or repository. Sefaria states "each version of a text has its own license".
2. **Default allowlist: `Public Domain` / `PD`, `CC0`, `CC-BY`.** Everything else is refused at
   `SourceStore.add` and again at quotation time: `CC-BY-SA` (share-alike scope for a chunked/
   embedded corpus is unresolved - LAWYER), `CC-BY-NC`/`-NC-SA`/`-ND`, `Copyright*`, `unknown`,
   empty, missing. Sefaria itself says to treat `unknown` as CC-BY-NC.
3. **Every segment must carry** exact reference, original-language text, edition (provider,
   version title, version source, license string, language) and provenance (URL, fetch time,
   snapshot, SHA-256 of text). Missing/mismatched fields -> the record cannot exist.
4. **Pin explicit editions** (`language|versionTitle`). Never use Sefaria's `source`/`primary`/
   `merged`/`fill_in_missing_segments` for corpus building: defaults can be copyrighted (default
   Hebrew Mishnah Berakhot is `Copyright`, Kehati) and merged files mix licenses.
5. **Exact citations only** (C02): verbatim substring after NFC + HTML-tag stripping + whitespace
   collapsing. No fuzzy matching. Niqqud/cantillation are preserved and *significant*: a pointed
   verse quoted unpointed does not verify (open decision D-007 for an explicit "unpointed" mode).
6. **Quotation requires reproducibility.** `LicensePolicy.quotable` is separate from `storable`
   so a text could be indexed but not quoted. Outbound quotes always show ref + edition.
7. **Attribution:** credit "via Sefaria.org", edition, license; CC-BY credits author/translator.
   No Sefaria name/logo in branding; state "not affiliated" (per Sefaria's name/logo policy; the
   "Powered by Sefaria" badge is a human decision). Generated: `data/poc/ATTRIBUTION.md`.
8. **Contemporary poskim and other in-copyright works: not ingested.** Link/cite only, after
   rabbinic review. Mechon Mamre is private-study-only; HebrewBooks/Otzar HaChochma terms are UNVERIFIED.
9. **Bulk ingestion uses Sefaria-Export, not the API** (Sefaria asks for this beyond "a few dozen
   requests"). The bucket is overwritten monthly, so pin by object generation + md5 + our own
   SHA-256 and keep our own copy (git commit pins only `books.json`).

## Proof of concept (IMPLEMENTED, TESTED, reproducible)
`data/poc/manifest.json` -> `scripts/fetch_poc_corpus.py` -> `data/poc/corpus.jsonl` (9 segments)
+ `rejected.json` (5 negative controls, no text stored). `--verify` re-fetches and compares hashes
(run 2026-12-13: no drift). Negative controls prove the gate on real data: `Copyright` (Kehati),
`CC-BY-NC` (William Davidson Aramaic), `unknown` (Mishnah Berurah Wikitext), `CC-BY-SA` x2
(Miqra according to the Masorah; Wikisource Talmud Bavli) are all rejected.

## Known coverage gap (important)
Under the default policy there is **no permissive Hebrew/Aramaic text** for the Babylonian Talmud,
Mishneh Torah, or Mishnah Berurah: the only options are CC-BY-SA, CC-BY-NC or `unknown`. The PoC
therefore uses permissive *English translations* for Talmud (Cohen 1921) and Mishneh Torah (Glazer
1927). Hebrew/Aramaic grounding of those works needs a decision on SA/NC (BLOCKERS B-004, B-008).
Permissive Hebrew exists for Tanakh (Ta'amei Hamikra), Mishnah (Romm Vilna), Shulchan Arukh OC with
Rema (Lemberg 1893), Magen Avraham, Tur/Beit Yosef (Vilna), Rashi on Chumash (Rosenbaum-Silbermann).
Sephardic coverage (Kaf HaChayim, Ben Ish Chai, Beit Yosef) is reported permissive but UNTESTED here.

## Caveats on 'Public Domain' labels
Sefaria's PD labels are Sefaria's assertions. 20th-century items (Cohen 1921, Rosenbaum-Silbermann
1929-34, Glazer 1927, Hyamson 1937-49) need jurisdiction-specific confirmation (LAWYER).
Sefaria's Terms of Use (updated 2026-04-15) contain a blanket prohibition on commercial use "unless
expressly stated otherwise", in tension with per-text CC grants: LAWYER, ideally written confirmation
from Sefaria before any monetisation.

## Phase 1 update (2026-12-13)
* **Corrected finding:** permissive Hebrew exists for Rashi/Tosafot/Rif/Ritva/Rashba/Ramban/Rosh, Shulchan Arukh, Tur and Yerushalmi (provider-asserted labels). Hebrew Bavli *base text* is only partly available, Hebrew Mishneh Torah base text has **no usable permissive edition** after the Mechon Mamre hold, and Mishnah Berurah has one Hebrew edition. Exact figures: `docs/COVERAGE.md`.
* **Provider labels are not rights evidence.** Editions whose upstream source states different terms (Torat Emet NC-SA, Wikisource SA, Gerlitz/Oraita modern edition, Mechon Mamre private study) are on `RIGHTS_HOLD` (D-027).
* **CC-BY-SA** is a separate, unauthorized collection (D-025). **NC / unknown / copyrighted** editions are never ingested.
* **Never send text to an external model** unless its edition is quotable *and* the model route is approved for it (none is; B-007). Sefaria's ToS does not address LLM/API use (B-013).
