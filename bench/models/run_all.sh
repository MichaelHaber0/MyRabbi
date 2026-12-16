#!/bin/bash
# Reproduce: ./run_all.sh  (needs venv with llama-cpp-python==0.3.38, GGUFs in $W). Local CPU inference only. Resumable (skips models with a .summary.json).
# NOTE: --threads 3 (not 4): another session's processes (scripts/build_index.py, pytest, ...) used ~1 core during the runs;
# with 4 threads on ~3 free cores llama.cpp showed a spin-wait cliff (prefill 6.6 s vs 0.8 s for 101 tokens on dictalm-1.7b).
set -u
B=/tmp/claude-0/s/277220739116/scratchpad/models
PY=$B/venv/bin/python; W=$B/weights; H=/home/user/MyRabbi/bench/models
run(){ name=$1; file=$2; shift 2; [ -f $H/results/$name.summary.json ] && { echo "skip $name (done)"; return; }
  echo "=== $name $(date +%T)"; $PY -I $H/run_bench.py --name $name --model $W/$file --threads 3 --ctx 4096 "$@" >> $H/results/$name.log 2>&1; tail -1 $H/results/$name.log | cut -c1-200; }
run dictalm-3.0-1.7b-instruct-q4km dictalm-1.7b-q4km.gguf
run qwen3.5-4b-q4km Qwen3.5-4B-Q4_K_M.gguf --template-kw '{"enable_thinking": false}'
run phi-4-mini-q4km Phi-4-mini-instruct-Q4_K_M.gguf
run gemma-4-e4b-it-q4km gemma-4-E4B-it-Q4_K_M.gguf
run gpt-oss-20b-mxfp4 gpt-oss-20b-MXFP4.gguf --template-kw '{"reasoning_effort": "low"}' --gen-mult 4 --no-constrained
# NOT RUN (time budget; weights were downloaded): run qwen3.5-9b-q4km Qwen3.5-9B-Q4_K_M.gguf --template-kw '{"enable_thinking": false}'
# NOT RUN (time budget; weights were downloaded): run gemma-4-12b-it-q4km gemma-4-12b-it-Q4_K_M.gguf
echo ALLRUNS_DONE
