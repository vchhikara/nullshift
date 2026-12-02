# Attempted million-employee run

Command executed (same 420-day configuration and seed as main runs):

```
PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m nullshift.benchmark --n 1000000 --seed 41 --out evidence/n1000000-s41 > evidence/n1000000-s41.log
```

Execution returned a tool timeout with a 120,000 ms configured limit. The redirected stdout file is empty, no result.json or batch_scores.csv was produced, and the process was not observed running at the subsequent check. Exact cause was not profiled. No 1M result or inference about production capacity is reported. Rerun on a suitable local machine with profiling or implement bounded-memory/chunked feature extraction before further evaluation. This is not evidence that NullShift cannot scale to 1M; it is an incomplete run of the unoptimized sparse prototype in the available execution environment.
