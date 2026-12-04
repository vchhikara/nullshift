# PERF-01 to PERF-04: workload tiers (2026-12-03)

Code: `benchmarks/run_tier.py`. Smoke test: `tests/perf/test_tier_1k.py`. Raw results: `tier-<rows>.json` in this folder. Design record: `PLAN.md` decision "M5 design". Labels: all numbers are MEASURED. The tier files hold the last run of each tier. The runs repeated while the instrumentation changed (CPU split, then PostgreSQL CPU, then the full publisher report): 1k and 10k ran 3 or more times, 100k ran 5 times (the last with `--no-b` for the drill). Repeat data for 100k, cycle A: total 221, 216, 207, 210 and 204 s, publish 204, 197, 194, 192 and 197 s (the first two runs had an older script version). The repeats are too few and too uneven for p50, p95 or p99, and none is claimed.

## Workload (declared)

- One tenant, one domain, one HR source. Real PostgreSQL 18.6 (rootless), real file artifact store on NVMe, mock HR and mock IGA as separate processes. Default `Limits` (2,000,000 rows, 10,000 parts), page size 5,000 rows, HR client timeout 60 s (the default is 5 s). The publisher and reconciler use the real classes with their defaults (lease TTL 30 s).
- Cycle A: full snapshot of N rows into an empty base. Cycle B: full snapshot of the same N rows, 1 percent of rows with another department, against the released base of A. Rows are an org tree (row k reports to row k/2), 1 percent privileged, 50 departments.
- Stages: HR fetch (source and transport), seal (diff included), hold and assess (champion model, frozen detector and impact code), approve, publish to the mock IGA, reconcile by readback. The HR publish setup is not part of the service time.
- Not run: sparse delta snapshots, three concurrent tenants, history analytics next to ingestion, stress to saturation, soak. These PERF-01 and PERF-03 items are open.

## Hardware and limits

Intel Core i5-1335U (12 logical CPUs, 2 threads per core, max 4.6 GHz), 15 GiB RAM, 8 GiB swap, NVMe ext4 (191 GiB free), Linux 7.0.0-44, Python 3.14.4. The source objectives assume 8 cores and 32 GiB. This host is shared with other stream: at the start of the 1M attempt `free` showed about 12 GiB used, swap full, and 3.3 GiB available. Timings of the larger tiers may include noise from that load.

## Results

| Stage (wall seconds) | 1,000 A | 1,000 B | 10,000 A | 10,000 B | 100,000 A | 100,000 B |
|---|---|---|---|---|---|---|
| hr_fetch | 0.04 | 0.03 | 0.08 | 0.06 | 0.49 | 0.35 |
| seal | 0.07 | 0.05 | 0.24 | 0.17 | 1.26 | 2.34 |
| hold_and_assess | 1.00 | 0.96 | 1.21 | 1.10 | 2.37 | 2.45 |
| approve | 0.03 | 0.02 | 0.03 | 0.03 | 0.05 | 0.04 |
| publish | 1.39 | 0.08 | 17.92 | 0.28 | 192.10 | 5.55 |
| reconcile | 0.06 | 0.04 | 0.06 | 0.05 | 0.05 | 0.04 |
| NullShift stages total (seal, assess, approve, publish, reconcile) | 2.5 | 1.2 | 19.5 | 1.6 | 195.8 | 10.4 |
| NullShift CPU in those stages (bench process) | 1.1 | 1.1 | 1.4 | 1.3 | 3.6 | 4.1 |
| Mock IGA CPU in publish | 0.3 | 0.0 | 2.8 | 0.1 | 26.3 | 1.0 |

| Run | Status | Total s | Peak RSS MiB (bench / mock HR / mock IGA) | Artifact bytes |
|---|---|---|---|---|
| 1,000 rows | ok | 4.88 | 233 / 54 / 59 | 449,304 |
| 10,000 rows | ok | 22.62 | 259 / 66 / 79 | 4,311,025 |
| 100,000 rows | ok | 209.82 | 544 / 196 / 277 | 43,740,118 |
| 1,000,000 rows | blocked: MemAvailable under 1.5 GiB, in stage A_seal | 12.19 | 1692 / 759 / 55 | not reached |

## What the numbers show

- 1k to 100k all finished and every release reconciled with exactly one effect in the target ledger per cycle.
- NullShift's own work at 100k (seal, assess, approve, reconcile) takes about 3.7 s for cycle A. Seal plus assess for 100k rows is about 3.6 s (A) and 4.8 s (B), one run each. The planning target "seal to decision at most 60 s for 100k" is met in this one run, with no p95.
- Hold and assess costs about 1 s at 1k rows and 2.4 s at 100k. Most of the 1 s is fixed. Loading the model refits it and compares the fingerprint (inferred from reading `registry.load_model`, no profile was taken).
- Publish is the long stage: 192 s at 100k (A), 18 s at 10k, 1.4 s at 1k. NullShift's CPU in it is 0.2 s and PostgreSQL CPU is 0.04 s. The mock IGA used 26 s CPU. The remaining wall time is the mock IGA waiting. By reading `services/mock_iga/app.py`, the mock writes one ledger row per effect and per statement (INFERRED as the cause, the disk wait was not measured). This is the cost of the mock target. It says nothing about NullShift or about a real IGA.
- Finding: the publisher lease has a fixed 30 s TTL and no renewal. In the 100k cycle A the push took longer than that. The database refused the publisher's own confirmation (`stale or expired fencing token`), the operation stayed open, and the reconciler confirmed it by readback. The target ledger holds one apply. This is the safe path working as designed, and it shows that a slow target turns a normal release into a refuse-then-reconcile release. Open work: lease renewal or a TTL tied to payload size. No code was changed for it.
- Frozen detector and impact files were not touched. No bottleneck was found in them at these sizes (assess 2.4 s at 100k).

## 1M rows: not completed

A host-protection guard stopped the run in stage `A_seal` after 12 s, because available memory fell under 1.5 GiB (the sum of process RSS was 2.4 GiB, the host had about 3.3 GiB available at the start). The section 9 condition (peak RSS over 10 GiB, or 60 min) was not reached. Stages that finished before the stop: HR publish setup 3.0 s, HR fetch 4.1 s (200 parts). The 1M tier is therefore neither passed nor failed. The stop shows the host state at that time and does not measure the code's own limit. The 100k peak (bench 544 MiB, mock HR 196 MiB, mock IGA 277 MiB) suggests about 10 times more at 1M, which is a linear guess and not a measurement. A rerun needs an idle host (about 6 GiB or more free).

## Backup and restore timing (SRE-03, same runs with `--drill`)

| Data | Dump bytes | Artifact files and bytes | Backup s | Restore s | Artifacts verified |
|---|---|---|---|---|---|
| 10k rows, 2 cycles | 232,711 | 9 files, 4,311,025 | 0.11 | 0.30 | 9 of 9 |
| 100k rows, cycle A only | 857,581 | 23 files, 22,311,434 | 0.23 | 0.57 | 23 of 23 |

These are the RTO inputs for this one configuration (one cluster, one file store, no WAL archive, small control-plane rows because the payloads live in the artifact store). RPO equals the age of the last backup, since nothing archives WAL. The disaster targets (RPO 15 min, RTO 1 h) are not shown met in a deployment sense: no backup schedule exists, and only the restore time was measured. Files: `drill-10000.json`, `drill-100000.json`.

## PERF-02, PERF-04

- PERF-02 (optimized against initial): not done. The measured bottleneck is outside NullShift code (mock target) and the one NullShift limit found (lease TTL) is a design item. No code was optimized, so no before and after exists. Feature code in the frozen files was not examined for speed.
- PERF-04 (scaling triggers): no trigger fired. NullShift CPU at 100k is about 8 s in a 210 s run, PostgreSQL CPU is small, and no queue was built. No ADR for extra infrastructure is written, since the evidence does not call for any. The 1M and concurrency questions stay open.

## Repeat

```bash
uv run python benchmarks/run_tier.py 100000   # writes docs/evidence/perf/tier-100000.json
```

## Re-run after lease renewal (2026-12-04)

Migration 0008 adds `ns_renew_lease`. The publisher and the reconciler now extend their lease every third of its time while they work (`src/nullshift/delivery/heartbeat.py`). The 100k run was repeated: `uv run python benchmarks/run_tier.py 100000`. File: `tier-100000-after-lease-renewal.json`.

| | Before (2026-12-03) | After (2026-12-04) |
|---|---|---|
| Cycle A publish, confirmed | 0 (refused: `stale or expired fencing token`) | 1 |
| Cycle A publish, seconds | 192.1 | 233.6 |
| Reconciled | 1 | 1 |
| Target apply log, cycle A | 1 | 1 |

Label: measured, one run each. The publish took longer in the second run because a Rust compile ran on the same computer at the same time. The seconds are not a speed comparison. The point is that a send longer than 30 s now confirms. The lease stayed alive for about 4 minutes. A worker that hangs forever would also keep its lease alive. The HTTP timeout of the IGA client ends such a send, and `uncertain` handling takes over.
