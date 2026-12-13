import time
import os
from llama_cpp import Llama

T = int(os.environ.get("T", "4"))
llm = Llama(
    model_path="weights/dictalm-1.7b-q4km.gguf",
    n_ctx=4096,
    n_threads=T,
    n_threads_batch=T,
    n_batch=512,
    seed=0,
    verbose=False,
)
for text in ["Hello " * 100, "Hello " * 400]:
    toks = llm.tokenize(text.encode(), add_bos=True)
    llm.reset()
    t = time.time()
    g = llm.generate(toks, top_k=1, temp=0.0)
    next(g)
    print(T, len(toks), "prefill s", round(time.time() - t, 2), flush=True)
