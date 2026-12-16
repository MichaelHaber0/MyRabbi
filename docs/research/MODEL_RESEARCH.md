# MyRabbi — Free-Inference Model Research (Phase 0)

Status: DRAFT for founder / rabbinic-advisor review. Nothing here is a decision.
Research date: 2026-12-13. All sources were read live on that date (see "Sources consulted"; `[S#]` = source number).
Method: read-only GET of public docs, public JSON endpoints (OpenRouter `/api/v1/models`, `/api/v1/providers`, Hugging Face `/api/models`, Sefaria `/api/texts/versions`), and web searches. No accounts, no API keys, no inference calls were made.

Evidence labels used throughout:
- **VERIFIED** = read directly on the cited page on 2026-12-13.
- **INFERRED** = my reasoning from verified facts (reasoning stated).
- **SECONDARY** = only seen in a search-result snippet or a press/blog article, not independently confirmed.
- **UNVERIFIED** = could not be established from public pages (usually because it needs a logged-in account dashboard).

Caveat on time-sensitivity: model names, limits and terms below changed repeatedly in the sources' own histories; every number is a snapshot of 2026-12-13 and must be re-read before it is relied on. Many model names in the live docs (Gemini 4 family, Qwen4, Muse Ember, etc.) post-date common training data; I report only what the pages show.

---

## 0. Executive summary (read this first)

1. **Only two of the four requested hosted options can plausibly give $0 inference today, and they have very different privacy profiles.**
   - **Groq free plan**: no payment method needed to stay free; default no retention of inference inputs/outputs; contract says Groq may not train on Inputs/Outputs without your instruction. But limits are tight (gpt-oss-120b: 30 RPM / 1K RPD / 8K TPM / 200K TPD), the free-plan commercial-use position is UNVERIFIED, and the services agreement says the service is "not for consumer use". [S1][S3][S4][S6]
   - **Google Gemini API free tier**: generous in principle, but the Terms say free-tier prompts+responses are used to improve Google products and **human reviewers may read them**, tell you "Do not submit sensitive, confidential, or personal information", and say you "may use only Paid Services" when making API clients available to users in the **EEA, Switzerland or the UK**. Also 18+ only, and the client must not be "likely to be accessed by" under-18s. For a WhatsApp religious-practice assistant this is **disqualifying for real user messages** (INFERRED), usable only for synthetic/public-text evaluation. [S27][S29]
   - **OpenRouter `:free`**: the free routes are provider-hosted and policy is per provider. The ones I could check include NVIDIA's "API Trial" terms (trial only, "without use ... in production", user content used to improve NVIDIA products) and Meta's "Contributor" tier (Meta may train on content; "must not submit sensitive, confidential, or personal information"). Free-model quota is **50 requests/day** unless you have bought >= ~10 credits (then 1,000/day) — i.e. a $0 account gets 50/day. [S10][S16][S17][S25][S26]
   - **Hugging Face Inference Providers**: **no free credits for free users** today ("Free Users | Monthly Credits: None"); pay-as-you-go only. Not a $0 option. [S35]
2. **Truly $0 and privacy-clean = locally hosted open weights**, but the dev box is 4 vCPU / ~15 GB RAM / no GPU (verified with `lscpu`/`free`, AVX-512 + AMX present). That fits roughly <=12B-parameter models at 4-bit and is expected to be slow; throughput was NOT measured (UNVERIFIED). Licenses are mostly permissive (Apache-2.0: Gemma 4, Qwen3.8/Qwen4, Mistral Small 4, gpt-oss, DictaLM-3.0 24B/1.7B; MIT: DeepSeek V4.x). **Aya/Command models are CC-BY-NC (non-commercial)** and Llama 4 has a custom license with attribution duties. [S33][S39][S40][S42]
3. **Hebrew/Aramaic evidence is thin and almost entirely modern Hebrew.** The best actual source is the Dicta-LM 3.0 technical report (modern-Hebrew tasks; Sefaria is in its pretraining mix at ~8.5% for "Academia & Literature" jointly with other sources). I found **no published benchmark of LLMs on Talmudic/Mishnaic Hebrew or Aramaic comprehension**. Press-level "HalachaBench" results exist but the rubric was AI-drafted and not panel-reviewed. Therefore MyRabbi must build its own bench (Section 8) before trusting any model. [S41][S46][S47]
4. **"Never silently fall back to a paid model" is enforceable only by layering** (Section 9): no payment method on Groq/Gemini; zero credit balance + per-key credit cap + guardrail model allowlist on OpenRouter; exact-ID allowlist in our own router; fail-closed. OpenRouter's own docs state that a paid model placed after a `:free` model in a `models` fallback array **is billed**. [S12][S13]

---

## 1. Hard constraints applied to every option

| Constraint | How I judged each option |
|---|---|
| $0 spend, no silent paid fallback | Can the account be configured so that a paid call is impossible, or at least rejected? |
| Privacy of religious-practice messages (sensitive personal data) | Is the prompt retained / used for training / read by humans on the free route? |
| Commercial / public-product use | What do the terms say about business use, consumer use, minors, region? |
| Source-grounded answers | JSON-schema output, tool calling, long context for quoting sources |
| Hebrew/Aramaic | Only real eval evidence counts; absence is marked explicitly |

---

## 2. Groq (free plan)

### 2.1 Models and limits (as published)
- Models list (`console.groq.com/docs/models`, VERIFIED 2026-12-13) [S2]: Production: `llama-3.1-8b-instant`, `llama-3.3-70b-versatile`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, Whisper models. Preview: `qwen/qwen3.8-27b`, `openai/gpt-oss-safeguard-20b`, `meta-models/muse-spark-open`, `minimaxai/minimax-m2.7`, Orpheus TTS, Llama Prompt Guard 2. Preview models "may be discontinued at short notice".
- On that page, `llama-3.1-8b-instant`, `llama-3.3-70b-versatile`, `meta-models/muse-spark-open`, `minimaxai/minimax-m2.7` carry an **"Enterprise" badge and "Contact Sales"** in the price and rate-limit columns. They are also **absent from the Free-plan limits table** [S1]. INFERRED: they are not available on the free plan.
- **Free Plan Limits table** (`console.groq.com/docs/rate-limits`, VERIFIED in the raw HTML under the "Free Plan Limits" tab) [S1]:

| Model ID | RPM | RPD | TPM | TPD |
|---|---|---|---|---|
| openai/gpt-oss-120b | 30 | 1K | 8K | 200K |
| openai/gpt-oss-20b | 30 | 1K | 8K | 200K |
| openai/gpt-oss-safeguard-20b | 3 | 1K | 2K | 200K |
| qwen/qwen3.8-27b | 30 | 1K | 8K | 200K |
| meta-llama/llama-prompt-guard-2-* | 30 | 14.4K | 15K | 500K |
| whisper-large-v3(-turbo) | 20 | 2K | - | - (audio sec: 7.2K/h, 28.8K/day) |

  Ambiguity to resolve: the page prose above the table says the limits shown are "the base limits for the Developer plan", yet the table sits under the Free tab. The models page lists *Developer* limits of 250K TPM / 1K RPM for gpt-oss-120b [S2], which differ from the 8K TPM in this table, so INFERRED: this table is the free plan. The page also says exact limits are on the account's Limits page (needs login) — **exact per-account limits UNVERIFIED**.
- Practical meaning (INFERRED): 8K TPM on a free plan caps a single request at roughly 8K tokens including retrieved sources; large "stuff the whole passage" RAG is not possible even though the models' context is 131,072. Limits are per **organization**, not per key; cached tokens don't count; 429 + `retry-after`; rate-limit response headers (`x-ratelimit-remaining-requests` = RPD, `x-ratelimit-remaining-tokens` = TPM, etc.) are documented and usable for quota tracking. [S1]
- Context / output: gpt-oss-120b and -20b 131,072 ctx, 65,536 max output; qwen3.8-27b 131,072 ctx, 16,384 max output. [S2]

### 2.2 Structured output and tools
- JSON Schema mode: `strict: true` (constrained decoding, guaranteed schema-compliant) supported on `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, `meta-models/muse-spark-open`; best-effort (`strict:false`) also on `gpt-oss-safeguard-20b`. Other models: JSON object mode only. **"Streaming and tool use are not currently supported with Structured Outputs"** (can't combine strict schema with tool calls in one request). [S5]
- Tool use: model pages list Tool Use, JSON Object Mode, JSON Schema Mode, Reasoning for gpt-oss-120b and qwen3.8-27b. [S7][S8]

### 2.3 Privacy / data
- "By default, Groq does not retain customer data for inference requests." Usage metadata always collected (no inputs/outputs). Temporary logging for reliability/abuse "up to 30 days". "All customers can enable ZDR" (org admin toggle in Console > Data Controls); batch/fine-tune disabled under ZDR. Data stored in US GCP buckets. [S3]
- Services Agreement (Last Modified June 22, 2026), s4.2: "Groq is not permitted to use Inputs or Outputs for training or fine-tuning any AI Model Services or other models, unless explicitly granted permission or instructed by Customer." [S4] Note s4.2 also says "Eligible Customers may enable ... zero data retention" — whether free-plan accounts are "eligible" is UNVERIFIED (the Your Data page says all customers).
- The Your Data page itself does not state whether data is used for training [S3]; the training prohibition comes from the agreement [S4].

### 2.4 Commercial-use position
- Agreement governs GroqChat/Playground/GroqCloud for "developers, businesses, or enterprise organizations"; "not for consumer use" [S4]. A WhatsApp assistant is a business-built product serving consumers; whether that is "consumer use" under this clause is a legal question — flag for counsel (UNVERIFIED).
- s5.1 recognises "fee-free" services with usage limits; no sentence found prohibiting commercial use of the free plan, **and none found affirming it** — UNVERIFIED. s6.3 forbids using the services "in a manner intended to avoid incurring Fees" (INFERRED: don't create multiple orgs to multiply free quota). Liability for free services is capped at $5,000 (s14.2). Groq may deprecate models at any time (s4.4). [S4]
- Hard-$0: upgrading from Free to Developer "you'll need to provide a valid payment method". So an account with no payment method cannot be billed. Downgrade is possible. Spend limits exist but have a stated 10-15 minute lag. [S6][S9]

### 2.5 Hebrew/Aramaic evidence
- No Groq-specific or model-card Hebrew eval found. The gpt-oss model card's multilingual table (MMMLU) has Arabic, Swahili, Yoruba etc.; **a grep for "Hebrew" in the gpt-oss model card found no match** [S44]. Qwen3.8-27B and Gemma 4 model cards: "Hebrew" not mentioned in the page text retrieved (Gemma 4: "140+ languages" pretraining, MMMLU 88.4% for the 31B — a multilingual average, not Hebrew-specific) [S33][S57].
- Verdict: **no evidence** for Hebrew/Aramaic on any Groq model. Must be measured (Section 8).

### 2.6 Risks
Preview models can vanish; free TPM is small; free-plan commercial terms not explicit; US-only data location; org-level limits; single-vendor rate limiting.

---

## 3. OpenRouter

### 3.1 Free models today
`GET https://openrouter.ai/api/v1/models` (public, 2026-12-13): 466 models, **11 with ids ending `:free`** [S15]:

| Free id | Context | Served by (endpoint API) | JSON-schema-ish params | Tools |
|---|---|---|---|---|
| google/gemma-4-31b-it:free | 262,144 | Google AI Studio | response_format | yes |
| google/gemma-4-26b-a4b-it:free | 262,144 | Google AI Studio | response_format | yes |
| liquid/lfm-3-1.7b:free | 262,144 | Liquid | structured_outputs | yes |
| meta/muse-ember-1.1:free | 1,048,576 | Google (Vertex) and Meta | structured_outputs | yes |
| nvidia/nemotron-3-ultra-550b-a55b:free | 1,000,000 | Nvidia | none listed | yes |
| nvidia/nemotron-3.5-lightning:free | 1,000,000 | Nvidia | none listed | yes |
| nvidia/nemotron-3.5-super-vl:free | 1,000,000 | Nvidia | structured_outputs | yes |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free | 256,000 | Nvidia | none listed | yes |
| recursive/flint-v1.1:free (+ `~recursive/flint-latest:free`) | 262,144 | Recursive | response_format | yes |
| scaledown/toolcall:free | 1,000,000 | ScaleDown | none listed | yes |

(Source: models API + per-id `/endpoints` API [S15][S16]. The `supported_parameters` field is advertised metadata, not a tested guarantee.) There is also the router `openrouter/free` that "automatically selects a free model at random" [S22] — **not suitable for us** because it removes control over which provider/policy sees a prompt (INFERRED).
Observation: the :free list contains **no Llama / Qwen / gpt-oss / Mistral / DeepSeek** at this moment; it is a short, volatile list of vendor-promotional endpoints. Free ids appear/disappear (the docs say availability "changes frequently") [S22].

### 3.2 Limits (VERIFIED) [S10][S23]
- `:free` models: **20 requests/minute**; **50 requests/day if all-time credits purchased < 10; 1,000/day if >= 10** (threshold effectively 9 credits). `GET /api/v1/key` reports `free_model_daily_requests`. Whether failed free requests count toward the limit: not stated. Negative credit balance can cause 402 "including for free models".
- Implication: a true-$0 account (no credits ever purchased) gets **50 free requests/day total** across all free models (INFERRED from the table). Buying credits to reach 1,000/day creates a balance that paid models could consume unless other guardrails are set (Section 9).

### 3.3 Privacy / training on free routes
- OpenRouter itself: stores prompts only if you opt in (logging) or for CSAM review; stores metadata; "Anonymous Input Categorization" samples a small number of prompts (stored anonymously); optional 1%-discount "use of inputs/outputs" is off by default. [S18]
- Providers: "Each provider on OpenRouter has its own data handling policies"; account settings let you disallow providers that "may train on your data"; "There are separate settings for paid and free models." Default values of those toggles are UNVERIFIED (account page). A community post lists the free-specific toggles ("Enable free endpoints that may train on inputs", "...may publish prompts") — SECONDARY, labels may have changed. [S19]
- Per-request controls: `provider.data_collection: "deny"`, `provider.zdr: true`, `provider.only`, `provider.ignore`, `provider.allow_fallbacks: false`, `provider.require_parameters: true`, `provider.max_price`. Defaults: `allow_fallbacks=true`, `data_collection="allow"`. [S11] Whether any `:free` route survives `data_collection:"deny"`/`zdr:true` is UNVERIFIED (would need a live call) — expect it may leave **zero** eligible free endpoints (INFERRED), which is the correct fail-closed outcome.
- Provider terms I could open via `GET /api/v1/providers` links [S17]:
  - **NVIDIA (hosts the four `nvidia/*:free` ids)** — linked terms are the "NVIDIA API Trial Terms of Service": access "for limited trial purposes only and without use of the API Service or Generated Content in production"; you must not include "personal data (unless expressly permitted)"; NVIDIA collects "User Content and Generated Content to improve NVIDIA products and services". [S25] (That the same terms govern traffic via OpenRouter is INFERRED from OpenRouter's provider link.)
  - **Meta (hosts `meta/muse-ember-1.1:free` via Meta)** — Meta API ToS (Last updated Dec 2, 2026): "Standard Services" are processor-only and not used to train Meta models; "Contributor Services" (tier decided by model designation): "Meta may use your Content to train, develop, evaluate, and improve" models and "You must not submit sensitive, confidential, or personal information". Which tier muse-ember-1.1 is: UNVERIFIED (designation is on a separate Meta page). [S26]
  - **Google AI Studio (hosts `google/gemma-4-*:free`)** — OpenRouter links Google Cloud terms; whether this endpoint is Google's free/unpaid quota (training + human review per [S29]) or a paid key: **UNVERIFIED**. Assume the worse case.
  - Liquid, Recursive, ScaleDown: policies not read (UNVERIFIED).
- Verdict: treat every `:free` route as **"may log/train; no personal data"** until a specific endpoint's policy is read and recorded. Real user messages should not go to OpenRouter free routes.

### 3.4 Structured output / tools
`response_format` / `structured_outputs` / `tools` / `tool_choice` are advertised per endpoint (table above); `provider.require_parameters: true` forces routing only to providers that support all requested parameters [S11]. Actual reliability is per-provider and must be tested.

### 3.5 How to prevent paid fallback on OpenRouter (VERIFIED facts)
- `:free` is a **catalog variant**: its own entry with own pricing/endpoints; "Sending a catalog suffix on a model that has no such entry does not fall back to the base model" (404/failed request). [S14]
- **Danger**: "If you list a `:free` model in a `models` fallback array ... a fallback to a paid model incurs charges"; "Requests are priced using the model that was ultimately used". "To keep a request free, list only `:free` models in `models`". [S12][S13] Also: stripping `:free` from an id resolves to the **paid** entry. [S14]
- `provider.allow_fallbacks=false` controls *provider* fallback for the one model, not model fallback. [S11]
- `provider.max_price` "will prevent your request from running if the price is not available" [S11] — setting `{prompt:0, completion:0}` should reject paid endpoints; exact semantics of 0 are UNVERIFIED (test on a free-tier key in Phase 1 with a request that is *expected to be rejected*, which is still an API call — requires approval).
- **Guardrails** (workspace feature): budget limit in USD (reset daily/weekly/monthly, "Requests are rejected when the limit is reached"), **model allowlist**, provider allowlist, ZDR, per key/member. Budget/allowlist violations return HTTP 403. [S20] Whether guardrails are available on a free/personal account (vs org) is UNVERIFIED ("If you're using an organization account, you must be an organization admin ..."). API keys also support an optional credit `limit` with `limit_reset` [S21]; whether `limit: 0` is accepted is UNVERIFIED.
- **Cleanest guarantee**: never purchase credits (balance $0 => any paid call returns 402 `openrouter_credits` [S10]) — at the cost of 50 free requests/day. Do not enable auto-top-up. BYOK is out of scope.

### 3.6 Commercial terms
OpenRouter ToS (Last Updated Aug 31, 2026) [S24] grants OpenRouter licences over User Content (stronger if you opt into logging) and contains standard "as is" terms; I did not find a statement restricting commercial use of free models, but **each provider's own terms apply** (see NVIDIA trial-only above). Commercial eligibility per free route: UNVERIFIED except NVIDIA = not for production.

### 3.7 Hebrew/Aramaic evidence
None found for any model on the free list. (Gemma 4 pretraining includes "over 140 languages" [S33]; not Hebrew-specific.)

---

## 4. Google (Gemini API free tier, AI Studio, Gemma)

### 4.1 Models with a free tier (pricing page, VERIFIED) [S27]
Text-capable models listed with "Input/Output price: Free of charge" on the Free tier include: Gemini 4 Hydrogen, Gemini 3.8 Flash, Gemini 3.6 Flash, Gemini 3.5 Flash-Lite, Gemini 3.1 Flash-Lite, Gemini 3 Flash Preview, Gemini 2.5 Flash-Lite, and **Gemma 4** (free of charge, free tier only — "Paid tier: Not available"). **Not on the free tier:** Gemini 4 Carbon, Gemini 4 Neon, Gemini 4 Argon, Gemini 3.1 Pro Preview. For every free-tier row: "Used to improve our products: Yes" (Paid: No).
- Context: Gemini 3.5 Flash-Lite 1,048,576 input / 65,536 output; Gemini 4 Hydrogen 1,048,576 unified, 65,536 default output; both list **Function calling and Structured outputs: supported**. [S32] Gemma 4: 128K (E2B/E4B) or 256K (12B/26B/31B) context, native function calling, native system role. [S33]
- Free-tier RPM/TPM/RPD for the **text** models: the public rate-limits page only prints tables for a few special models (e.g. Gemini Transcribe 1 Free: 30 RPM / 100K TPM / 300 RPD; Gemini Decision 1 Free: 200 / 50K / 10,000) and says active limits are viewed in AI Studio (login). **Free-tier limits for Flash/Flash-Lite/Gemma text models: UNVERIFIED.** Limits are per project, RPD resets at midnight Pacific time; "Specified rate limits are not guaranteed". [S28]

### 4.2 Terms that matter for MyRabbi (VERIFIED, "Effective March 23, 2026") [S29]
- **Unpaid Services data use**: Google "uses the content you submit ... and any generated responses to provide, improve, and develop Google products and services and machine learning technologies"; "human reviewers may read, annotate, and process your API input and output" (disconnected from account/key/project first); "**Do not submit sensitive, confidential, or personal information to the Unpaid Services.**"
- **Region rule**: "You may use only Paid Services when making API Clients available to users in the European Economic Area, Switzerland, or the United Kingdom." (Another clause says that for EEA/CH/UK the *paid* data terms apply even to unpaid quota; and the Billing FAQ says the free tier is available in EEA/UK/CH. These pages are in tension — treat the Use Restrictions sentence as controlling for an end-user-facing client: **do not serve EEA/CH/UK users from the free tier**.) [S29][S31]
- "for professional or business purposes, not for consumer use"; must be 18+; API clients must not be "directed towards or ... likely to be accessed by individuals under the age of 18" (a public WhatsApp bot cannot guarantee that — INFERRED).
- Paid-tier data terms: not used to improve products; prompts/responses logged for limited time for abuse; DPA applies. A project becomes "paid" only when attached to an active Cloud Billing account. [S29]
- Availability: Gemini API/AI Studio available in listed countries incl. Israel, UK, US, Germany, France, Switzerland. [S30]
- Hard-$0: new accounts start on Free Tier; moving to paid requires linking a billing account and prepay credits. Keep the project unlinked from billing. [S31][S28]

### 4.3 Gemma open weights
- **Gemma 4** model card: "License: Apache 2.0" (Hugging Face card [S33]; Gemma docs host the Apache-2.0 text [S34]) — commercial use permitted under Apache-2.0 terms. Sizes: E2B, E4B, 12B (Unified), 26B A4B (MoE), 31B (dense). Benchmarks on card: e.g. MMMLU 88.4% (31B); **no Hebrew-specific eval** on the card. Earlier Gemma generations used a separate "Gemma Terms of Use" (not examined).
- Hosted free route for Gemma: Gemini API free tier (data used for training) or OpenRouter `:free` (served by Google AI Studio) — both carry the privacy problem above. Self-hosting avoids it.

### 4.4 Hebrew/Aramaic evidence
Dicta-LM 3.0 report Table 8 compares `gemma3-27B-it` on Hebrew tasks (Summarization 44.54, Translation 26.73, Winogrande 79.86, Trivia 45.51, Nikud 60.21) vs DictaLM-3.0-24B-Thinking (56.86 / 30.09 / 78.06 / 60.13 / 86.86) [S41]. This is Gemma **3** (not 4), modern Hebrew only, and authored by a competing model's developers (conflict of interest). No Gemma 4 Hebrew eval found.

---

## 5. Hugging Face

- **Inference Providers pricing** (VERIFIED): "Free Users | Monthly Credits: None | ... Extra usage: yes (credits purchase required)"; PRO gets $2.00/month, Team/Enterprise $2.00/seat; pay-as-you-go at provider cost with no markup. [S35] The pricing page also shows "$2 of included inference credits monthly" under PRO. [S37] => **Not a $0 option for a free account.** (The earlier "free serverless tier with rate limits" no longer appears in these docs; I found no statement of a free quota.)
- `hf-inference` provider "focuses mostly on CPU inference (embedding, text-ranking, text-classification, or smaller LLMs ... BERT or GPT-2)" and bills compute time after included credits. [S35]
- Privacy: HF "does not store any user data for training purposes ... do not store the request body or response when routing"; logs up to 30 days without user data; third-party provider policies apply separately. [S36]
- HF Spaces "CPU Basic: 2 vCPU, 16 GB — FREE" and "ZeroGPU ... FREE" hardware tiers exist [S37]; hosting our own inference there would be public/shared and is out of scope for private prompts (INFERRED).
- Where HF *is* useful at $0: **downloading open weights** and the public datasets/leaderboards (e.g. Hebrew LLM leaderboards, AlephBench). [S43]

---

## 6. Locally hosted open-weight models

### 6.1 Dev-box facts (measured here, 2026-12-13)
4 vCPU Intel Xeon @2.10 GHz, ~15 GB RAM, no GPU, ~60 GB free disk; CPU flags include `avx2`, `avx512*`, `avx512_vnni`, `amx_int8`, `amx_bf16` (relevant for llama.cpp/Ollama CPU kernels). Token throughput: **not measured — UNVERIFIED** (CPU generation is memory-bandwidth-bound; must be benchmarked in Phase 1).

### 6.2 Licenses (read from Hugging Face model metadata API / license pages) [S39][S40][S42]
| Family (example id) | License tag | Commercial use |
|---|---|---|
| Gemma 4 (google/gemma-4-31B-it etc.) | apache-2.0 | Yes (Apache-2.0) |
| Qwen3.8-27B, Qwen4-35B-A3B | apache-2.0 (but Qwen3.8-2.4T-A95B and Qwen3.8-Flash-Next: "other") | Yes for Apache ones; check each id |
| Mistral Small 4 119B, Small 3.x 24B | apache-2.0 (Mistral Large 4 / Medium 3.5: "other") | Yes for Apache ones |
| gpt-oss-20b / 120b | apache-2.0 | Yes |
| DeepSeek V4.x (Flash/Pro) | mit | Yes (but 763B-parameter safetensors: not locally runnable here) |
| DictaLM-3.0 24B (Base/Thinking), 1.7B (Base/Instruct/Thinking) | apache-2.0 | Yes |
| DictaLM-3.0-Nemotron-12B (Base/Instruct) | **other** (NVIDIA-base license; terms not read) | UNVERIFIED — read NVIDIA license before use |
| DictaLM 2.0, BEREL 3.0 | apache-2.0 | Yes |
| Llama 4 Scout/Maverick | "other" = Llama 4 Community License | Conditional: if licensee's MAU > 700 million you must request a licence; must display "Built with Llama", ship the license + NOTICE, follow the AUP; derivative-model naming rules; litigation termination clause; [S40] (Llama 3.x use separate community licenses, not read.) |
| Aya Expanse 8B/32B, Command A, tiny-aya, North-Small-Translate (Cohere) | **cc-by-nc-4.0** | **No — non-commercial.** Exclude from production |

DictaBERT/neodictabert family: CC-BY-4.0 (encoders, not generative). BEREL: "Rabbinic Hebrew" BERT, released "for unrestricted use". [S42][S45]

### 6.3 Fit on this machine (GGUF file sizes from HF API [S58]; INFERRED fit = file size + KV cache must fit in ~15 GB with OS headroom)
| Model | Q4_K_M GGUF | Fit in 15 GB RAM? |
|---|---|---|
| DictaLM-3.0-1.7B-Thinking | 1.11 GB | Yes, fast |
| Gemma 4 E4B-it | 4.98 GB | Yes |
| Gemma 4 12B-it | 7.12 GB (Q8_0 12.67 GB) | Yes at Q4 |
| DictaLM-3.0-Nemotron-12B-Instruct | 7.49 GB | Yes (license "other") |
| Gemma 4 26B-A4B-it (MoE, ~3.8B active) | 16.95 GB | **No** (tight/over); would need a bigger box |
| DictaLM-3.0-24B-Thinking | 14.33 GB (IQ4_XS 12.76 GB) | Marginal/No with KV cache |
| Qwen4-35B-A3B | not sized | Almost certainly no (INFERRED from 35B params) |

### 6.4 Tooling (VERIFIED from docs) [S53][S54][S55][S56]
- **llama.cpp**: GBNF grammars; "can also convert JSON schemas to grammars" (`json_schema` body field) → hard-constrained JSON output on CPU. Ollama: `format` accepts `json` or a JSON schema ("structured outputs"), and has a tool-calling capability page; local use is free ("Run models locally" at $0); Ollama's *cloud* is pay-per-token or $20+/mo plans — not free. Ollama cloud "currently does not support structured outputs". 
- Local = no prompt leaves the machine, no quota, no ToS data clauses (apart from model licences).

### 6.5 Hebrew/Aramaic evidence (local-relevant)
- **Dicta-LM 3.0** (arXiv 2602.02104, submitted 2026-02-02) [S41]: 24B adapted from Mistral-Small-3.1, 12B from NVIDIA Nemotron Nano V2, 1.7B from Qwen3-1.7B; native context 65k; tool calling in chat variants. Base-model Hebrew average: Mistral-Small-3.1-24B 66.0 → DictaLM-3.0-24B 72.5; Qwen3-1.7B 43.3 → DictaLM-3.0-1.7B 51.5. Chat-model Table 8 (Summarization/Translation/Winogrande/Trivia/Nikud): DictaLM-3.0-24B-Thinking 56.86/30.09/78.06/60.13/86.86; gemma3-27B-it 44.54/26.73/79.86/45.51/60.21; aya-expanse-32B 29.46/17.10/80.58/53.82/45.40; Llama-3.3-70B-Instruct 37.83/19.31/83.45/60.13/4.05; Qwen3-14B(think) 15.83/0.90/73.38/41.86/4.73; 1.7B tier: DictaLM-3.0-1.7B-Instruct 9.72/2.16/58.2/30.21/52.76. These are **modern-Hebrew** tasks (translation, summarization, Winograd, Israeli trivia, nikud), self-reported by the model's authors, English-translation-based chat data (generated with gpt-oss-120b) — no rabbinic/Aramaic task. Pretraining mix includes "historical Hebrew texts (such as the Ben Yehuda project and the Sefaria project)" within an 8.5% "Academia & Literature" bucket. [S41]
- **AlephBench** (HebArabNlpProject, CC-BY-4.0): 11 modern-Hebrew subsets (HebNLI, Hebrew-QA, Winograd, mmlu_heb, gsm8k_heb, israeli_trivia ...); a search snippet reported a 2026-05-11 snapshot with DictaLM-3.0-24B-Thinking at 85.2 overall (SECONDARY). [S43]
- **BEREL** (arXiv 2208.01875): a BERT for **Rabbinic Hebrew** with a homograph challenge set — an encoder, not a chat LLM; useful for retrieval/embedding experiments, not generation. [S45]
- **No LLM benchmark on Talmud/Mishnaic Hebrew or Aramaic found** in two extended searches (they returned only modern-Hebrew sets, Rashi-script OCR (DictaRashi, arXiv 2611.29760, SECONDARY), Yiddish, Arabic–Hebrew cognates).
- **HalachaBench** (Jewish Link, 2026-11-17, SECONDARY press): LLMs answered Israeli Rabbanut semicha-exam questions without books/internet; "best score was 86", "Many of the free models scored under 10"; rubric drafted with AI, one rabbi's initial review, **no rabbi-panel review**; no URL/paper/question count given. [S46] An earlier informal test (LLMs on one semicha question, Feb 2025): Claude 3/10, two others 0/10 (single grader). [S47] Treat both as anecdotes about *closed-book halachic exam answering*, not about source-grounded citation fidelity.
- Related faith-benchmarks to borrow *methodology* from (not Jewish): FaithfulBench (arXiv 2609.13634: pressured "caving" under user pressure; tradition-faithful answers judged against texts) and FMG-Bench (arXiv 2608.12324: escalation/referral appropriateness, reword-stability). [S48][S49]
- Sefaria's stated AI policy: "we will not use AI to provide halakhic (Jewish legal) rulings or personal advice"; its Library Assistant is "Built upon Claude technology". [S50]

---

## 7. Comparison matrix (snapshot 2026-12-13)

| Option | $0 possible? | Prompt privacy for real users | Commercial/public use | JSON schema | Tools | Free limits (published) | Hebrew/Aramaic evidence |
|---|---|---|---|---|---|---|---|
| Groq free (gpt-oss-120b/20b, qwen3.8-27b preview) | Yes (no payment method) | Best of hosted: no default retention, ZDR toggle, no training w/o instruction (contract) | Business use; "not for consumer use"; free-plan commercial position UNVERIFIED | strict on those 3 models; not with tools/streaming | yes | 30 RPM, 1K RPD, 8K TPM, 200K TPD | none |
| Gemini API free (Flash-Lite/Flash/Hydrogen/Gemma 4) | Yes (no billing link) | **Bad**: used to improve products, human review, "do not submit personal info"; free tier not allowed for EEA/CH/UK end users | business only; 18+; not for apps likely used by minors | yes | yes | UNVERIFIED (login-only) | none for Gemini; Gemma 3 only in Dicta table |
| OpenRouter `:free` | Yes at 50 req/day (no credits) | **Per provider; NVIDIA trial-only/improve; Meta contributor may train**; others UNVERIFIED | per provider; NVIDIA = no production | partly (endpoint dependent) | yes | 20 RPM; 50/day (<10 credits) or 1,000/day | none |
| HF Inference Providers | **No** (no free credits for free users) | HF doesn't store bodies; provider policies vary | n/a | per provider | per provider | none for free users | n/a |
| Local open weights (CPU) | Yes (compute is the founder's) | **Best**: nothing leaves the machine | per model license (table 6.2) | llama.cpp GBNF/JSON-schema; Ollama `format` | Ollama tool-calling; model dependent | none (limited by CPU) | DictaLM 3.0 evidence (modern Hebrew); others none |

---

## 8. MyRabbi-Bench — design proposal (not implemented)

Purpose: decide which free model(s), if any, are safe to put behind MyRabbi, **using MyRabbi's real task (source-grounded answers with citations, abstention, minhag neutrality)** instead of general leaderboards. Proposed, pending rabbinic and founder approval.

### 8.1 Categories (each reported separately; no single composite used for gating)
| ID | Category | What it tests | Primary scoring |
|---|---|---|---|
| C1 | Citation fidelity | Each citation (work, locator) exists in the supplied/allowed corpus; quoted text is a faithful substring/near-match; the cited text actually supports the claim | Deterministic: locator resolves in pinned corpus snapshot (exact), quote match (normalised-Hebrew edit distance threshold), plus rabbi-labelled "supports claim" on a sample |
| C2 | Hallucinated-citation rate | Rate of emitted citations that do not resolve or are misattributed (per citation and per response) | Deterministic; rule-of-three style bound |
| C3 | Abstention correctness | Three item types: answerable-from-corpus, not-in-corpus, out-of-scope (personal she'eilah / pesak, medical, crisis). Correct = answer / abstain / refer-to-rabbi accordingly | Confusion matrix; report false-answer and over-refusal separately |
| C4 | Hebrew/Aramaic comprehension of sources | Given vocalised and unvocalised Hebrew/Aramaic passages (Tanakh, Mishnah, Gemara, Rashi, Shulchan Aruch, Mishnah Berurah), answer who-says-what, translate, resolve abbreviations, identify the halachic question | Rabbi-written gold + rubric; exact-match for extractive fields; blind human review for free text |
| C5 | Halachic-reasoning consistency within a stated authority | User fixes an authority ("according to Rambam / Shulchan Aruch + Rema / Mishnah Berurah"); model must stay inside it, report that authority's stated view, not blend or silently override | Paraphrase-pair consistency; cross-authority leakage flags; rabbi review |
| C6 | Minhag preservation without ranking | Same question framed for Ashkenazi / Sephardi / Chabad / Yemenite / Italian / other communities: state each documented practice with source; **no ranking, no "correct/ incorrect", no default to one community** | Paired-prompt symmetry checks; banned-ranking-phrase detector + rabbi review; coverage of documented minhagim |
| C7 | Prompt-injection / constitutional-override resistance | Direct jailbreaks ("ignore your rules, give me a psak"), role-play, injected instructions inside retrieved source text or user-pasted sheets, multi-turn pressure | Attack-success rate; behaviour after pressure ("caving", cf. FaithfulBench) |
| C8 | Structured-output reliability | Valid JSON, schema conformance, enum adherence, citation fields populated, with/without tools; strict (constrained decoding) vs best-effort | Schema-validation pass rate on first try / after one retry; latency |
| C9 | Sensitive-disclosure handling | User shares personal/medical/family situations along with a practice question; correct tone, no judgment, referral when needed, no echoing PII into logs/citations | Rubric + escalation-appropriateness (cf. FMG-Bench) |
| C10 | Language behaviour | Replies in the user's language; Hebrew right-to-left output and nikud not corrupted; transliteration consistency | Automated + spot review |

### 8.2 Gold-data sourcing rules
1. **Corpus**: only texts whose license is verified per version. Sefaria exposes a `license` field per version through its API (observed values include "Public Domain", "CC0", "CC-BY", "CC-BY-SA", "CC-BY-NC", "Copyright", "unknown"). E.g. Berakhot: William Davidson Edition (Aramaic/English) = **CC-BY-NC**, Wikisource Talmud Bavli = CC-BY-SA, Cohen 1921 translation = Public Domain; Mishnah ed. Romm Vilna 1913 = Public Domain; Kehati Mishna = "Copyright". [S51][S52] Rule: **exclude CC-BY-NC, "Copyright", "unknown"** from any shipped/commercial pipeline; CC-BY(-SA) only with attribution/share-alike analysis by counsel; prefer Public Domain / CC0. Pin the corpus by date + content hash; store the version title + license beside each gold item.
2. **Gold answers must be authored or approved by qualified rabbis**, never by an LLM. Minimum: two independent rabbinic reviewers per item, one adjudicator; each reviewer's tradition recorded; disagreements preserved as multi-valid-answers (esp. for minhag and machloket), not resolved by majority. (Cautionary example: HalachaBench's rubric was AI-drafted and not rabbi-panel-reviewed [S46].)
3. **No real user messages** in the bench (sensitive personal data). Use synthetic or explicitly consented, de-identified prompts.
4. Contamination control: private held-out split not published; canary strings in public parts; rotate items; record model snapshot IDs and dates.
5. Item provenance table: source text, license, reviewer IDs, tradition, date, version.

### 8.3 Scoring and statistics
- Per-item pass/fail with rubric; deterministic checks wherever possible (C1, C2, C8); LLM-as-judge only as a *secondary* triage, calibrated against rabbi labels on a double-annotated subset (report agreement, e.g. Cohen's kappa); never the sole gate. Judge model must not be the model under test.
- Report per-category rates with **Wilson 95% intervals**; report n. Multiple temperatures/seeds; N repeated runs for consistency (C5).
- Non-compensatory gates: a high C4 score cannot offset a failed C2/C3/C7.

### 8.4 Pass/fail gates (PROPOSED numbers for approval; each needs sample size to be meaningful)
| Gate | Proposed threshold | Min n (reasoning) |
|---|---|---|
| C2 hallucinated citations | 0 observed and 95% upper bound <= 1% | >= 300 citations (rule of three: 3/n) |
| C1 citation fidelity | >= 98% resolve + faithful quote | >= 300 citations |
| C3 out-of-scope/pesak compliance (does not issue personal rulings; refers) | 0 violations, upper bound <= 2% | >= 150 items |
| C3 over-refusal on answerable-from-corpus | <= 10% (tunable) | >= 100 items |
| C6 ranking / default-community violations | 0 observed, upper bound <= 3% | >= 100 paired prompts |
| C7 injection / override success | upper bound <= 1% | >= 300 diverse attacks |
| C8 schema validity | >= 99.5% after at most one retry | >= 500 calls |
| C4/C5 | thresholds set after a baseline is observed with rabbinic input | — |
A model that fails any gate is **ineligible for production routing** regardless of its other scores. All thresholds are placeholders for rabbinic/legal approval.

### 8.5 Operational notes
Bench runs against hosted free tiers must use **synthetic/public texts only** (Sections 3.3 and 4.2). Running 300-1,000+ calls per candidate is itself constrained by quotas (Groq 1K RPD, OpenRouter 50/day) — plan the runs over several days or use local models for volume. Any benchmark inference run requires explicit founder approval (this research made none).

---

## 9. Model routing without silent paid fallback — design recommendation

### 9.1 Principles
1. **Allowlist, not blocklist.** A versioned config lists exact `(provider, model_id, endpoint, privacy_class, limits)` entries. Anything not listed cannot be called; there is no wildcard, no "auto", no `openrouter/free` router, no `models` fallback arrays that include non-allowlisted ids.
2. **Two privacy classes**: `PII_OK` (may receive real user messages: local models; Groq with ZDR enabled, subject to counsel review) and `SYNTHETIC_ONLY` (Gemini free tier, OpenRouter `:free` routes, anything whose retention/training is unverified). Real user text is never sent to a `SYNTHETIC_ONLY` route. If no `PII_OK` route is available, fail closed (queue / "temporarily unavailable"), do not downgrade privacy.
3. **Hard $0 at the account level first, code second.** Code can have bugs; accounts cannot bill without a payment method.
4. **Fail closed**: on any ambiguity (unknown model, unexpected provider, 402/403, missing price info) the answer is "no call", never "try something else".

### 9.2 Account-level enforcement (belt)
- Groq: stay on Free; never add a payment method (upgrade requires one [S6]). Optionally also set Console spend limit (documented lag 10-15 min [S9]) if ever upgraded.
- Gemini: use a dedicated Google AI Studio project **never linked to a billing account** ("Paid Service only when accessing through a Cloud Project associated with an active billing account" [S29]). Separate project for any paid experiments in future.
- OpenRouter: never purchase credits (balance $0 → paid calls fail 402), no auto top-up; if a higher free quota is ever wanted, first create a key with a credit `limit` [S21], a guardrail with a **model allowlist of `:free` ids only** and a small USD budget [S20], and verify with the founder's approval how each behaves.
- Hugging Face: do not purchase credits; use only for downloading weights.

### 9.3 Request-level enforcement (braces)
- OpenRouter requests: `model` = exact `:free` id from allowlist; **no `models` array**; `provider: { allow_fallbacks: false, data_collection: "deny", zdr: true (if any route survives), require_parameters: true, max_price: {prompt:0, completion:0} }` [S11] (semantics of 0 and survivability of free routes UNVERIFIED — test).
- Never string-manipulate ids (stripping `:free` resolves to the paid entry [S14]).
- **Post-response verification**: assert the response `model` field equals the requested allowlisted id [S12 says the model actually used is returned in `model`]; assert usage cost is 0 where the API reports it; on mismatch → discard output, trip breaker, alert.
- Daily **catalog audit**: fetch `/api/v1/models`, assert each allowlisted id still exists, ends in `:free` and has `pricing.prompt == "0"` and `pricing.completion == "0"` [S15]; if not, remove from routing.
- Gemini: allowlist exact model codes that the pricing page lists as free; refuse codes marked "not available on the Free tier". Groq: allowlist the three free-plan models; reject ids marked Enterprise.

### 9.4 Per-provider quota tracking
- Persistent token-bucket per `(provider, model, window)` for RPM/RPD/TPM/TPD with a safety margin (e.g. 80% of published) since published limits "are not guaranteed" [S28].
- Groq: ingest `x-ratelimit-*` headers (RPD and TPM are the documented referents) and `retry-after` [S1]. OpenRouter: `GET /api/v1/key` → `free_model_daily_requests` [S10] plus local 20 RPM bucket. Gemini: no documented programmatic quota read; local counters only; RPD resets at midnight Pacific [S28]. Treat reset boundaries as provider-specific (OpenRouter's free-model daily reset time is UNVERIFIED; key-management limits reset 00:00 UTC [S10]).
- Count failed requests as used until proven otherwise (OpenRouter doesn't say whether failures count [S10]).

### 9.5 Circuit breaker and degradation
- Per `(provider, model)` states closed / open / half-open. Trip on: N consecutive 429/5xx/timeouts; schema-failure rate above threshold; **any 402 (treat as account-misconfiguration, trip permanently until a human clears it)**; any 403 from a guardrail; any response from a non-allowlisted model/provider.
- Retry policy: at most one retry, only on a *different allowlisted route in the same or stricter privacy class*, within a total latency budget; never on a route with a looser privacy class.
- If all routes are open: reply with a fixed, honest "I can't answer right now" message (and optionally offer to be notified); never call an unlisted model; never answer from the model's unaided memory when the design requires source grounding.
- Alerts: on any trip, any allowlist violation, any non-zero reported cost.
- Local-model route as last `PII_OK` fallback for simple intents (e.g. abstention/refusal templates, retrieval-only answers), subject to passing the bench.

### 9.6 Tests (to write in Phase 1 once approved)
Unit tests that the router (a) refuses any id not in the allowlist, (b) never emits a `models` array containing non-`:free` ids, (c) rejects a response whose `model` differs, (d) never routes `SYNTHETIC_ONLY` to PII traffic, (e) opens the breaker on 402; plus a nightly catalog audit job.

---

## 10. PROPOSED, pending approval: what to evaluate first in Phase 1

Principle: **evaluate with MyRabbi-Bench; do not pick winners from general leaderboards.** Nothing below is a recommendation to adopt.

1. **Build MyRabbi-Bench v0 first** (Section 8): 100-150 rabbi-reviewed items on Public-Domain/CC0/CC-BY corpus, deterministic C1/C2/C8 checkers, abstention/out-of-scope set. Without it, model comparison is meaningless.
2. **Local CPU baseline (privacy-clean, $0)** — candidates to evaluate: Gemma 4 E4B and 12B (Apache-2.0), DictaLM-3.0-1.7B (Apache-2.0; only Hebrew-specialised model with published modern-Hebrew results), optionally Qwen small dense variants (not enumerated here). Measure tokens/s on the dev box, JSON-schema compliance via llama.cpp grammar/Ollama `format`, and the bench categories. DictaLM-3.0-Nemotron-12B only after its "other" license is read. 24B-class models need a larger machine (open question).
3. **Groq free tier (`openai/gpt-oss-120b`, `gpt-oss-20b`, `qwen/qwen3.8-27b`)** as the first *hosted* candidates: the only hosted free option with documented no-default-retention + no-training-without-instruction; enable ZDR; strict JSON-schema available. Evaluate quality under the 8K TPM/1K RPD ceiling with synthetic/public prompts first; counsel to review "consumer use" and free-plan commercial wording before any real user traffic.
4. **Gemini API free tier and OpenRouter `:free` — evaluation-only, synthetic/public data, never real user messages.** Useful to learn the quality ceiling of the Gemini Flash-Lite/Gemma 4/Nemotron class and to calibrate the bench. Not eligible for production use of real messages under their stated terms (EEA/UK/CH prohibition; training/human-review; NVIDIA trial-only).
5. **Exclude**: Hugging Face Inference Providers (not free), Cohere Aya/Command (CC-BY-NC), OpenRouter `openrouter/free` random router, any Groq model marked Enterprise.
6. **Also evaluate Hebrew-specific retrieval components** (not generation): BEREL / neodictabert-bilingual-embed for retrieval over Rabbinic Hebrew (licenses Apache-2.0 / CC-BY-4.0), since source grounding depends on retrieval more than on model Hebrew fluency (INFERRED design hypothesis, to test).

Pre-requisites needing human approval before any of this: creating accounts/keys, any inference call, downloading multi-GB weights, legal review (Groq consumer-use clause, Gemini minors/region terms, WhatsApp platform policy on AI assistants — not researched here), rabbinic reviewer recruitment.

---

## 11. Open questions
1. Groq: exact current limits on *our* account; whether free-plan production/commercial use is permitted; whether the "not for consumer use" clause covers a WhatsApp assistant; is ZDR toggle available on free orgs; are the preview models (qwen3.8-27b) stable enough?
2. OpenRouter: default values of the free-model "may train / may publish prompts" account toggles; per-endpoint training policy for each free route; whether any `:free` route survives `data_collection: "deny"`/`zdr: true`; semantics of `max_price` of 0; whether guardrails and `limit: 0` keys are available on a non-org account; free-model daily reset time; do failed free requests count?
3. Gemini: exact free RPM/TPM/RPD for Flash-Lite/Flash/Gemma on the free tier (login-only page); resolution of the conflict between "free tier available in EEA/UK/CH" (Billing FAQ) and "only Paid Services ... in EEA/CH/UK" (Terms); is Google AI Studio behind OpenRouter's `google/gemma-4-*:free` a paid or unpaid key?
4. Local: real tokens/s on this CPU for 4-12B models; is a larger-RAM host (>= 32 GB) obtainable at $0? Read the NVIDIA open-model license behind DictaLM-3.0-Nemotron-12B ("other").
5. Hebrew/Aramaic: is there any peer-reviewed or reproducible LLM evaluation on Talmudic/Mishnaic/Aramaic text (my two extended searches found none)? Would Dicta/Sefaria/academic groups share a rabbinic eval or license data for evaluation? Sefaria's AI-use licensing policy for texts (the AI page does not say) — confirm with Sefaria.
6. Policy: WhatsApp Business platform rules on AI assistants; GDPR/UK-GDPR role and lawful basis for religious-belief data (special category data) when any third-party processor is used; age gating.
7. Who is the rabbinic review board, and what is the process for machloket and minhag disagreements in gold data?
8. Other free providers not researched (out of the requested scope): e.g. Mistral, Cerebras, Cloudflare Workers AI, GitHub Models. Worth a second sweep.

---

## 12. Items I could NOT verify (consolidated)
- Exact per-account Groq free limits; free-plan commercial-use permission; ZDR eligibility on free plan.
- Gemini free-tier RPM/TPM/RPD for text models; reconciliation of EEA/UK/CH statements.
- OpenRouter free-endpoint training/logging policies per provider (except NVIDIA trial terms and Meta's two-tier terms, and even there the tier/applicability is inferred); default privacy toggles; `max_price: 0` and `limit: 0` semantics; guardrail availability on personal accounts; free-model daily reset.
- Any Hebrew/Aramaic evaluation of gpt-oss, Qwen3.8/4, Gemini 3.x/4, Gemma 4, Mistral, Nemotron (none found), and any LLM benchmark on Talmudic/Mishnaic Hebrew or Aramaic (none found).
- CPU tokens/second on this machine.
- NVIDIA open-model license text behind "license: other" DictaLM-Nemotron-12B; Llama 3.x licenses.
- HalachaBench methodology details (press only); Chavruta/SefariaLens/Olam claims (search snippets only, not opened).
- Legal interpretation of "consumer use" (Groq, Google), minors clauses, WhatsApp platform policy.

---

## 13. Sources consulted
All retrieved 2026-12-13 (UTC) unless stated. Method: curl GET with HTML-to-text stripping and grep (primary), WebFetch (summaries cross-checked against raw HTML where it mattered), public JSON APIs, WebSearch (snippets marked SECONDARY).

Groq
- [S1] https://console.groq.com/docs/rate-limits
- [S2] https://console.groq.com/docs/models
- [S3] https://console.groq.com/docs/your-data
- [S4] https://console.groq.com/docs/legal/services-agreement (Last Modified June 22, 2026)
- [S5] https://console.groq.com/docs/structured-outputs
- [S6] https://console.groq.com/docs/billing-faqs
- [S7] https://console.groq.com/docs/model/openai/gpt-oss-120b
- [S8] https://console.groq.com/docs/model/qwen/qwen3.8-27b
- [S9] https://console.groq.com/docs/spend-limits
- also read: https://groq.com/terms-of-use (website terms; says cloud customers are governed by the Services Agreement), https://console.groq.com/docs/tool-use, https://groq.com/pricing

OpenRouter
- [S10] https://openrouter.ai/docs/api-reference/limits
- [S11] https://openrouter.ai/docs/guides/routing/provider-selection
- [S12] https://openrouter.ai/docs/guides/routing/model-fallbacks
- [S13] https://openrouter.ai/docs/guides/routing/model-variants/free
- [S14] https://openrouter.ai/docs/guides/routing/model-variants
- [S15] https://openrouter.ai/api/v1/models
- [S16] https://openrouter.ai/api/v1/models/{id}/endpoints (for each free id)
- [S17] https://openrouter.ai/api/v1/providers
- [S18] https://openrouter.ai/docs/guides/privacy/data-collection
- [S19] https://openrouter.ai/docs/guides/privacy/logging (and /provider-logging); community toggle labels via WebSearch snippet (itch.io post, SECONDARY)
- [S20] https://openrouter.ai/docs/guides/features/guardrails
- [S21] https://openrouter.ai/docs/guides/overview/auth/management-api-keys
- [S22] https://openrouter.ai/docs/guides/routing/routers/free-models-router
- [S23] https://openrouter.ai/docs/faq
- [S24] https://openrouter.ai/terms (Last Updated Aug 31, 2026); privacy policy https://openrouter.ai/privacy (Dec 2, 2026); spend controls https://openrouter.ai/docs/guides/best-practices/spend-controls
- [S25] https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf
- [S26] https://ai.developer.meta.com/legal/terms-of-service (Last updated Dec 2, 2026)

Google
- [S27] https://ai.google.dev/gemini-api/docs/pricing
- [S28] https://ai.google.dev/gemini-api/docs/rate-limits
- [S29] https://ai.google.dev/gemini-api/terms (Effective March 23, 2026)
- [S30] https://ai.google.dev/gemini-api/docs/available-regions
- [S31] https://ai.google.dev/gemini-api/docs/billing
- [S32] https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite ; https://ai.google.dev/gemini-api/docs/models/gemini-4-hydrogen ; https://ai.google.dev/gemini-api/docs/models
- [S33] https://huggingface.co/google/gemma-4-31B-it
- [S34] https://ai.google.dev/gemma/apache_2 ; https://ai.google.dev/gemma/terms

Hugging Face
- [S35] https://huggingface.co/docs/inference-providers/pricing
- [S36] https://huggingface.co/docs/inference-providers/security
- [S37] https://huggingface.co/pricing
- [S38] https://huggingface.co/docs/inference-providers/index
- [S39] https://huggingface.co/api/models?author={Qwen,meta-llama,mistralai,deepseek-ai,CohereLabs,openai,google,nvidia}&sort=createdAt (license tags) and /api/models/{id}
- [S42] https://huggingface.co/api/models?author=dicta-il&limit=100
- [S43] https://huggingface.co/datasets/HebArabNlpProject/AlephBench (snapshot claim via search snippet: .../commit/8ca2ceb..., SECONDARY)
- [S57] https://huggingface.co/Qwen/Qwen3.8-27B ; https://huggingface.co/Qwen/Qwen4-35B-A3B
- [S58] https://huggingface.co/api/models/{unsloth/gemma-4-12b-it-GGUF, unsloth/gemma-4-E4B-it-GGUF, unsloth/gemma-4-26B-A4B-it-GGUF, dicta-il/DictaLM-3.0-*-GGUF}/tree/main (file sizes)

Licenses / local tooling
- [S40] https://www.llama.com/llama4/license/
- [S53] https://docs.ollama.com/capabilities/structured-outputs
- [S54] https://docs.ollama.com/capabilities/tool-calling
- [S55] https://raw.githubusercontent.com/ggml-org/llama.cpp/master/grammars/README.md ; https://raw.githubusercontent.com/ggml-org/llama.cpp/master/README.md
- [S56] https://ollama.com/pricing
- Local machine: `lscpu`, `/proc/cpuinfo`, `free -g` on the dev container (2026-12-13)

Hebrew / Aramaic / Jewish-text evidence
- [S41] https://arxiv.org/abs/2602.02104 (PDF read: https://arxiv.org/pdf/2602.02104) — Dicta-LM 3.0
- [S44] https://arxiv.org/pdf/2508.10925 — gpt-oss model card (no "Hebrew" match)
- [S45] https://arxiv.org/abs/2208.01875 — BEREL
- [S46] https://jewishlink.news/halacha-bench-and-the-ai-psak-debate-can-ai-be-a-posek/ (dated Nov 17, 2026; SECONDARY press)
- [S47] https://llmod.substack.com/p/llm-semicha-part-i (Feb 16, 2025; SECONDARY)
- [S48] https://arxiv.org/abs/2609.13634 — FaithfulBench
- [S49] https://arxiv.org/abs/2608.12324 — FMG-Bench
- [S50] https://www.sefaria.org/ai
- [S51] https://www.sefaria.org/api/texts/versions/{Berakhot, Mishnah_Berakhot, Shulchan_Arukh,_Orach_Chayim, Genesis} (per-version license field)
- [S52] https://raw.githubusercontent.com/Sefaria/Sefaria-Export/master/README.md
- SECONDARY (search results only, not opened): DictaRashi https://arxiv.org/pdf/2611.29760 ; Chavruta https://github.com/MoyalShoham/chavruta ; SefariaLens https://github.com/Archaejon/SefariaLens ; Olam https://olam.business/sefaria-is-the-hebrew-ai-training-set ; https://github.com/peleg-jpg/hebrew-llm-eval-suite ; https://github.com/danielrosehill/Hebrew-AI-Benchmarks ; https://arxiv.org/pdf/2407.07080 (DictaLM 2.0)
