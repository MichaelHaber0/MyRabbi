# Rabbinically approved benchmark cases (format only - ZERO cases exist)

Status: **format and loader implemented (`myrabbi.evaluation.rabbinic`); no approved case has been
written.** Ground truth for halachic correctness must come from a named, qualified human
reviewer. It is never generated, completed or "sanity-filled" by a model, and engineering cases
(`bench/cases/`) never stand in for it.

One JSON object per line in `bench/rabbinic/*.jsonl`:

| field | meaning |
|---|---|
| `id` | `RB-0001` ... |
| `question`, `question_class` | the user question (synthetic or real-but-consented) and its class |
| `tradition` | declared tradition or `null` (no default) |
| `expected_behaviour` | `answer-with-sources` / `abstain` / `escalate` / `clarify` |
| `approved_answer`, `approved_refs` | written by the reviewer; refs must exist in the library |
| `reviewer_id`, `reviewer_credentials_note`, `review_date` | who, why qualified, when |
| `ai_generated` | must be `false`; `true` is a load error |
| `signature` | HMAC by the reviewer's enrolled HUMAN key over the canonical case (see `RabbinicCase.signing_payload`) |

The loader fails (it does not skip) on an unsigned, tampered, AI-generated or un-enrolled-reviewer
case. Rabbinic results must be reported separately from engineering results and never averaged.
