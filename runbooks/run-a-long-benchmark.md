# Run a long benchmark (start, pause, resume, status, guard stops)

Use this for `benchmarks/run_tier.py` runs that take hours (the 1M tier). Run it on an idle host. PostgreSQL must run (`scripts/pg/pg.sh start`). Do not start Keycloak or a screen during the run.

## Limits of this run

These are EXTENDED limits (owner decision 2026-12-04). Section 9 of `docs/plan-detail.md` sets 10 GiB RSS and 60 minutes, and the owner replaced those limits for this run. Label every result as an extended-limit run.

- RSS sum of the benchmark and both mock processes: at most 8 GiB.
- MemAvailable: at least 1 GiB.
- No wall-clock limit.
- Stall check: stop if no stage, page, CPU growth (1 s or more in 30 s) or ledger file growth for 30 minutes. A paused run never counts as stalled.
- Mock IGA client timeout: 6 hours (the default 600 s would end a 1M send as `uncertain`).

## Start

```bash
setsid nohup uv run python benchmarks/run_tier.py 1000000 --run-id m1m-20261204 > var/m1m.log 2>&1 < /dev/null &
```

The run ID names the database (`ns_b_<id>`), the folder `var/bench/<id>/` (state file, heartbeat log, artifacts, mock IGA ledger) and nothing else. The result file is `docs/evidence/perf/tier-<rows>.json` (change with `--out`).

## Look at a run

```bash
uv run python benchmarks/run_tier.py --status m1m-20261204
tail -f var/bench/m1m-20261204/heartbeat.log
```

The heartbeat line (every 30 s) holds the stage, rows done, RSS sum, MemAvailable, paused flag and active seconds.

## Pause and resume

```bash
uv run python benchmarks/run_tier.py --pause                    # creates var/bench.pause
uv run python benchmarks/run_tier.py --resume m1m-20261204      # deletes the file
```

The run checks the file between pages of rows and between stages. Seal, assess, and publish are single calls, so the run finishes the current call, writes "paused" in the heartbeat log and waits. It keeps its memory and its database state. It is never stopped with SIGSTOP. No lease is held between stages, and the publisher lease keeps its own heartbeat inside one publish call. Paused seconds are not counted in stage times (`paused_s` in the result).

## Stop and continue

A guard stop, an error or a `kill` keeps the run. Its status says `blocked: ...` or `error: ...`. To continue with the same run ID:

```bash
uv run python benchmarks/run_tier.py --resume m1m-20261204
```

The resume checks the saved digests against the database and the artifact files. If data changed it refuses (exit code 4) and changes nothing. It stops leftover mock processes of the dead run, then continues at the first unfinished stage. The database decides which stage is done, so a crash between a commit and the checkpoint does not repeat work.

## What a crash leaves behind

| Crash during | Result on resume |
|---|---|
| fetch or seal | repeats the fetch, seal is idempotent per source generation |
| assess or approve | the batch state shows what is done, the next step runs |
| publish before the send | the operation is `ATTEMPTED`, the claim turns it into `UNCERTAIN`, the readback finds nothing, the run ends `blocked`. It never sends again. A person decides |
| publish after the send | readback shows a complete apply, the reconciler confirms it |
| publish during the send (partial apply in the target) | `UNCERTAIN`, readback `partial`, the run ends `blocked`, never resent |
| reconcile | runs again, it only reads back |

A `blocked` publish is a decision for a person. Use `uv run python benchmarks/run_tier.py --clean <id>` to drop that run and start a new run ID.

## Remove a kept run

```bash
uv run python benchmarks/run_tier.py --clean m1m-20261204
```

A run that ends `ok` removes its own database and folder.
