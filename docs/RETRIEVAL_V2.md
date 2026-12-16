# Retrieval V2: natural-language retrieval and Retrieval Bench V2

Status: IMPLEMENTED and MEASURED on engineering-authored labels. **NOT rabbi-validated. The 90% S@10 target is NOT achieved.**
Nothing here establishes religious accuracy; a retrieval hit means "a segment the benchmark author marked relevant appeared in the top 10", not that it answers the question or is authoritative.

## 1. What was built (`src/myrabbi/retrieval/`)

| Component | Module | Notes |
|---|---|---|
| Stopword-aware lexical retrieval over the 3.0M-segment FTS5 index | `nl.py`, `analysis.py` | One pooled bm25 OR query (pool 2,500), split into scope sets by rowid; no new index of the 5 GB corpus |
| Query analysis: type (verse / gemara / halacha / prayer-minhag / authority), possessives, meta words ("talmud", "halacha"), authority names, follow-up detection with conversational context | `analysis.py` | Rule-based; cue tables are engineering-authored |
| Curated equivalence groups (spelling variants, English/Hebrew/Aramaic terms, abbreviations, authority names): 181 groups | `lexicon.py`, `data/lexicon/terms.json` | NOT rabbi reviewed; recall aid only, never shown as a claim |
| Hebrew and English morphology variants, validated against the corpus vocabulary | `morph.py` | Variants must exist in the vocabulary |
| Transliteration (Latin to Hebrew) by lossy consonant-skeleton keys | `translit.py`, `lexdb.py` | Recall-only and lossy by design (chet/ch to {K,H}, etc.) |
| Vocabulary and scope database (`var/lex/lex.db`, 82 MB, 1.47M terms, 7,653 scopes, built in 15 s by `scripts/build_retrieval_lexicon.py`) | `lexdb.py` | Gitignored, regenerable |
| Concept-coverage scoring, phrase bonus, soft question-type routing with a floor | `nl.py` | Generic and meta concept groups down-weighted |
| Commentary-aware retrieval: commentary hits propose their base verse; named-authority links via ref structure (`"<Author> on <Base>:<n>"`) | `nl.py` | The `relationships` table is EMPTY in the corpus, so links come from ref strings only |

Semantic similarity is not authority: nothing here ranks authorities. Authority names in a question only select that commentator's text as evidence.

## 2. Retrieval Bench V2 (`bench/retrieval_v2/`)

1,008 queries (`queries_v2.jsonl`, `manifest.json`): 298 carried from Phase 2, 300 authored by two independent engineering agents (`authored_a.jsonl`, `authored_b.jsonl`; every gold ref checked to exist in the corpus), 410 generated deterministically from corpus text (`generate_structured.py`, seed 20261216). 68 are abstain/unanswerable queries. Split by `sha256(id) % 5 == 0`: 829 dev / 179 held-out. Dev was used for development; **held-out was run exactly once for reporting and never used for tuning.**
All gold labels are "engineering-authored, NOT rabbinically reviewed". Per-category gold quality varies (quote categories are objective; topical/halacha categories reflect one engineer's judgement of relevance). A bug in the structured generator (non-English base text for derived queries) was found and fixed before any tuning; query contents changed, ids did not.

Metrics (primary gold = grade-2 refs): S@1/5/10, recall, MRR, nDCG, `anyS@10` (any graded ref), latency, RSS, index size, abstention AUROC of the top-coverage feature, failure examples (`results/*.json`, `failures`).

## 3. Results (full 3.0M-segment index, CPU, shared with other jobs)

Dev, answerable n=772 (S = primary-gold success):

| Config | S@1 | S@5 | S@10 | anyS@10 | MRR | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| or_raw | 0.266 | 0.369 | 0.408 | 0.564 | 0.315 | 361.4 | 688.4 |
| or_stop | 0.238 | 0.342 | 0.396 | 0.544 | 0.293 | 43.8 | 160.5 |
| +translit | 0.110 | 0.219 | 0.273 | 0.382 | 0.162 | 254.5 | 1474.2 |
| +coverage | 0.222 | 0.342 | 0.399 | 0.540 | 0.276 | 342.8 | 1558.4 |
| full | 0.260 | 0.483 | 0.548 | 0.621 | 0.362 | 350.9 | 1674.4 |
| rrf(or_raw, full), k=60 | 0.272 | 0.404 | 0.483 | 0.624 | 0.342 | 709.2 | 2061.6 |

Held-out, answerable n=168 (run once):

| Config | S@1 | S@5 | S@10 | anyS@10 | MRR | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| or_stop | 0.238 | 0.345 | 0.429 | 0.554 | 0.295 | 45.2 | 245.2 |
| full | 0.238 | 0.434 | 0.518 | 0.583 | 0.333 | 357.3 | 1526.5 |

Reference: the Phase 2 production AND path scored S@10 0.004 on natural-language questions (RETRIEVAL_BENCH_V1.md); the plain OR baseline here is `or_raw`.
Peak RSS of the retriever process: 69.3 MB; extra index: `lex.db` 82 MB; the corpus index itself is unchanged and read-only.

### Per category, dev (S@10 primary; n = answerable queries)

| category | n | or_raw | or_stop | full | full anyS@10 |
|---|---|---|---|---|---|
| aramaic_gemara | 12 | 0.92 | 0.92 | 0.75 | 0.75 |
| authority_derived | 106 | 0.11 | 0.12 | 0.52 | 0.74 |
| authority_en | 13 | 0.31 | 0.15 | 0.31 | 0.77 |
| conflicting | 18 | 0.61 | 0.61 | 0.72 | 0.72 |
| context | 17 | 0.00 | 0.12 | 0.24 | 0.29 |
| contradictory_sources | 12 | 0.17 | 0.08 | 0.50 | 0.50 |
| conv_followup | 12 | 0.08 | 0.08 | 0.33 | 0.33 |
| derived_commentary | 31 | 0.23 | 0.29 | 0.58 | 0.97 |
| en_nl | 31 | 0.13 | 0.13 | 0.23 | 0.26 |
| gemara_en | 15 | 0.47 | 0.40 | 0.20 | 0.33 |
| halacha_en | 21 | 0.14 | 0.14 | 0.48 | 0.52 |
| halakhic_text | 12 | 0.50 | 0.50 | 0.33 | 0.33 |
| he_nl | 22 | 0.00 | 0.00 | 0.14 | 0.18 |
| hebrew_terms | 14 | 0.07 | 0.07 | 0.21 | 0.29 |
| indirect | 22 | 0.55 | 0.59 | 0.82 | 0.91 |
| minhag_prayer | 12 | 0.00 | 0.08 | 0.33 | 0.33 |
| multi_source | 36 | 0.08 | 0.11 | 0.58 | 0.64 |
| paraphrase | 22 | 0.23 | 0.27 | 0.32 | 0.41 |
| quote_en | 73 | 0.99 | 0.88 | 0.88 | 0.88 |
| quote_halacha_en | 40 | 0.93 | 0.88 | 0.80 | 0.80 |
| quote_he | 71 | 0.97 | 0.96 | 0.93 | 0.93 |
| quote_mishnah_en | 45 | 0.91 | 0.80 | 0.80 | 0.80 |
| talmud_en | 6 | 0.17 | 0.33 | 0.00 | 0.00 |
| topical_en | 32 | 0.09 | 0.12 | 0.22 | 0.25 |
| topical_he | 29 | 0.03 | 0.03 | 0.21 | 0.21 |
| translit | 48 | 0.04 | 0.04 | 0.40 | 0.42 |


## 3b. Verbatim-quote pin (added after the tables above; final default configuration)

After the per-category dev table showed regressions on verbatim-quote queries, a **quote pin** was added (`NLConfig.quote_pin`, `RankParams.quote_pin`): for queries of at least 5 tokens, a candidate segment that contains at least 80% of the query's token sequence as one contiguous run receives a bonus. It is a generic check (the query is a near-verbatim quotation of the segment), not tuned to a benchmark id. It changes only candidates that contain the quotation. Results (`results/dev_quotepin.json`, `results/heldout_quotepin.json`; the pre-pin files are kept as `*_before_quotepin.json`):

| Config | S@1 | S@5 | S@10 | anyS@10 | MRR | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| full + quote pin, dev (n=772) | 0.316 | 0.506 | 0.562 | 0.635 | 0.404 | 388.3 | 1756.4 |
| full + quote pin, held-out (n=168) | 0.333 | 0.500 | 0.548 | 0.613 | 0.411 | 361.4 | 1529.5 |

Per category (dev, S@10 before to after): quote_en 0.88 to 0.90 (S@1 0.70 to 0.90), quote_halacha_en 0.80 to 0.93 (S@1 0.53 to 0.88), quote_mishnah_en 0.80 to 0.89 (S@1 0.53 to 0.80); no other category changed by more than 0.005. **Disclosure:** the held-out split was therefore run twice (before and after the pin); the pin was designed from dev results only, and the held-out numbers are reported for both runs. Held-out S@10 0.518 to 0.548, S@1 0.238 to 0.333. The remaining quote misses are 4-7 token fragments of very common phrases (for example "In that day shall there be a") whose gold verse is one arbitrary occurrence among many; plain OR scores higher on those only because of bm25 length effects. They are not fixable without inventing a preference.

## 4. Honest reading

* **Improvement is real but modest and uneven.** Dev S@10 0.408 (plain OR) to 0.548 (0.562 with the quote pin), S@5 0.369 to 0.483 (0.506); held-out agrees (0.429 for `or_stop` to 0.518, 0.548 with the pin). Natural-language, multi-source, derived-commentary, authority-derived, halacha and transliteration categories improve most (e.g. translit 0.04 to 0.40, multi_source 0.08 to 0.58, authority_derived 0.11 to 0.52).
* **Regressions.** Verbatim-quote queries and Gemara/Aramaic categories got worse than plain OR (quote_en 0.99 to 0.88, quote_mishnah_en 0.91 to 0.80, gemara_en 0.47 to 0.20, aramaic_gemara 0.92 to 0.75, talmud_en 0.17 to 0.00; the last categories have very small n). Stopword removal and concept reweighting hurt exact-phrase queries. A quote pin was added afterwards (section 3b) and recovers most of it; Gemara categories still regress.
* **Expansion without rescoring hurts**: `+translit` (lexicon + morphology + transliteration, unscored) falls to 0.273; the gain only appears once concept-coverage scoring, routing and commentary-base proposals are in.
* **Natural-language topical questions remain poor** (topical_en 0.22, topical_he 0.21, en_nl 0.23, he_nl 0.14): lexical matching cannot bridge question words to verse-level text. Dense retrieval was not run on the full index (a full embedding index does not fit this machine: ~5 GB free disk, 4 CPUs); Phase 2 measured bge-m3 only on a subset.
* **Rank fusion was tested and rejected**: RRF of `or_raw` and `full` gave S@10 0.483 against 0.548 for `full` (S@1 +0.012, S@5 -0.079); latency doubles. Not adopted.
* **Weight tuning was tried and abandoned**: a dev-only grid search over ranking weights improved dev S@10 by about 0.006, which is within noise; defaults were left unchanged to avoid overfitting.
* **Abstention signal is weak**: AUROC of top-coverage for answerable vs unanswerable queries is 0.63-0.66. It is exposed as `Evidence` for the research agent but MUST NOT be used as a gate (D-060 stands).
* **Dense / local rerank / hybrid with embeddings: NOT re-evaluated in Phase 3** beyond the Phase 2 results (RETRIEVAL_BENCH_V1.md: hybrid and rerank 0.30-0.34 on a small subset, bge-m3 0.582 on a different subset); those numbers are not comparable to this table.
* Remaining weak areas: Gemara/Aramaic categories (gemara_en 0.20, talmud_en 0.00, small n) and all natural-language topical questions.
* 90% S@10 on an independently reviewed benchmark is NOT claimed. Labels are engineering-authored; a rabbi-reviewed gold set is still needed (B-027).

## 5. Reproduce

```bash
uv run python scripts/build_retrieval_lexicon.py            # builds var/lex/lex.db (15 s)
uv run python bench/retrieval_v2/run_eval.py --queries bench/retrieval_v2/queries_v2.jsonl \
    --configs or_raw,or_stop,+translit,+coverage,full --split dev --out bench/retrieval_v2/results/dev.json
uv run python bench/retrieval_v2/fusion.py --split dev --out bench/retrieval_v2/results/fusion_dev.json
```
Latency figures were measured while other jobs shared the 4 CPUs and are indicative only.
