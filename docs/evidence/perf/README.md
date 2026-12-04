# PERF-01 to PERF-04: workload tiers (2026-12-03)

Code: `benchmarks/run_tier.py`. Smoke test: `tests/perf/test_tier_1k.py`. Raw results: `tier-<rows>.json` in this folder. Design record: `PLAN.md` decision "M5 design". Labels: all numbers are MEASURED. The tier files hold the last run of each tier. The runs repeated while the instrumentation changed (CPU split, then PostgreSQL CPU, then the full publisher report): 1k and 10k ran 3 or more times, 100k ran 5 times (the last with `--no-b` for the drill). Repeat data for 100k, cycle A: total 221, 216, 207, 210 and 204 s, publish 204, 197, 194, 192 and 197 s (the first two runs had an older script version). The repeats are too few and too uneven for p50, p95 or p99, and none is claimed.

## Workload (declared)

- One tenant, one domain, one HR source. Real PostgreSQL 18.6 (rootless), real file artifact store on NVMe, mock HR and mock IGA as separate processes. Default `Limits` (2,000,000 rows, 10,000 parts), page size 5,000 rows, HR client timeout 60 s (the default is 5 s). The publisher and reconciler use the real classes with their defaults (lease TTL 30 s).
- Cycle A: full snapshot of N rows into an empty base. Cycle B: full snapshot of the same N rows, 1 percent of rows with another department, against the released base of A. Rows are an org tree (row k reports to row k/2), 1 percent privileged, 50 departments.
- Stages: HR fetch (source and transport), seal (diff included), hold and assess (champion model, frozen detector and impact code), approve, publish to the mock IGA, reconcile by readback. The HR publish setup is not part of the service time.
- Not run: sparse delta snapshots, three concurrent tenants, history analytics next to ingestion, stress to saturation, soak. These PERF-01 and PERF-03 items are open. (The first 100k and earlier tier files date from 2026-12-03.)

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
| 1,000,000 rows (extended limits, 2026-12-04) | ok | 2015.4 | 2591 / 1301 / 2130 | 446,140,363 |

## What the numbers show

- 1k to 100k all finished and every release reconciled with exactly one effect in the target ledger per cycle.
- NullShift's own work at 100k (seal, assess, approve, reconcile) takes about 3.7 s for cycle A. Seal plus assess for 100k rows is about 3.6 s (A) and 4.8 s (B), one run each. The planning target "seal to decision at most 60 s for 100k" is met in this one run, with no p95.
- Hold and assess costs about 1 s at 1k rows and 2.4 s at 100k. Most of the 1 s is fixed. Loading the model refits it and compares the fingerprint (inferred from reading `registry.load_model`, no profile was taken).
- Publish is the long stage: 192 s at 100k (A), 18 s at 10k, 1.4 s at 1k. NullShift's CPU in it is 0.2 s and PostgreSQL CPU is 0.04 s. The mock IGA used 26 s CPU. The remaining wall time is the mock IGA waiting. By reading `services/mock_iga/app.py`, the mock writes one ledger row per effect and per statement (INFERRED as the cause, the disk wait was not measured). This is the cost of the mock target. It says nothing about NullShift or about a real IGA.
- Finding: the publisher lease has a fixed 30 s TTL and no renewal. In the 100k cycle A the push took longer than that. The database refused the publisher's own confirmation (`stale or expired fencing token`), the operation stayed open, and the reconciler confirmed it by readback. The target ledger holds one apply. This is the safe path working as designed, and it shows that a slow target turns a normal release into a refuse-then-reconcile release. Open work: lease renewal or a TTL tied to payload size. No code was changed for it.
- Frozen detector and impact files were not touched. No bottleneck was found in them at these sizes (assess 2.4 s at 100k).

## 1M rows: finished (2026-12-04, EXTENDED-LIMIT run)

Label: MEASURED, one run. Run ID `m1m-20261204`, file `tier-1000000.json`, command `uv run python benchmarks/run_tier.py 1000000 --run-id m1m-20261204`, started 16:49:41 and ended about 17:23 the same day, host idle (dev stack stopped, 8.2 GiB available at the start, no other benchmark). Code: commit `8ce0bd8` (pause, resume, checkpoints, guards). Versions: PostgreSQL 18.6, Python 3.14.4, Linux 7.0.0-44.

Limits of this run (owner decision 2026-12-04, PLAN.md): RSS sum at most 8 GiB, MemAvailable at least 1 GiB, stall check 30 minutes, NO wall-clock limit, mock IGA client timeout 6 hours. The section 9 condition of `docs/plan-detail.md` (10 GiB and 60 minutes) was replaced by these limits. This run is therefore labeled an extended-limit run and is kept apart from the section 9 condition. Both figures lie inside the old limits (peak 3.6 GiB, 33.6 minutes), but no guard of the old limits was active.

Result: status `ok`, 2,015 s active time (33.6 min), no pause, one session (the resume path did not run at 1M, see below). Cycle A loaded 1,000,000 rows (200 parts). Cycle B was a second full snapshot with 10,000 changed rows (1 percent).

| Stage (wall seconds) | A (initial load) | B (1 percent changed) |
|---|---|---|
| HR publish setup (not service time) | 2.8 | 5.7 |
| hr_fetch | 2.6 | 2.6 |
| seal (diff and artifact writes) | 8.5 | 12.2 |
| hold_and_assess | 11.8 | 13.1 |
| approve | 0.02 | 0.02 |
| publish to the mock IGA | 1,928.3 | 25.1 |
| reconcile | 0.04 | 0.06 |
| NullShift stages without publish | 20.4 | 25.4 |

| Peak RSS (MiB, highest sampled in the stage) | Benchmark | Mock HR | Mock IGA | Sum |
|---|---|---|---|---|
| A_seal | 1,392 | 694 | not running | 2,087 |
| A_hold_and_assess | 1,915 | not running | not running | 1,915 |
| A_publish | 406 | not running | 1,250 | 1,655 |
| B_hr_fetch | 467 | 1,215 | not running | 1,682 |
| B_seal (highest of the run) | 2,428 | 1,215 | not running | 3,643 |
| B_hold_and_assess | 2,203 | not running | not running | 2,203 |
| B_publish | 507 | not running | 2,130 | 2,625 |

CPU in seconds: A_publish used 144 s in the mock IGA, 2.5 s in the benchmark process and 0.4 s in all PostgreSQL processes. A_seal used 8.4 s and A_hold_and_assess 9.8 s in the benchmark. Database size after cycle A 21.5 MiB and after B 25.0 MiB (control-plane rows only, the payloads live in the artifact store of 446 MB). WAL directory 64 MiB (fixed size, it does not show the volume written). Lock waits sampled every 30 s: none (0).

Checks at the end: batch `reconciled` and operation `CONFIRMED` in both cycles. The target ledger (read from the mock's SQLite file by the benchmark as oracle) holds exactly one apply per generation (2 in all), 1,000,000 effects for A and 10,000 for B, equal to the diff counts (`added` and `changed`). The publisher report shows one confirmed, zero uncertain, zero refused. The lease heartbeat kept the lease alive for 32 minutes of send time.

What stays open at 1M: the pause and resume path was tested at 1k and 10k only (`tests/perf/test_tier_resume.py`). It did not run in the 1M run. Cycle A publish took 32 minutes in the mock IGA: 144 s of CPU and the rest waiting (INFERRED, as at 100k: the mock writes one ledger row per effect and per statement). A real IGA is not measured. The bottleneck is in the mock target. The frozen detector and impact code did not show up: assess took 11.8 s and 13.1 s at 1M. Nothing was optimized.

Memory prediction check: the 100k run on the new code peaked at 655 MiB sum (B_seal). Times ten gives 6.5 GiB, the 1M run measured 3.6 GiB. Starting each mock only for the stages that need it and streaming the mock HR request body (no list of 1M rows in the benchmark) explains the gap (INFERRED, not isolated by an experiment).

## Changes to the benchmark script for long runs (2026-12-04)

Pause file `var/bench.pause`, a state file after every stage (mode 0600, atomic) in `var/bench/<run-id>/`, resume with the same run ID, guards (RSS 8 GiB, MemAvailable 1 GiB, stall check 30 minutes, no time limit), a heartbeat log every 30 s, and `--pause`, `--resume`, `--status`, `--clean`. Runbook: `runbooks/run-a-long-benchmark.md`. Tests (`tests/perf/test_tier_resume.py`) include a 10k pause of 33 s twice (longer than the 30 s lease TTL), kill -9 at six points followed by a resume (the final content digests and ledger counts equal a plain run), a kill between "attempt committed" and the send (the run ends blocked and never resends), a changed artifact (resume refused, exit 4), and a guard stop followed by a resume. One bug was found by these tests and fixed: the stall signal watched the wrong folder for the ledger file. The 100k run on the new script (`tier-100000-resumable.json`): ok, 202 s, publish 188.6 s, peak RSS sum 655 MiB, ledger equal to the diff.

## Repeats of 1k and 10k (3 runs each, 2026-12-04)

Files: `repeats/tier-<rows>-run<i>.json`. MEASURED, same host and code. Median and range of three runs, in seconds. Three samples allow no p95 or p99, and none is claimed.

| Stage | 1k median (min to max) | 10k median (min to max) |
|---|---|---|
| A_seal | 0.043 (0.039 to 0.052) | 0.099 (0.099 to 0.105) |
| A_hold_and_assess | 0.762 (0.755 to 0.872) | 0.791 (0.763 to 0.796) |
| A_publish | 1.246 (1.208 to 1.326) | 16.66 (15.70 to 18.11) |
| B_seal | 0.051 (0.042 to 0.055) | 0.139 (0.131 to 0.363) |
| B_hold_and_assess | 0.751 (0.740 to 0.806) | 0.828 (0.822 to 0.857) |
| B_publish | 0.066 (0.060 to 0.068) | 0.217 (0.216 to 0.822) |
| Total active time | 5.57 (5.36 to 5.63) | 22.09 (20.12 to 22.52) |

## Sparse deltas (`--delta`, 2026-12-04)

MEASURED, one run each, files `tier-10000-delta.json` and `tier-100000-delta.json`. Cycle B fetches a delta from generation 1 (only the changed rows) instead of a full snapshot.

| Tier | B diff `changed` | B ledger effects | B hr_fetch s | B seal s | B assess s | B publish s | Peak RSS sum MiB | Status |
|---|---|---|---|---|---|---|---|---|
| 10k | 100 | 100 | 0.02 | 0.11 | 0.79 | 0.21 | 340 | ok |
| 100k | 1,000 | 1,000 | 0.11 | 0.90 | 1.76 | 1.77 | 619 | ok |

Both runs reconcile with one apply per generation and a ledger equal to the diff. A delta at 1M did not run.

## Not run (still open)

Three concurrent tenants (PERF-03). The script has no multi-tenant mode, and building one (several tenants, domains and models, concurrent publishers) is a separate task. A sparse delta at 1M. Not shown by any result here: real HR data, a real IGA, other hardware, soak, saturation.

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
