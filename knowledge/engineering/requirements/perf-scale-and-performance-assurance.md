## PERF - scale and performance assurance

| ID | Required implementation | Acceptance evidence |
|---|---|---|
| PERF-01 | Full-snapshot and sparse-delta workload definitions, actual row/byte counts, history, tenant concurrency, declared hardware and latency breakdown | Repeat tests at 1k/10k/100k, attempt 1M on capable hardware; report timed-out/skipped and limits, do not claim larger capacity from sparse population tests |
| PERF-02 | Vectorized/chunked diff, bounded feature state, incremental aggregates, deterministic parallel reductions, resource and connection scheduling; complete batch coordination never partition-local release | Complexity/peak RSS/I/O, scan and query profiles; compare initial/optimized baseline on same workload; validate same result and safety |
| PERF-03 | Concurrent ingestion/assessment/review/delivery and history analytics; backpressure, hot-tenant fairness, training isolation; stress and soak test | p50/p95/p99 where supported, memory/CPU/disk/WAL/locks/queue, failures, timeouts and backlog; source/human/target time separate |
| PERF-04 | Measured scaling triggers for additional workers, partition/compaction, object store, workflow runtime, stream platform, analytical DB, sharding/HA | ADR with observed bottleneck, hypothesis, cost and repeat measurements, failure semantics; no distributed infrastructure for appearance |

