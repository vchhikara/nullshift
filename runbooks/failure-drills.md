# Failure drills

Practice these on a computer where nobody works. Each drill breaks one part, shows what the system does, and shows how to recover. The system must fail closed: when a part is missing, nothing is released.

Run all commands from the repository root. Start with a running stack: `scripts/dev.sh start --ui`.

| Drill | Expected result |
|---|---|
| [1. Database down](#1-database-down) | Review app readiness says 503. Liveness stays 200. Nothing is decided. |
| [2. Sign-in provider down](#2-sign-in-provider-down) | New sign-ins fail with a clear page. Signed-in people keep their session until it ends. |
| [3. IGA down](#3-iga-down) | The batch stays approved and unsent. The workers stay alive. One delivery after the IGA returns. |
| [4. Worker killed in the middle of a send](#4-worker-killed-in-the-middle-of-a-send) | The batch becomes uncertain. A read-back decides. Nothing is sent twice. |
| [5. Disk full](#5-disk-full) | The write fails. No half-written artifact stays. A retry works. |
| [6. Bad settings](#6-bad-settings) | The program refuses to start and lists every problem. |
| [7. Lost database](#7-lost-database) | Restore into a new database from a verified backup. |

## 1. Database down

```bash
scripts/pg/pg.sh stop
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8400/healthz   # 200: the process is alive
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8400/readyz    # 503: it cannot reach the database
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8500/readyz    # 200: the Rust screen checks only that the review app is alive
scripts/pg/pg.sh start
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8400/readyz    # 200 again
```

A decision made while the database is down fails with an error page. No decision is recorded. The delivery workers keep running, log `cycle failed` with the error type only, and `python -m nullshift.worker check publish` reports unhealthy after three failed cycles in a row.

Tests: `tests/sre/test_review_negative.py` (readiness), `tests/safety/test_push_delivery.py::test_db_outage_fails_closed`, `tests/safety/test_worker_e2e.py` (worker with the database down).

## 2. Sign-in provider down

Stop Keycloak: `scripts/dev.sh stop` (it also stops the review app). Start the review app by hand while Keycloak is down:

```bash
uv run python -m nullshift.review
```

It prints `refuse to start: cannot read the signing keys from the sign-in provider (ConnectError)` and exits with code 1. This is correct: without the signing keys no token can be checked.

When Keycloak stops while the review app runs, the app keeps the keys it read at start. People with a session continue. A new sign-in goes to Keycloak and fails there. Start Keycloak again with `scripts/dev.sh start`.

Test: `tests/sre/test_review_process.py`.

## 3. IGA down

The IGA is the system that receives approved batches. In the demo it is a mock process. To practice with the real workers, use the test: it starts the real worker programs against an address that answers nothing.

```bash
uv run pytest tests/safety/test_worker_e2e.py -k iga_down -q
```

What the test shows: the approved batch is not sent, the independent IGA ledger stays empty, both workers keep running, and after the address is right again one start delivers the batch exactly once.

## 4. Worker killed in the middle of a send

```bash
uv run pytest tests/safety/test_concurrency_crash.py tests/safety/test_push_delivery.py -q -k "crash or lost or restart"
```

If a worker dies after the IGA applied a batch and before the receipt was written, the batch is `uncertain`. The reconciler reads the IGA back and confirms it or marks it for manual recovery. Follow [uncertain-delivery.md](uncertain-delivery.md). No program sends the batch again by itself.

## 5. Disk full

```bash
uv run pytest tests/ing/test_artifacts.py -q -k disk_full
```

The test limits the file size of a write, so the write fails. It shows that no partial file stays and that a retry works. A real full disk is not simulated, because it could harm this computer. PostgreSQL has its own behavior on a full disk: it stops writes and does not corrupt committed data. That behavior is not tested here.

## 6. Bad settings

```bash
NS_REVIEW_PORT=99999 NS_LOG_LEVEL=LOUD uv run python -m nullshift.review
```

The program prints every wrong setting in one line and exits. It starts nothing and exits with code 1. The worker does the same with exit code 2.

Tests: `tests/sre/test_config.py`, `tests/sre/test_review_process.py`, `tests/safety/test_worker_e2e.py`.

## 7. Lost database

Follow [backup-restore.md](backup-restore.md). The drill: make a backup, restore it into a new database, and compare with the IGA. Do not start the delivery workers until each difference has an owner.

```bash
uv run pytest tests/sre/test_backup_cli.py tests/sre/test_restore.py -q
```

## What the drills do not prove

- Real network faults (slow links, half-open connections). The tests use refused connections and stopped processes.
- A real IGA product. The IGA here is a mock process.
- Keycloak in production mode. See [deployment.md](deployment.md).
- A power cut. PostgreSQL protects committed data with its write-ahead log. This was not tested here.
