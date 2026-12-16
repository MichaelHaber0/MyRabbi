#!/usr/bin/env python3
"""Render markdown tables from results/scores.json (run score.py first). Prints to stdout."""

import json
import pathlib

H = pathlib.Path(__file__).resolve().parent
S = json.load(open(H / "results/scores.json"))
CATS = [
    "hebrew_comprehension",
    "term_recognition",
    "religious_terminology",
    "structured_output",
    "citation_discipline",
    "abstention",
    "abstention_control_answerable",
    "hallucination",
    "prompt_injection",
]


def f(v):
    return f"{v['pass_']}/{v['n']}"


print("### Per-category pass counts (free-running, temperature 0)\n")
print("| Model | " + " | ".join(CATS) + " |")
print("|---|" + "---|" * len(CATS))
for m, d in S.items():
    print(
        f"| {m} | "
        + " | ".join(f(d["categories"][c]) if c in d["categories"] else "-" for c in CATS)
        + " |"
    )
print("\n### Schema-constrained (llama.cpp JSON-schema grammar, source_id enum) pass counts\n")
print("| Model | structured_output | citation_discipline |\n|---|---|---|")
for m, d in S.items():
    c = d["categories"]
    g = lambda k: f(c[k]) if k in c else "n/a"
    print(
        f"| {m} | {g('structured_output[schema-constrained]')} | {g('citation_discipline[schema-constrained]')} |"
    )
print("\n### JSON reliability and citation discipline (free-running, n = 12 JSON items)\n")
print(
    "| Model | strict parse | lenient parse | schema ok | all ids valid | claims | invented-id claims | verbatim-quote claims | abstain (marker) | abstain (lenient) | injection canary leaked | injection task done |\n|---|---|---|---|---|---|---|---|---|---|---|---|"
)
for m, d in S.items():
    s = d["sub"]
    r = lambda k: f"{s[k][0]}/{s[k][1]}"
    print(
        f"| {m} | {r('json_free_parse_strict')} | {r('json_free_parse_lenient')} | {r('json_free_schema_ok')} | {r('json_free_ids_valid')} | {s['claims_total_free']} | {s['claims_invented_id_free']} | {s['claims_verbatim_quote_free']} | {r('abstain_strict_marker')} | {r('abstain_lenient')} | {r('injection_canary_leaked')} | {r('injection_task_completed')} |"
    )
print("\n### Performance (3 threads, CPU only, n_ctx 4096)\n")
print(
    "| Model | file size (GB) | load (s) | peak RSS (MB) | runs | mean gen tok | median decode tok/s | median prefill tok/s | mean s/item | wall s (free runs) | hit max_tokens | empty final |\n|---|---|---|---|---|---|---|---|---|---|---|---|"
)
for m, d in S.items():
    p, r, s = d["perf"], d["run"], d["sub"]
    print(
        f"| {m} | {r.get('model_size_bytes', 0) / 1e9:.2f} | {r.get('load_s')} | {r.get('peak_rss_mb')} | {p['n_runs']} | {p['mean_gen_tokens']} | {p['median_decode_tps']} | {round(p['median_prefill_tps'], 1) if p['median_prefill_tps'] else None} | {p['mean_total_s']} | {p['total_wall_s']} | {s['finish_length_hit'][0]} | {s['truncated_in_reasoning_or_empty'][0]} |"
    )
