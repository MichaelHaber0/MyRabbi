#!/usr/bin/env python3
"""Decode/prefill throughput vs thread count on ONE model (idle-machine probe). usage: thread_probe.py MODEL.gguf T"""

import sys
import time
import json
from llama_cpp import Llama

path, T = sys.argv[1], int(sys.argv[2])
llm = Llama(
    model_path=path, n_ctx=2048, n_threads=T, n_threads_batch=T, n_batch=512, seed=0, verbose=False
)
prompt = llm.tokenize(
    ("In the beginning God created the heaven and the earth. " * 40).encode(), add_bos=True
)[:400]
res = {}
for rep in range(2):
    llm.reset()
    t0 = time.perf_counter()
    g = llm.generate(prompt, top_k=1, temp=0.0)
    next(g)
    t1 = time.perf_counter()
    n = 0
    for _ in g:
        n += 1
        if n >= 48:
            break
    t2 = time.perf_counter()
    res = dict(
        threads=T,
        prompt_tokens=len(prompt),
        prefill_s=round(t1 - t0, 2),
        prefill_tps=round(len(prompt) / (t1 - t0), 1),
        decode_tokens=n,
        decode_tps=round(n / (t2 - t1), 2),
    )
print(json.dumps(res))
