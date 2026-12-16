#!/bin/bash
# logs total CPU% of processes other than the benchmark (to quantify timing contamination by other workloads on the shared VM)
while true; do
  echo "$(date +%T) $(ps -eo pcpu,args --no-headers | grep -v run_bench | grep -v 'ps -eo' | awk '{s+=$1} END {printf "other_cpu_pct=%.0f", s}') $(ps -eo pcpu,args --no-headers | grep -v run_bench | sort -rn | head -1 | cut -c1-90)"
  sleep 5
done
