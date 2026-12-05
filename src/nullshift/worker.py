"""Service loops for delivery: `publish` and `reconcile` (GOV-03, GOV-04, GOV-08, SRE-03).

Run one process per mode, each with its own database login (ADR-0001, ADR-0011):

    python -m nullshift.worker publish      # login ns_publisher, sends approved batches to the IGA
    python -m nullshift.worker reconcile    # login ns_reconciler, reads the IGA back
    python -m nullshift.worker retrain      # logins ns_assessment and ns_training, proposes a new model on schedule or drift
    python -m nullshift.worker ingest       # logins ns_ingestion and ns_assessment, polls HR, seals, assesses, holds
    python -m nullshift.worker check <mode> # exit 0 when the loop ran recently and without error

Each cycle calls `run_once`. The database lease and fencing token keep two workers apart. A crash
at any point is safe: an interrupted send becomes `uncertain` and the reconciler decides.
SIGTERM and SIGINT stop the loop after the cycle in progress. The loop never releases anything by
itself: it only moves batches that a person already approved. The `ingest` mode moves a batch only
to `held`, where a person decides. A session lock in the database (one per tenant) keeps two
copies of `ingest` apart: the second copy skips the tenant. The lock goes when the connection ends.

Settings (environment): NS_SECRETS, NS_PG_HOST, NS_PG_PORT, NS_REVIEW_DB (database name),
NS_IGA_URL, NS_IGA_TIMEOUT (seconds per HTTP phase, default 10), NS_IGA_TARGET (name used in operation ids, default `iga-1`), NS_ARTIFACTS,
NS_WORKER_TENANTS (comma separated tenant ids), NS_WORKER_INTERVAL (seconds, default 5),
NS_WORKER_BUDGET (publish items per cycle, default 10), NS_RUN_DIR (health files).
Secret files in NS_SECRETS: ns_publisher or ns_reconciler (database), iga_push_token or
iga_readback_token, iga_mac_key (hex).
Mode `retrain`: NS_RETRAIN_INTERVAL (seconds between checks, default 3600), NS_RETRAIN_EVERY_DAYS (default 30),
NS_RETRAIN_MIN_DAYS (smallest age of the newest model for a drift trigger, default 1), NS_RETRAIN_MEM_MB (default 8192),
NS_RETRAIN_TIMEOUT (seconds, default 600). Secret files ns_assessment, ns_training. It only registers a candidate.
Mode `ingest`: NS_HR_URL, NS_HR_SOURCE (source id, default hr-1), NS_HR_DOMAIN (HR data set, default
employees). Secret files ns_ingestion, ns_assessment, hr_token.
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
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg

from nullshift import config
from nullshift.artifacts import FileArtifactStore
from nullshift.control.release import Refused, tenant_tx
from nullshift.delivery.publisher import Publisher
from nullshift.delivery.reconciler import Reconciler
from nullshift.delivery.target import IgaClient
from nullshift.health import check_doc, cycle_bound
from nullshift.ingest.errors import IngestError
from nullshift.ingest.hr_client import HrClient
from nullshift.ingest.seal import refuse, seal
from nullshift.obs.logs import JsonFormatter, bind_trace
from nullshift.review.assess import advance_pending, assess, hold_and_assess
from nullshift.training import schedule

log = logging.getLogger("nullshift.worker")
MODES = {"publish": ("ns_publisher", "iga_push_token"), "reconcile": ("ns_reconciler", "iga_readback_token"),
         "ingest": ("ns_ingestion", "hr_token"), "retrain": ("ns_assessment", "")}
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
    bound = cycle_bound(env)
    if mode == "retrain":  # one cycle may wait for a whole training run
        bound = max(bound, float(env.get("NS_RETRAIN_TIMEOUT", "600")) + 60)
    return check_doc(d, time.time() if now is None else now, MAX_FAILS, bound)


def _report(rep: Any) -> dict[str, Any]:
    d = rep if isinstance(rep, dict) else asdict(rep) if is_dataclass(rep) and not isinstance(rep, type) else {}
    return {k: (len(v) if isinstance(v, list) else v) for k, v in d.items()}


def loop(mode: str, cycle: Callable[[], Any], interval: float, stop: threading.Event, hpath: Path,
         max_cycles: int | None = None) -> int:
    """Run `cycle` until `stop` is set. A failed cycle is logged (type only) and retried next time."""
    fails, n = 0, 0
    started = time.time()
    doc: dict[str, Any] = {"mode": mode, "pid": os.getpid(), "host": socket.gethostname(), "started": started,
                           "last_cycle": started, "last_duration": 0.0, "cycles": 0, "consecutive_failures": 0,
                           "interval": interval}
    while not stop.is_set():
        n += 1
        t0 = time.time()
        write_health(hpath, {**doc, "busy_since": t0})  # C8: the health check sees a running cycle
        with bind_trace() as trace:
            try:
                rep = cycle()
                fails = 0
                log.info("cycle", extra={"fields": {"mode": mode, "result": _report(rep)}})
            except Exception as e:  # noqa: BLE001 - keep the loop alive, `check` reports repeated failure
                fails += 1
                log.error("cycle failed", extra={"fields": {"mode": mode, "error": type(e).__name__,
                                                           "consecutive_failures": fails}})
            doc = {**doc, "last_cycle": time.time(), "last_duration": time.time() - t0, "cycles": n,
                   "consecutive_failures": fails, "trace": trace}
            write_health(hpath, {**doc, "busy_since": None})
        if max_cycles is not None and n >= max_cycles:
            break
        stop.wait(interval)
    log.info("stopped", extra={"fields": {"mode": mode, "cycles": n}})
    return 0


STALE = """SELECT b.id FROM batch b JOIN model_pointer p ON p.domain_id = b.domain_id
WHERE b.state = 'held' AND (SELECT x.model_id FROM assessment x WHERE x.batch_id = b.id
                            ORDER BY x.id DESC LIMIT 1) IS DISTINCT FROM p.champion_id ORDER BY b.id"""


def retrain_once(connect_asm: Callable[[], psycopg.Connection[Any]], tenants: list[UUID], spec: dict[str, Any],
                 every: timedelta, min_interval: timedelta, mem_bytes: int, timeout: float) -> dict[str, Any]:
    """E3: for every domain with a model, start a training run when the schedule or the drift trigger
    fires. A session lock per tenant keeps two copies apart. It registers candidates only: the pointer
    is out of reach of the training login, and promotion needs the gate and a model approver."""
    out: dict[str, Any] = {"started": 0, "skipped": 0, "busy": 0, "models": []}
    for t in tenants:
        with connect_asm() as c:
            got = c.execute("SELECT pg_try_advisory_lock(hashtext('ns-retrain'), hashtext(%s))", (str(t),)).fetchone()
            c.commit()
            if not (got and got[0]):
                out["busy"] += 1
                continue
            with tenant_tx(c, t) as cur:
                cur.execute("SELECT id FROM identity_domain ORDER BY id")
                domains = [r["id"] for r in cur.fetchall()]
            for d in domains:
                r = schedule.propose(c, t, d, spec, every, min_interval, mem_bytes, timeout)
                if r["started"]:
                    out["started"] += 1
                    out["models"].append(r["model"])
                elif "skipped" in r:
                    out["skipped"] += 1
    return out


def ingest_once(connect_ing: Callable[[], psycopg.Connection[Any]], connect_asm: Callable[[], psycopg.Connection[Any]],
                store: FileArtifactStore, hr: HrClient, tenants: list[UUID]) -> dict[str, int]:
    """One cycle per tenant: poll HR and seal a new generation, then hold and assess every sealed
    batch. A batch with no champion model stays sealed and is tried again next cycle. Nothing is
    released: the last state this function sets is `held`."""
    out = {"sealed": 0, "held": 0, "busy": 0, "refused": 0, "waiting": 0, "advanced": 0, "reassessed": 0, "reassess_failed": 0}
    for t in tenants:
        with connect_ing() as ci:
            got = ci.execute("SELECT pg_try_advisory_lock(hashtext('ns-ingest'), hashtext(%s))", (str(t),)).fetchone()
            ci.commit()  # the session lock stays, and the next block starts clean
            if not (got and got[0]):
                out["busy"] += 1
                continue
            with tenant_tx(ci, t) as cur:
                cur.execute("SELECT id, domain_id FROM source WHERE external_id = %s", (hr.source_id,))
                sources = cur.fetchall()
            for src in sources:
                try:
                    # shortcut: a full fetch every cycle, seal answers a known generation from its manifest
                    # upgrade to a cheap generation probe when the source is large
                    fetched = hr.fetch("snapshot")
                    fetched.plans = hr.fetch_plans(fetched.info["as_of"][:10])  # A3: the plan feed
                    out["sealed"] += seal(ci, store, t, src["domain_id"], src["id"], hr.source_id, fetched).created
                except IngestError as e:
                    refuse(ci, t, type(e).__name__, str(e))
                    out["refused"] += 1
            with connect_asm() as ca:
                with tenant_tx(ca, t) as cur:
                    cur.execute("SELECT id FROM batch WHERE state = 'sealed' ORDER BY created_at, id")
                    ids = [r["id"] for r in cur.fetchall()]
                for b in ids:
                    try:
                        hold_and_assess(ca, store, t, b)
                        out["held"] += 1
                    except Refused:  # no champion model yet: stay sealed, keep the order
                        out["waiting"] += 1
                        break
                with tenant_tx(ca, t) as cur:  # after a promotion or rollback: held batches scored by another model
                    cur.execute(STALE)
                    stale = [r["id"] for r in cur.fetchall()]
                for b in stale:
                    try:
                        assess(ca, store, t, b)
                        out["reassessed"] += 1
                    except Exception:  # noqa: BLE001 - the batch stays held with its old assessment, approve refuses it
                        out["reassess_failed"] += 1
                out["advanced"] += advance_pending(ca, store, t)
    return out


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
    if mode == "retrain":
        try:
            every, floor = float(env.get("NS_RETRAIN_EVERY_DAYS", "30")), float(env.get("NS_RETRAIN_MIN_DAYS", "1"))
            gap, mem = float(env.get("NS_RETRAIN_INTERVAL", "3600")), int(env.get("NS_RETRAIN_MEM_MB", "8192"))
            limit = float(env.get("NS_RETRAIN_TIMEOUT", "600"))
        except ValueError as e:
            raise WorkerError("the NS_RETRAIN_* settings must be numbers") from e
        if not (0 < every <= 3650 and 0 < floor <= every and 0.2 <= gap <= 86400 and 512 <= mem <= 1_000_000
                and 1 <= limit <= 86400):
            raise WorkerError("NS_RETRAIN_EVERY_DAYS 0 to 3650, NS_RETRAIN_MIN_DAYS above 0 and at most the first, "
                              "NS_RETRAIN_INTERVAL 0.2 to 86400, NS_RETRAIN_MEM_MB 512 or more, NS_RETRAIN_TIMEOUT 1 to 86400")
        train_dsn = f"host={s.pg_host} port={s.pg_port} dbname={s.db_name} user=ns_training password={s.secret('ns_training')}"
        spec = {"store_root": env.get("NS_ARTIFACTS", str(config.ROOT / "var" / "artifacts")), "dsn": train_dsn,
                "seed": 0, "proposer": "retrain-worker"}
        return (lambda: retrain_once(lambda: psycopg.connect(dsn), tenants, spec, timedelta(days=every),
                                     timedelta(days=floor), mem * 2**20, limit)), gap
    if mode == "ingest":
        url = env.get("NS_HR_URL", "")
        if not url.startswith(("http://", "https://")):
            raise WorkerError("NS_HR_URL must be an http or https URL")
        store = FileArtifactStore(Path(env.get("NS_ARTIFACTS", str(config.ROOT / "var" / "artifacts"))))
        hr = HrClient(url, s.secret(token_file), env.get("NS_HR_SOURCE", "hr-1"), env.get("NS_HR_DOMAIN", "employees"))
        asm = f"host={s.pg_host} port={s.pg_port} dbname={s.db_name} user=ns_assessment password={s.secret('ns_assessment')}"
        return (lambda: ingest_once(lambda: psycopg.connect(dsn), lambda: psycopg.connect(asm), store, hr, tenants)), interval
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
        print("usage: python -m nullshift.worker publish|reconcile|ingest|retrain|check <mode>", file=sys.stderr)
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
