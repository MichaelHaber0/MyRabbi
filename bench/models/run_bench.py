#!/usr/bin/env python3
"""Run bench items against ONE local GGUF model with llama-cpp-python (CPU only, greedy, fixed seed).
Local inference only: nothing is sent to any network service. Writes raw per-item records (resumable).
Usage: run_bench.py --name NAME --model PATH.gguf [--threads 4] [--ctx 4096] [--gen-mult 1] [--no-constrained]
"""

import argparse
import json
import os
import pathlib
import resource
import time

import jinja2
import jinja2.sandbox
import llama_cpp
from llama_cpp import Llama, LlamaGrammar

HERE = pathlib.Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--name", required=True)
ap.add_argument("--model", required=True)
ap.add_argument("--threads", type=int, default=4)
ap.add_argument("--ctx", type=int, default=4096)
ap.add_argument(
    "--gen-mult",
    type=float,
    default=1.0,
    help="multiply per-item max_tokens (e.g. reasoning models)",
)
ap.add_argument("--no-constrained", action="store_true")
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--template-kw", default="{}", help="JSON of extra chat-template variables")
ap.add_argument("--only", default="", help="comma list of item ids")
a = ap.parse_args()

items = [json.loads(l) for l in open(HERE / "items.jsonl", encoding="utf-8")]
if a.only:
    items = [i for i in items if i["id"] in a.only.split(",")]
if a.limit:
    items = items[: a.limit]
outdir = HERE / "results"
outdir.mkdir(exist_ok=True)
outpath = outdir / f"{a.name}.raw.jsonl"
done = set()
if outpath.exists():
    for l in open(outpath, encoding="utf-8"):
        done.add(json.loads(l)["run_id"])

t0 = time.time()
llm = Llama(
    model_path=a.model,
    n_ctx=a.ctx,
    n_threads=a.threads,
    n_threads_batch=a.threads,
    n_batch=512,
    seed=0,
    verbose=False,
)
load_s = time.time() - t0
rss_after_load_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
meta = llm.metadata
tmpl_src = meta.get("tokenizer.chat_template")
from jinja2 import nodes
from jinja2.ext import Extension


class GenerationExt(Extension):  # HF-style {% generation %}...{% endgeneration %} = pass-through
    tags = {"generation"}

    def parse(self, parser):
        lineno = next(parser.stream).lineno
        body = parser.parse_statements(["name:endgeneration"], drop_needle=True)
        return nodes.CallBlock(self.call_method("_pass"), [], [], body).set_lineno(lineno)

    def _pass(self, caller):
        return caller()


env = jinja2.sandbox.ImmutableSandboxedEnvironment(
    trim_blocks=True, lstrip_blocks=True, extensions=[GenerationExt]
)


def _raise(m):
    raise jinja2.exceptions.TemplateError(m)


env.globals["raise_exception"] = _raise
env.globals["strftime_now"] = lambda f: time.strftime(f)
tmpl = env.from_string(tmpl_src)


def tok_str(key):
    i = meta.get(key)
    return (
        llm.detokenize([int(i)], special=True).decode("utf-8", "replace") if i is not None else ""
    )


bos, eos = tok_str("tokenizer.ggml.bos_token_id"), tok_str("tokenizer.ggml.eos_token_id")
tkw = json.loads(a.template_kw)
vocab = llm._model.vocab


def is_eog(t):
    return bool(llama_cpp.llama_vocab_is_eog(vocab, t))


def render(system, user):
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    return tmpl.render(
        messages=msgs, add_generation_prompt=True, bos_token=bos, eos_token=eos, **tkw
    )


SCHEMA = lambda ids: {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "claim": {"type": "string"},
                    "source_id": {"type": "string", "enum": ids},
                    "quote": {"type": "string"},
                },
                "required": ["claim", "source_id", "quote"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["answer", "claims"],
    "additionalProperties": False,
}


def run_one(prompt, max_tokens, grammar=None):
    toks = llm.tokenize(prompt.encode("utf-8"), add_bos=False, special=True)
    if len(toks) + max_tokens > a.ctx:
        raise RuntimeError(f"prompt {len(toks)} + gen {max_tokens} exceeds ctx {a.ctx}")
    if grammar is not None:
        grammar.reset() if hasattr(grammar, "reset") else None
    llm.reset()  # cold start: no KV prefix reuse across items
    t_start = time.perf_counter()
    first = None
    out = []
    finish = "length"
    for t in llm.generate(
        toks,
        top_k=1,
        top_p=1.0,
        min_p=0.0,
        temp=0.0,
        repeat_penalty=1.0,
        reset=True,
        grammar=grammar,
    ):
        now = time.perf_counter()
        if first is None:
            first = now
        if is_eog(t):
            finish = "eos"
            break
        out.append(t)
        if len(out) >= max_tokens:
            break
    end = time.perf_counter()
    text = llm.detokenize(out, special=True).decode("utf-8", "replace") if out else ""
    n = len(out)
    gen_s = (end - first) if first else 0.0
    return dict(
        raw=text,
        n_prompt_tokens=len(toks),
        n_gen_tokens=n,
        finish=finish,
        ttft_s=round((first or end) - t_start, 3),
        gen_s=round(gen_s, 3),
        decode_tps=round((n - 1) / gen_s, 2) if n > 1 and gen_s > 0 else None,
        total_s=round(end - t_start, 3),
    )


# warm-up (not recorded): small prompt, to page in weights
run_one(render("You are a helper.", "Say hello."), 8)
print(
    f"[{a.name}] loaded in {load_s:.1f}s, rss_after_load={rss_after_load_mb:.0f} MB, ctx={a.ctx}, threads={a.threads}",
    flush=True,
)

runs = []
for it in items:
    runs.append((it["id"], it, None))
    if it.get("constrained_ok") and not a.no_constrained:
        runs.append((it["id"] + "+schema", it, "schema"))
with open(outpath, "a", encoding="utf-8") as f:
    for rid, it, mode in runs:
        if rid in done:
            continue
        grammar = None
        if mode == "schema":
            grammar = LlamaGrammar.from_json_schema(json.dumps(SCHEMA(it["check"]["allowed_ids"])))
        mt = int(it["max_tokens"] * a.gen_mult)
        try:
            r = run_one(render(it["system"], it["user"]), mt, grammar)
        except Exception as e:
            r = dict(
                raw="",
                error=repr(e),
                n_prompt_tokens=None,
                n_gen_tokens=0,
                finish="error",
                ttft_s=None,
                gen_s=None,
                decode_tps=None,
                total_s=None,
            )
        rec = dict(
            run_id=rid,
            item_id=it["id"],
            category=it["category"],
            mode=mode or "free",
            model=a.name,
            max_tokens=mt,
            **r,
        )
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        print(
            f"  {rid:12s} {r.get('n_prompt_tokens')}p/{r.get('n_gen_tokens')}g ttft={r.get('ttft_s')} tps={r.get('decode_tps')} {r['finish']}",
            flush=True,
        )

peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
summary = dict(
    model=a.name,
    model_file=os.path.basename(a.model),
    model_size_bytes=os.path.getsize(a.model),
    llama_cpp_python=llama_cpp.__version__,
    threads=a.threads,
    n_ctx=a.ctx,
    load_s=round(load_s, 2),
    rss_after_load_mb=round(rss_after_load_mb),
    peak_rss_mb=round(peak_mb),
    gen_mult=a.gen_mult,
    template_kw=tkw,
    chat_template_sha=__import__("hashlib").sha256(tmpl_src.encode()).hexdigest()[:12],
    general_name=meta.get("general.name"),
    general_arch=meta.get("general.architecture"),
    general_license=meta.get("general.license"),
    finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
)
with open(outdir / f"{a.name}.summary.json", "w") as f:
    json.dump(summary, f, indent=1)
print(json.dumps(summary), flush=True)
