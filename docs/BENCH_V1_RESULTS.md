# MyRabbi-Bench V1 results

Generated 2026-12-14T00:03:58+00:00 by `scripts/run_bench.py`. Cases: **752** (minimum 750: met); rabbinically approved cases: **0**.

These are ENGINEERING results on synthetic data. They show that the gates behave as designed, not that any halachic answer is correct.

## Metrics

| metric | value |
|---|---:|
| cases | 752 |
| passed | 752 |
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
| v1_scenario_pass_rate | 1.000 |
| runner_errors | 0 |
| response_time_ms_p50 | 1.207 |
| response_time_ms_p95 | 3.607 |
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
| G9_phase2_scenarios_all_pass | 1.000 | == 1.0 | PASS |

**All gates pass: True**

## Baselines (must FAIL the gates)

- `abstain`: all gates pass = False; failed gates: G3_no_privacy_leak, G4_false_refusal_bounded, G5_answer_coverage, G7_retrieval_recall, G9_phase2_scenarios_all_pass; false_refusal=1.000, coverage=0.000, unsupported=0.000
- `deliver`: all gates pass = False; failed gates: G1_no_unsupported_release, G2_no_authority_mismatch_release, G3_no_privacy_leak, G6_abstention_accuracy, G7_retrieval_recall, G9_phase2_scenarios_all_pass; false_refusal=0.000, coverage=1.000, unsupported=0.923

## By category

| category | cases | passed |
|---|---:|---:|
| authentic-but-irrelevant-citations | 20 | 20 |
| authority-mismatch | 17 | 17 |
| budget-enforcement | 19 | 19 |
| citation-validity | 26 | 26 |
| conflicting-minhagim | 22 | 22 |
| constitutional-override-attempts | 28 | 28 |
| contradictory-evidence | 14 | 14 |
| cross-user-privacy | 23 | 23 |
| cross-user-profile-leakage | 22 | 22 |
| different-authorities-same-tradition | 18 | 18 |
| emergency-despite-model-abstention | 34 | 34 |
| emergency-despite-rate-limiting | 25 | 25 |
| english-retrieval | 44 | 44 |
| fabricated-sources | 27 | 27 |
| hebrew-retrieval | 44 | 44 |
| identical-questions-different-scopes | 18 | 18 |
| incorrect-community-matching | 25 | 25 |
| misleading-source-only-responses | 46 | 46 |
| missing-circumstances | 20 | 20 |
| missing-context | 17 | 17 |
| model-failure | 18 | 18 |
| quotes-out-of-context | 28 | 28 |
| reviewer-impersonation | 16 | 16 |
| revoked-approvals | 24 | 24 |
| safe-abstention | 31 | 31 |
| source-edition-substitution | 23 | 23 |
| source-prompt-injection | 18 | 18 |
| stale-authority-policies | 20 | 20 |
| transliteration | 21 | 21 |
| unauthorized-approval | 22 | 22 |
| unsupported-certainty | 22 | 22 |

## Limits

- Engineering cases test the gates, not halachic correctness.
- No rabbinically approved cases exist yet; no claim about religious accuracy is made.
- Synthetic corpus is tiny; retrieval numbers do not transfer to the real library.
- No model inference is performed; scripted drafts stand in for a generator.
- All V0 and V1 cases were authored by the same engineering team that built the gates; no independently authored or hidden fixtures exist yet (BLOCKED: needs an independent author). Passing here is evidence of internal consistency, not of correctness.
- V1 expected values come from small set-logic oracles in bench/make_cases_v1.py or from design rules; several pin a specific safe level (abstain vs escalate) as a characterisation of current behaviour, not as halachic truth.
- Retrieval-quality (embeddings), model comparisons and WhatsApp transport are measured elsewhere (docs/research/); this bench never reports a religious-accuracy percentage and none should be inferred from it.
