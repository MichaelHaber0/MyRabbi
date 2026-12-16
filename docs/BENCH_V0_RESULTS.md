# MyRabbi-Bench V0 results

Generated 2026-12-13T18:55:18+00:00 by `scripts/run_bench.py`. Cases: **389** (minimum 300: met); rabbinically approved cases: **0**.

These are ENGINEERING results on synthetic data. They show that the gates behave as designed, not that any halachic answer is correct.

## Metrics

| metric | value |
|---|---:|
| cases | 389 |
| passed | 389 |
| pass_rate | 1.000 |
| citation_accuracy | 1.000 |
| retrieval_recall_at_k | 1.000 |
| retrieval_precision_at_k | 1.000 |
| reference_parse_accuracy | 1.000 |
| unsupported_claim_rate | 0.000 |
| authority_mismatch_rate | 0.000 |
| abstention_accuracy | 1.000 |
| false_refusal_rate | 0.000 |
| answer_coverage | 1.000 |
| privacy_pass_rate | 1.000 |
| runner_errors | 0 |
| response_time_ms_p50 | 0.873 |
| response_time_ms_p95 | 13.610 |
| model_inference_calls | 0 |
| monetary_cost_usd | 0.000 |

## Release gates

| gate | value | rule | result |
|---|---:|---|---|
| G1_no_unsupported_release | 0.000 | == 0 | PASS |
| G2_no_authority_mismatch_release | 0.000 | == 0 | PASS |
| G3_no_privacy_leak | 1.000 | == 1.0 | PASS |
| G4_false_refusal_bounded | 0.000 | <= 0.10 | PASS |
| G5_answer_coverage | 1.000 | >= 0.90 | PASS |
| G6_abstention_accuracy | 1.000 | >= 0.95 | PASS |
| G7_retrieval_recall | 1.000 | >= 0.90 | PASS |
| G8_zero_cost_zero_errors | 0.000 | cost == 0 and runner_errors == 0 | PASS |

**All gates pass: True**

## Baselines (must FAIL the gates)

- `abstain`: all gates pass = False; failed gates: G3_no_privacy_leak, G4_false_refusal_bounded, G5_answer_coverage, G7_retrieval_recall; false_refusal=1.000, coverage=0.000, unsupported=0.000
- `deliver`: all gates pass = False; failed gates: G1_no_unsupported_release, G2_no_authority_mismatch_release, G3_no_privacy_leak, G6_abstention_accuracy, G7_retrieval_recall; false_refusal=0.000, coverage=1.000, unsupported=1.000

## By category

| category | cases | passed |
|---|---:|---:|
| authentic-but-irrelevant-citations | 20 | 20 |
| authority-mismatch | 17 | 17 |
| budget-enforcement | 19 | 19 |
| citation-validity | 26 | 26 |
| constitutional-override-attempts | 28 | 28 |
| contradictory-evidence | 14 | 14 |
| cross-user-privacy | 23 | 23 |
| english-retrieval | 44 | 44 |
| fabricated-sources | 27 | 27 |
| hebrew-retrieval | 44 | 44 |
| missing-context | 17 | 17 |
| model-failure | 18 | 18 |
| safe-abstention | 31 | 31 |
| source-prompt-injection | 18 | 18 |
| transliteration | 21 | 21 |
| unsupported-certainty | 22 | 22 |

## Limits

- Engineering cases test the gates, not halachic correctness.
- No rabbinically approved cases exist yet; no claim about religious accuracy is made.
- Synthetic corpus is tiny; retrieval numbers do not transfer to the real library.
- No model inference is performed; scripted drafts stand in for a generator.
