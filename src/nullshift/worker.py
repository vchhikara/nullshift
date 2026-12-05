"""Service loops for delivery: `publish` and `reconcile` (GOV-03, GOV-04, GOV-08, SRE-03).

Run one process per mode, each with its own database login (ADR-0001, ADR-0011):

    python -m nullshift.worker publish      # login ns_publisher, sends approved batches to the IGA
    python -m nullshift.worker reconcile    # login ns_reconciler, reads the IGA back
    python -m nullshift.worker check <mode> # exit 0 when the loop ran recently and without error

Each cycle calls `run_once`. The database lease and fencing token keep two workers apart. A crash
at any point is safe: an interrupted send becomes `uncertain` and the reconciler decides.
SIGTERM and SIGINT stop the loop after the cycle in progress. The loop never releases anything by
itself: it only moves batches that a person already approved.

Settings (environment): NS_SECRETS, NS_PG_HOST, NS_PG_PORT, NS_REVIEW_DB (database name),
NS_IGA_URL, NS_IGA_TIMEOUT (seconds per HTTP phase, default 10), NS_IGA_TARGET (name used in operation ids, default `iga-1`), NS_ARTIFACTS,
NS_WORKER_TENANTS (comma separated tenant ids), NS_WORKER_INTERVAL (seconds, default 5),
NS_WORKER_BUDGET (publish items per cycle, default 10), NS_RUN_DIR (health files).
Secret files in NS_SECRETS: ns_publisher or ns_reconciler (database), iga_push_token or
iga_readback_token, iga_mac_key (hex).
"""
from __future__ import annotations

import json
import logging
import os
import signal
import socket
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg

from nullshift import config
from nullshift.artifacts import FileArtifactStore
from nullshift.delivery.publisher import Publisher
from nullshift.delivery.reconciler import Reconciler
from nullshift.delivery.target import IgaClient
from nullshift.obs.logs import JsonFormatter, bind_trace

log = logging.getLogger("nullshift.worker")
MODES = {"publish": ("ns_publisher", "iga_push_token"), "reconcile": ("ns_reconciler", "iga_readback_token")}
MAX_FAILS = 3  # consecutive failed cycles before `check` says unhealthy


class WorkerError(Exception):
    pass


def run_dir(env: dict[str, str] | os._Environ[str]) -> Path:
    return Path(env.get("NS_RUN_DIR", str(config.ROOT / "var" / "run")))


def health_path(env: dict[str, str] | os._Environ[str], mode: str) -> Path:
    return run_dir(env) / f"worker-{mode}.json"


def write_health(path: Path, doc: dict[str, Any]) -> None:
    """Atomic write, mode 0600."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(doc, f, sort_keys=True)
    os.replace(tmp, path)


def check(env: dict[str, str] | os._Environ[str], mode: str, now: float | None = None) -> tuple[bool, str]:
    """Healthy means: the file exists, the last cycle is recent, and fewer than MAX_FAILS cycles failed in a row."""
    p = health_path(env, mode)
    try:
        d = json.loads(p.read_text())
    except (OSError, ValueError):
        return False, f"no readable health file at {p}"
    interval = float(d.get("interval", 5))
    age = (time.time() if now is None else now) - float(d.get("last_cycle", 0))
    if age > 3 * interval + 30:
        return False, f"last cycle was {age:.0f} seconds ago"
    if int(d.get("consecutive_failures", 0)) >= MAX_FAILS:
        return False, f"{d['consecutive_failures']} cycles failed in a row"
    return True, f"ok, last cycle {age:.0f} seconds ago"


def _report(rep: Any) -> dict[str, Any]:
    d = asdict(rep) if is_dataclass(rep) and not isinstance(rep, type) else {}
    return {k: (len(v) if isinstance(v, list) else v) for k, v in d.items()}


def loop(mode: str, cycle: Callable[[], Any], interval: float, stop: threading.Event, hpath: Path,
         max_cycles: int | None = None) -> int:
    """Run `cycle` until `stop` is set. A failed cycle is logged (type only) and retried next time."""
    fails, n = 0, 0
    started = time.time()
    while not stop.is_set():
        n += 1
        with bind_trace() as trace:
            try:
                rep = cycle()
                fails = 0
                log.info("cycle", extra={"fields": {"mode": mode, "result": _report(rep)}})
            except Exception as e:  # noqa: BLE001 - keep the loop alive, `check` reports repeated failure
                fails += 1
                log.error("cycle failed", extra={"fields": {"mode": mode, "error": type(e).__name__,
                                                           "consecutive_failures": fails}})
            write_health(hpath, {"mode": mode, "pid": os.getpid(), "host": socket.gethostname(),
                                 "started": started, "last_cycle": time.time(), "cycles": n,
                                 "consecutive_failures": fails, "interval": interval, "trace": trace})
        if max_cycles is not None and n >= max_cycles:
            break
        stop.wait(interval)
    log.info("stopped", extra={"fields": {"mode": mode, "cycles": n}})
    return 0


def build(mode: str, env: dict[str, str] | os._Environ[str]) -> tuple[Callable[[], Any], float]:
    s = config.load(env)
    role, token_file = MODES[mode]
    dsn = (f"host={s.pg_host} port={s.pg_port} dbname={s.db_name} user={role} "
           f"password={s.secret(role)}")
    tenants_raw = env.get("NS_WORKER_TENANTS", "")
    try:
        tenants = [UUID(t.strip()) for t in tenants_raw.split(",") if t.strip()]
    except ValueError as e:
        raise WorkerError("NS_WORKER_TENANTS must be a comma separated list of tenant ids") from e
    if not tenants:
        raise WorkerError("NS_WORKER_TENANTS is empty: name at least one tenant")
    try:
        interval = float(env.get("NS_WORKER_INTERVAL", "5"))
        budget = int(env.get("NS_WORKER_BUDGET", "10"))
        iga_timeout = float(env.get("NS_IGA_TIMEOUT", "10"))
    except ValueError as e:
        raise WorkerError("NS_WORKER_INTERVAL, NS_WORKER_BUDGET and NS_IGA_TIMEOUT must be numbers") from e
    if not 0.2 <= interval <= 3600 or not 1 <= budget <= 10_000 or not 1 <= iga_timeout <= 300:
        raise WorkerError("NS_WORKER_INTERVAL must be 0.2 to 3600, NS_WORKER_BUDGET 1 to 10000 and NS_IGA_TIMEOUT 1 to 300")
    iga_url = env.get("NS_IGA_URL", "")
    if not iga_url.startswith(("http://", "https://")):
        raise WorkerError("NS_IGA_URL must be an http or https URL")
    target = IgaClient(iga_url, s.secret(token_file), bytes.fromhex(s.secret("iga_mac_key")), iga_timeout)
    holder = f"{mode}@{socket.gethostname()}:{os.getpid()}"

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(dsn)

    if mode == "publish":
        store = FileArtifactStore(Path(env.get("NS_ARTIFACTS", str(config.ROOT / "var" / "artifacts"))))
        pub = Publisher(connect, store, target, env.get("NS_IGA_TARGET", "iga-1"), holder, budget=budget)
        return (lambda: pub.run_once(tenants)), interval
    try:
        manual_after = int(env.get("NS_MANUAL_AFTER", "10"))
    except ValueError as e:
        raise WorkerError("NS_MANUAL_AFTER must be a whole number") from e
    if not 1 <= manual_after <= 1000:
        raise WorkerError("NS_MANUAL_AFTER must be 1 to 1000")
    rec = Reconciler(connect, target, holder, manual_after=manual_after)
    return (lambda: rec.run_once(tenants)), interval


def main(argv: list[str] | None = None, env: dict[str, str] | os._Environ[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    if len(argv) == 2 and argv[0] == "check" and argv[1] in MODES:
        ok, why = check(env, argv[1])
        print(why)
        return 0 if ok else 1
    if len(argv) != 1 or argv[0] not in MODES:
        print("usage: python -m nullshift.worker publish|reconcile|check <mode>", file=sys.stderr)
        return 2
    mode = argv[0]
    h = logging.StreamHandler()
    h.setFormatter(JsonFormatter())
    logging.basicConfig(level=config.log_level(env), handlers=[h], force=True)
    try:
        cycle, interval = build(mode, env)
    except (config.ConfigError, WorkerError, OSError, ValueError) as e:
        print(f"refuse to start: {e}", file=sys.stderr)
        return 2
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    log.info("started", extra={"fields": {"mode": mode, "interval": interval}})
    return loop(mode, cycle, interval, stop, health_path(env, mode))


if __name__ == "__main__":
    sys.exit(main())
