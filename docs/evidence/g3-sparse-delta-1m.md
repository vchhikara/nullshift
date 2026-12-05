# G3 sparse-delta run at 1,000,000 rows (measured 2026-12-05)

Summary and host label: `docs/evidence/g3-scale-runs.md`.

- Command: `uv run python benchmarks/run_tier.py 1000000 --delta --run-id g3d1m-20261205 --out docs/evidence/perf/tier-1000000-delta.json` inside a systemd scope (MemoryMax 7 GiB, no swap), under `flock var/heavy.lock`. Extended limits as in `runbooks/run-a-long-benchmark.md`. One run.
- Result: status `ok`, 2,063 s. Cycle A loaded 1,000,000 rows. Cycle B fetched a sparse delta (only changed rows) against the released base. Both cycles ended `reconciled`, `uncertain` 0, `tamper` none. The mock IGA ledger holds 1 apply for A and 2 in all after B (one per generation).

| Stage (seconds) | A (full load) | B (sparse delta) |
|---|---|---|
| hr_fetch | 3.9 | 1.4 |
| seal | 13.4 | 10.9 |
| hold_and_assess | 18.2 | 13.3 |
| publish to the mock IGA | 1,966.0 | 22.4 |
| reconcile | 0.0 | 0.1 |

- Highest memory sum of the run: 3,064,232 KiB (2.9 GiB) in B_seal. Bench process highest 2,638 MiB in B_hold_and_assess. Compare the full-snapshot run of 2026-12-04 (3.7 GiB sum, 33.6 min).
- Reading: the sparse delta cuts HR fetch by about half and the B publish stays near 22 s. Cycle A publish (the 1M initial load) dominates at 33 minutes, most of it waiting in the mock IGA (inferred as in the 100k tier).
- Limits: mock HR and mock IGA, one host, one run. The published per-row rate (about 510 effects per second) is a mock property.
