# G3 scale runs: two tenants, saturation, soak, 1M sparse delta (measured 2026-12-05)

All results are host-bound: one host, Linux x86_64, 15 GiB RAM, 12 CPUs, shared with other stream (a mutation run and other test runs used the host during these runs). Mock HR and mock IGA run as separate processes. Reviewers are scripts. No claim applies to other hardware.
Heavy runs held `flock` on `var/heavy.lock` of the main checkout. Tests ran with `NS_SECRETS` set to the main checkout's `var/secrets`.

## Summary against ADR-0017 "done means" (G3)

| Item | Result |
|---|---|
| (1) Two tenants, interleaved, no cross-reads | PASS (measured) |
| (2) Saturation stop rule | PASS for the gateway over HTTP and for the review app in process (measured) |
| (3) Soak 30 min, memory flat within 10% after 5 min, no hold left | FAIL on memory (1.70x). No hold left behind and no error lines: PASS |
| (4) 1M sparse delta with peak memory | PASS, run of 2026-12-05, not repeated (see below) |

## (1) Two tenants

Test: `tests/perf/test_multitenant_review.py`. Command: `uv run pytest tests/perf/test_multitenant_review.py`. Result: passed (16 s).
Method: tenants A and B each have their own domain. In 4 rounds the test seals one batch of A and one of B (real ingest path), then reads and decides through the real review app (in-process app, real PostgreSQL) with reviewer and approver tokens of each tenant. The real `nullshift.worker publish` and `reconcile` processes deliver both tenants to the mock IGA process.
Observed per round: the own batch is in the own list and opens (200). The other tenant's batch is not in the list and gives 404. A recommend or approve of the other tenant's batch is refused (403, 404 or 409, whichever the app gives). After the refusals no decision row, no recommendation and no state change exists. After 4 rounds the ledger holds 8 applies, generations 1 to 4 once each per domain, 4 approvals per tenant, no unapproved effect, model invariants hold per tenant.
Also kept: `tests/perf/test_multitenant_soak.py::test_three_tenants_release_concurrently_without_crossing` (three tenants deliver at the same time, row security shows one batch per tenant, no foreign artifact in a tenant store).
Limits: two tenants, 8 rows per batch, one review app process (in process), one mock target. Row security was checked through the app and the test queries, not by a separate attack tool. The 409 on a cross decision does not say which rule refused it. The checks that follow show no effect.

## (2) Saturation

Gateway over HTTP: `tests/perf/test_gateway_saturation.py` (the gateway runs as its own process with the `ns_gateway` role).
Command: `NS_SAT_RATE=6000 NS_SAT_CLIENTS=10,50,150,300 NS_SAT_SECONDS=20 uv run pytest tests/perf/test_gateway_saturation.py -s`. One token takes the whole load. The probe sends a bad cursor, so the normal answer is 400. Result: passed, 92 s. Observed (answers per step, 20 s each):

| Clients | Answers | First 429 |
|---|---|---|
| 10 | 3,018 x 400 | none |
| 50 | 2,982 x 400, 9,660 x 429 | after 10.9 s |
| 150 | 19,575 x 429, 13 x 400 | at once (budget spent) |
| 300 | 11,323 x 429, 3,058 x 400 | at once |

Only 400 and 429 were seen. Every 429 had `Retry-After`. There was no timeout, no connection error and no other 5xx. Afterwards a second token on the same domain pulled the approved batch in full. The reconciler confirmed it and the ledger held exactly 1 apply, no unapproved effect.
Reading: the stop rule held (the stop is the per-client 429, 6,000 per minute by default). No 503 appeared, so the 503 path of the gateway was not shown. The gateway has no 503 code of its own (INFERRED from source: `rg 503 src/nullshift/gateway/app.py` finds none). Database connection exhaustion at the gateway was not reached: one token hits the 429 first. A test with many tokens was not run.
Review app: `tests/perf/test_signed_in_load.py::test_saturation_with_more_signed_in_clients_than_database_connections` (150 threads, 6 s, in process). It accepts 200, 429 and 503 only and checks the batch count and held count do not change. Result: passed. This client is limited by the Python GIL and is not HTTP. The review app over real HTTP with sign-in was not saturated here (it needs Keycloak). Earlier HTTP runs of the Rust screen (`docs/evidence/perf/http-load-2026-12-04.jsonl`) gave only 200 and 503 with `Retry-After`.

## (3) Soak 30 minutes

Test: `tests/perf/test_multitenant_soak.py::test_soak_with_real_workers`. One tenant, real publish and reconcile worker processes (interval 0.3 s). The test seals, approves and waits for one batch at a time at a fixed rate of at most 1 batch per second.
Command: `NS_SOAK_SECONDS=1800 NS_SOAK_RATE=1 NS_SOAK_OUT=<file> uv run pytest tests/perf/test_multitenant_soak.py -k soak` (host before: MemAvailable 3.9 GiB, load 3.3). Raw result: `docs/evidence/perf/g3-soak-30min.json`. The test FAILED its memory assertion (the other assertions passed).
Observed: 1,790 batches in 1,802 s, all reconciled, 1,793 batches in the database in state `reconciled` and none held or approved. No error or traceback line in the worker logs. No unapproved effect. Database size 9.3 MiB to 27.3 MiB. Connections on the shared cluster up to 99 (all databases and other stream included).
Worker memory (VmRSS, MiB, publisher): 182 at 4 s, 276 at 163 s, 283 at 323 s (the value at the end of the 5 minute warm-up), 282 at 565 s, then a ramp from about 650 s to 476 at 1,130 s, a plateau to 1,530 s, then a fall to 245 at the end. The reconciler follows the same shape (peak 468). Peak over the value at 300 s: 1.70 (publisher) and 1.67 (reconciler). The ADR limit is 1.10. Result: FAIL.
Earlier unpaced run (3,232 batches, 1.8 per second, 2026-12-05): same shape, onset near 640 s, peak 432 MiB (`docs/evidence/perf/g3-soak-30min-unpaced.json`). Its pass came from a loosened test rule, which is now replaced by the ADR rule.
Cause: NOT FOUND. Diagnostic runs (one allowed by the plan):
- Anonymous memory (`smaps_rollup`) grows with VmRSS (220 to 463 MiB), so it is heap and not file mapping.
- `MALLOC_ARENA_MAX=2` (1,000 s, `docs/evidence/perf/g3-soak-arena2.json`, test FAILED the same rule at 1.63 and 1.65): the ramp stayed. Allocator arenas are not the cause.
- The ramp starts near 650 s in the unpaced run (batch 1,140), in the paced run (batch 700) and in the arena run (batch 700). The onset follows the time and not the batch count (inferred from three runs). The reason for the time link is not known. The fall near 1,600 s in the 30 minute run is also unexplained.
- A first attempt of the arena run ended at batch 146 with a PostgreSQL client error in the test process (the workers were healthy). The host was under heavy load from another session. The cause was not examined. The run was repeated once.
Second attempt (heap profile, requested by the audit session, 2026-12-05):
- Command: `NS_SOAK_TRACE=<dir> NS_SOAK_SECONDS=960 NS_SOAK_RATE=1 NS_SOAK_OUT=<file> uv run pytest tests/perf/test_multitenant_soak.py -k soak` under `flock var/heavy.lock`. Both workers start through the test helper `tests/perf/trace_worker.py` (`tracemalloc`, 3 frames, snapshots at 300 s and 900 s). The shipped worker has no profiling code. A first try with 15 frames made the workers too slow (the lease expired), so it was dropped. Raw memory samples: `docs/evidence/perf/g3-soak-trace.json`.
- Result (measured): worker memory (VmRSS) rose from 477 MiB at 337 s to 703 MiB (publisher) and 688 MiB (reconciler) at 938 s. The Python heap that `tracemalloc` sees stayed flat: 95 MiB at 300 s and 96 MiB at 900 s in both workers. The largest differences were under 300 KiB (JSON encoder objects from the health file write at `src/nullshift/worker.py:87`, `httpx` objects). No unbounded cache, buffer or label set shows in the diff.
- So the growth is memory that `tracemalloc` does not track: native memory (libpq, TLS, C extensions) or allocator retention that `MALLOC_ARENA_MAX=2` does not change. INFERRED from this. Not shown: which library holds it.
- Idle test (`NS_SOAK_INTERVAL=0.2 NS_SOAK_RATE=0.02 NS_SOAK_SECONDS=700`, 14 batches, 0.2 s polling): worker memory 181 MiB at 4 s and 184 MiB at 500 s, no ramp. This run shows that polling alone does not cause the ramp up to 500 s. It does not cover 500 to 700 s (the test saves samples every 10 batches, so it has no later sample) and it does not prove that deliveries cause it.
- Not found: the cause. Item (3) stays FAIL. A rise onset near 650 s was seen in three runs with different batch counts (700 and 1,140 batches), which no tested explanation covers.
- Next steps for the owner (not done): run a worker under `valgrind --tool=massif` or `heaptrack`, or `LD_PRELOAD` jemalloc stats, and compare psycopg built with and without the C extension (`psycopg[c]` vs pure Python, `PSYCOPG_IMPL=python`). Run with `MemoryMax` of 1 GiB until the cause is known. The earlier note that 512 MiB is too tight stays.
Limits: one run of 30 minutes, a mock IGA at local speed, one tenant, an unquiet host.

## (4) 1M sparse delta

Not run again. The run of 2026-12-05 stands (commit c580601 and later, details in `docs/evidence/g3-sparse-delta-1m.md`): `uv run python benchmarks/run_tier.py 1000000 --delta --run-id g3d1m-20261205 --out docs/evidence/perf/tier-1000000-delta.json` in a systemd scope (MemAvailable limit 7 GiB). Result: ok, 2,063 s, both cycles reconciled, memory sum peak 2.9 GiB (3,064,232 KiB), bench process peak 2,638 MiB. Reason for no repeat: this session had 3 to 4 GiB MemAvailable (the mutation run and other stream were using the host), and the run needs about 3 GiB peak. Host-bound: 15 GiB, 12 CPUs, mock HR and mock IGA, the publish speed (about 510 effects per second) is a mock property.

## Not verified

- Saturation at database connection limits, with many gateway tokens or the review app over HTTP with sign-in.
- Any run on other hardware, a real IGA, or more than two tenants through the review app.
- The cause of the memory ramp in the workers (two attempts: allocator arenas and the Python heap are excluded).
