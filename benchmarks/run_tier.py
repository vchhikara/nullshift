"""PERF-01: time one workload tier through the real pipeline (see PLAN.md decision "M5 design").

    uv run python benchmarks/run_tier.py <rows> [--run-id ID] [--out FILE] [--no-b] [--delta] [--drill]
    uv run python benchmarks/run_tier.py --pause | --resume ID | --status ID | --clean ID

Real PostgreSQL, real artifact store, the separate mock HR and mock IGA processes. Cycle A loads N
rows into an empty base. Cycle B is a second full snapshot with 1 percent of rows changed.
Each stage is wall time (perf_counter) without paused time.

Long runs (PLAN.md decision "1M benchmark with extended limits", 2026-12-04):
- Pause file (`var/bench.pause`, env NS_BENCH_PAUSE overrides): checked between pages of rows and
  between stages. The process keeps its memory and its database state and does not stop: no
  SIGSTOP, so no lease or timeout breaks. Seal, assess and publish are single calls, so a pause
  waits for the end of that call. No lease is held between stages. The publisher lease and its
  heartbeat live only inside one publish call.
- Checkpoint: `var/bench/<run-id>/state.json` (mode 0600, atomic) after every finished stage. The
  database tells which stage is done (batch state, assessment, decision, operation, reconciled
  state), so a crash between a commit and the checkpoint is found, not repeated. A second publish
  of one generation cannot happen: only a NOT_SENT operation is ever sent.
- Guards: RSS sum of the benchmark and both mocks at most 8 GiB, MemAvailable at least 1 GiB, a
  stall check (no progress for 30 minutes, a pause never counts), NO wall-clock limit. A guard
  stop keeps the run and says "blocked". Resume with the same run ID.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

import httpx
import psycopg

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from alembic import command
from alembic.config import Config

from nullshift.artifacts import FileArtifactStore
from nullshift.auth import models as amodels
from nullshift.auth.tokens import Principal
from nullshift.control.release import approve
from nullshift.delivery.publisher import Publisher
from nullshift.delivery.reconciler import Reconciler
from nullshift.delivery.target import IgaClient
from nullshift.ingest.hr_client import HrClient, Limits
from nullshift.ingest.seal import seal
from nullshift.review.assess import assess, hold_and_assess
from nullshift.training import artifact, registry

SECRETS = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
PORT = int(os.environ.get("NS_PG_PORT", "54329"))
BENCH = ROOT / "var" / "bench"
PAUSE = Path(os.environ.get("NS_BENCH_PAUSE", ROOT / "var" / "bench.pause"))
RSS_STOP_KB = int(os.environ.get("NS_BENCH_RSS_STOP_KB", str(8 * 1024 * 1024)))  # (env: test hook)  owner decision 2026-12-04: sum of the benchmark and both mocks
MEM_AVAIL_STOP_KB = 1024 * 1024  # owner decision 2026-12-04: stop under 1 GiB available
STALL_S = float(os.environ.get("NS_BENCH_STALL_S", str(30 * 60)))  # no progress for this long: stop
HEARTBEAT_S = float(os.environ.get("NS_BENCH_HEARTBEAT_S", "30"))
PAGE = 5000
IGA_TIMEOUT_S = 6 * 3600.0  # extended limit: the default 600 s would end a 1M send as uncertain
HR_POST_TIMEOUT_S = 3600.0
EXIT_BLOCKED, EXIT_REFUSED = 3, 4


class Refuse(Exception):
    """A resume check failed. Nothing was changed."""


class Blocked(Exception):
    """The run cannot go on without a person (for example an uncertain release). It is kept."""


class Stall:
    """No progress for `limit` seconds. A paused run counts as progress, so it never stalls."""

    def __init__(self, limit: float, now: float) -> None:
        self.limit, self.last = limit, now

    def touch(self, now: float) -> None:
        self.last = now

    def expired(self, now: float) -> bool:
        return now - self.last > self.limit


def dsn(role: str, db: str) -> str:
    return (f"host=127.0.0.1 port={PORT} dbname={db} user={role}"
            f" password={(SECRETS / role).read_text().strip()}")


def kb(pid: int, key: str) -> int:
    try:
        for ln in Path(f"/proc/{pid}/status").read_text().splitlines():
            if ln.startswith(key):
                return int(ln.split()[1])
    except OSError:
        pass
    return 0


def mem_available_kb() -> int:
    for ln in Path("/proc/meminfo").read_text().splitlines():
        if ln.startswith("MemAvailable"):
            return int(ln.split()[1])
    return 0


def start_ticks(pid: int) -> int:
    """Start time of a process in clock ticks, to tell a leftover from a reused process ID."""
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
    except (OSError, IndexError, ValueError):
        return 0


def alive(pid: int, ticks: int) -> bool:
    return pid > 0 and ticks > 0 and start_ticks(pid) == ticks


def dir_bytes(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0


def write_private(path: Path, text: str) -> None:
    """Atomic write, mode 0600: temp file in the same folder, fsync, rename."""
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


class Run:
    def __init__(self, run_id: str, n: int, out: Path, state: dict[str, Any] | None = None) -> None:
        self.run_id, self.n, self.out = run_id, n, out
        self.dir = BENCH / run_id
        self.state_path = self.dir / "state.json"
        self.hb_path = self.dir / "heartbeat.log"
        self.meta: dict[str, Any] = (state or {}).get("meta", {})
        self.res: dict[str, Any] = (state or {}).get("res") or {
            "rows": n, "run_id": run_id, "status": "running", "stages": {}, "peak_rss_kb": {},
            "done": [], "recovered": [], "paused_s": 0.0, "active_s": 0.0, "sessions": 0}
        self.res["status"] = "running"
        self.res["sessions"] += 1
        self.pids: dict[str, int] = {"bench": os.getpid()}
        self.t0 = time.perf_counter()
        self.active0 = float(self.res.get("active_s", 0.0))
        self.paused_total = 0.0  # seconds paused in this process
        self.paused_now = False
        self.hooked: set[str] = set()
        self.rows_done = 0
        self.stage_rss: dict[str, dict[str, int]] = self.res.setdefault("stage_peak_rss_kb", {})
        self.stop = threading.Event()
        self.stall = Stall(STALL_S, time.monotonic())
        self.on_stop: Any = None  # stops the mock processes before the guard ends the process
        self.last_cpu, self.last_sig, self.lock_waits_max = 0.0, 0, 0
        self.save_lock = threading.RLock()
        self.dir.mkdir(parents=True, exist_ok=True)

    # ---- records ----
    def log(self, text: str) -> None:
        line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {text}"
        with open(self.hb_path, "a") as f:
            f.write(line + "\n")
        print(line, file=sys.stderr, flush=True)

    def active_s(self) -> float:
        return self.active0 + time.perf_counter() - self.t0 - self.paused_total

    def save(self) -> None:
        with self.save_lock:
            self.res["active_s"] = round(self.active_s(), 2)
            self.res["elapsed_s"] = self.res["active_s"]
            self.res["paused_s"] = round(float(self.res["paused_s"]), 2)
            self.res["lock_waits_max"] = self.lock_waits_max
            self.out.write_text(json.dumps(self.res, indent=1, sort_keys=True))
            if self.state_path.parent.exists():
                self.meta["pid"], self.meta["pid_ticks"] = os.getpid(), start_ticks(os.getpid())
                write_private(self.state_path,
                              json.dumps({"meta": self.meta, "res": self.res}, sort_keys=True))

    def peaks(self) -> None:
        pk = self.res["peak_rss_kb"]
        for k, p in self.pids.items():
            pk[k] = max(int(pk.get(k, 0)), kb(p, "VmHWM"))

    def finish_unit(self, unit: str, recovered: bool = False) -> None:
        if unit not in self.res["done"]:
            self.res["done"].append(unit)
        if recovered:
            self.res["recovered"].append(unit)
        self.stall.touch(time.monotonic())
        self.peaks()
        self.save()

    def die_at(self, unit: str, when: str) -> None:
        """Test hook: kill -9 at a named point (NS_BENCH_KILL_AT=<unit>:<when>)."""
        if os.environ.get("NS_BENCH_KILL_AT") == f"{unit}:{when}":
            os.kill(os.getpid(), signal.SIGKILL)

    # ---- pause ----
    def pause_point(self, where: str) -> None:
        hook = os.environ.get("NS_BENCH_PAUSE_ON", "").split(",")  # test hook: pause once at a named point
        if where in hook and where not in self.hooked:
            self.hooked.add(where)
            PAUSE.touch()
        if not PAUSE.exists():
            return
        t = time.perf_counter()
        self.paused_now = True
        self.res["status"] = "paused"
        self.log(f"paused at {where} (delete {PAUSE} to resume)")
        self.save()
        while PAUSE.exists():
            time.sleep(0.5)
            self.stall.touch(time.monotonic())
        dt = time.perf_counter() - t
        self.paused_total += dt
        self.res["paused_s"] = float(self.res["paused_s"]) + dt
        self.paused_now = False
        self.res["status"] = "running"
        self.log(f"resumed after {dt:.1f} s")
        self.stall.touch(time.monotonic())

    # ---- guard ----
    def sample(self) -> None:
        sums = 0
        cur = str(self.res.get("current_stage", "setup"))
        peak = self.stage_rss.setdefault(cur, {})
        pk = self.res["peak_rss_kb"]
        for k, p in self.pids.items():
            v = kb(p, "VmRSS")
            sums += v
            peak[k] = max(peak.get(k, 0), v)
            pk[k] = max(int(pk.get(k, 0)), v)
        peak["sum"] = max(peak.get("sum", 0), sums)
        self.res["peak_rss_sum_kb"] = max(int(self.res.get("peak_rss_sum_kb", 0)), sums)
        self._rss_sum = sums

    def progress_signal(self) -> None:
        """Count CPU growth of the run's processes or growth of the mock IGA ledger as progress:
        seal, assess and publish are single calls without page ticks."""
        cpu = sum(cpu_s(p) for p in self.pids.values()) + pg_cpu()
        sig = sum(f.stat().st_size for f in (self.dir / "work").glob("iga.sqlite*") if f.is_file())
        if cpu - self.last_cpu >= 1.0 or sig != self.last_sig:
            self.stall.touch(time.monotonic())
        self.last_cpu, self.last_sig = cpu, sig

    def heartbeat(self, dbname: str | None) -> None:
        self.progress_signal()
        if dbname:
            try:
                with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as c:
                    r = c.execute("SELECT count(*) FROM pg_locks WHERE NOT granted").fetchone()
                    self.lock_waits_max = max(self.lock_waits_max, int(r[0]) if r else 0)
            except psycopg.Error:
                pass
        self.log(f"stage={self.res.get('current_stage', 'setup')} rows_done={self.rows_done}"
                 f" rss_sum_mib={self._rss_sum // 1024} mem_available_mib={mem_available_kb() // 1024}"
                 f" paused={self.paused_now} active_s={self.active_s():.0f}")

    def guard(self) -> None:
        self._rss_sum = 0
        nxt = time.monotonic() + HEARTBEAT_S
        while not self.stop.wait(0.5):
            self.sample()
            why = None
            if self._rss_sum > RSS_STOP_KB:
                why = f"blocked: RSS sum {self._rss_sum // 1024} MiB passed 8 GiB"
            elif mem_available_kb() < MEM_AVAIL_STOP_KB:
                why = "blocked: MemAvailable under 1 GiB"
            elif self.stall.expired(time.monotonic()):
                why = f"blocked: no progress for {STALL_S / 60:.0f} minutes (stall check)"
            if time.monotonic() >= nxt:
                nxt = time.monotonic() + HEARTBEAT_S
                self.heartbeat(self.meta.get("db"))
            if why:
                self.peaks()
                self.res["status"] = why
                self.res["rss_sum_kb_at_stop"] = self._rss_sum
                self.log(f"GUARD STOP {why} in stage {self.res.get('current_stage')}")
                self.save()
                if self.on_stop:
                    self.on_stop()
                os._exit(EXIT_BLOCKED)


def row_k(k: int, changed: bool) -> dict[str, Any]:
    dept = f"d{k % 50}"
    if changed and k % 100 == 7:  # 1 percent of rows get another department
        dept = f"d{(k + 1) % 50}"
    return {"id": f"e{k}", "status": "active", "manager_id": None if k == 0 else f"e{k // 2}",
            "department": dept, "title": f"t{k % 20}", "privileged": k % 100 == 3}


def body_stream(n: int, changed: bool) -> Any:
    """The mock HR request body as a stream, so the benchmark never holds 1M row dicts."""
    yield b'{"page_size":%d,"rows":[' % PAGE
    for lo in range(0, n, 1000):
        chunk = ",".join(json.dumps(row_k(k, changed)) for k in range(lo, min(lo + 1000, n)))
        yield (("," if lo else "") + chunk).encode()
    yield b"]}"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_up(port: int) -> None:
    for _ in range(200):
        try:
            httpx.get(f"http://127.0.0.1:{port}/openapi.json", timeout=1).raise_for_status()
            return
        except httpx.HTTPError:
            time.sleep(0.1)
    raise RuntimeError("service did not start")


def model_bytes() -> bytes:
    cache = ROOT / "var" / "bench" / f"model-1001-{artifact.feature_version()[:12]}.bin"  # a new detector gets a new file
    if cache.exists():
        return cache.read_bytes()
    from nullshift.detect import bank
    from nullshift.twin.config import make
    from nullshift.twin.scenario import simulate
    st = bank.Stream()
    days = []
    for od, _ls in simulate(make(1001)):
        if od.day >= 230:
            break
        f, _ = st.features(od)
        days.append((od.date, f))
    data = artifact.build(days[:150], days[150:230], 0)  # all days clean here: a timing model only
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(data)
    return data


def cpu_s(pid: int) -> float:
    try:
        f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")  # utime + stime
    except OSError:
        return 0.0


def pg_cpu() -> float:
    """CPU seconds of all PostgreSQL server processes of the cluster. Other sessions that use the
    same cluster add to this number, so it is an upper bound for this run."""
    try:
        pm = int((ROOT / "var/pgdata/postmaster.pid").read_text().splitlines()[0])
    except (OSError, ValueError):
        return 0.0
    tot = cpu_s(pm)
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                if int((d / "stat").read_text().rsplit(")", 1)[1].split()[1]) == pm:
                    tot += cpu_s(int(d.name))
            except (OSError, ValueError, IndexError):
                pass
    return tot


def timed(run: Run, key: str, fn: Any, watch: dict[str, int] | None = None) -> Any:
    """Wall time of one stage without paused time. `watch` names processes whose CPU is recorded."""
    res = run.res
    res["current_stage"] = key
    c0 = {n: cpu_s(p) for n, p in (watch or {}).items()}
    t, p0, g0, z0 = time.perf_counter(), time.process_time(), pg_cpu(), run.paused_total
    r = fn()
    res["stages"][key] = round(time.perf_counter() - t - (run.paused_total - z0), 3)
    res.setdefault("cpu_s", {})[key] = {"bench": round(time.process_time() - p0, 2), "postgres_all": round(pg_cpu() - g0, 2),
                                         **{n: round(cpu_s(p) - c0[n], 2) for n, p in (watch or {}).items()}}
    return r


class BenchHr(HrClient):
    """HR client that reports a page tick and honours the pause file between pages."""

    run: Run

    def _page(self, cursor: str) -> httpx.Response:
        r = super()._page(cursor)
        self.run.rows_done = min(self.run.n, self.run.rows_done + PAGE)
        self.run.stall.touch(time.monotonic())
        self.run.pause_point("between pages")
        return r


class BenchIga(IgaClient):
    """Push client with the kill hooks of the tests (no effect without NS_BENCH_KILL_AT)."""

    run: Run
    tag = ""

    def send(self, op: Any, domain: Any, generation: int, body: bytes) -> Any:
        self.run.die_at(f"{self.tag}_publish", "unsent")
        ack = super().send(op, domain, generation, body)
        self.run.die_at(f"{self.tag}_publish", "sent")
        return ack


class Procs:
    """The two mock processes. Each starts when a stage needs it and stops after, to free memory.
    Their PIDs and start times are saved, so a resume after kill -9 stops leftovers first."""

    def __init__(self, run: Run, work: Path) -> None:
        self.run, self.work = run, work
        self.p: dict[str, subprocess.Popen[bytes]] = {}
        self.sec: dict[str, Any] = run.meta["secrets"]

    def kill_leftovers(self) -> None:
        for name, (pid, ticks) in list(self.run.meta.get("procs", {}).items()):
            if alive(pid, ticks):
                os.kill(pid, signal.SIGKILL)
                self.run.log(f"stopped leftover {name} (pid {pid})")
        self.run.meta["procs"] = {}

    def start(self, name: str) -> dict[str, Any]:
        port = free_port()
        sec = self.sec
        if name == "mock_hr":
            env = {**os.environ, "MOCK_HR_TOKEN": sec["hr_token"], "MOCK_HR_CONTROL_TOKEN": sec["hr_control"],
                   "MOCK_HR_PORT": str(port)}
            script = "services/mock_hr/main.py"
        else:
            env = {**os.environ, "MOCK_IGA_PORT": str(port), "MOCK_IGA_DB": str(self.work / "iga.sqlite"),
                   "MOCK_IGA_PUSH_TOKEN": sec["push"], "MOCK_IGA_READBACK_TOKEN": sec["readback"],
                   "MOCK_IGA_ORACLE_TOKEN": sec["oracle"], "MOCK_IGA_CONTROL_TOKEN": sec["control"],
                   "MOCK_IGA_MAC_KEY": sec["key"]}
            script = "services/mock_iga/main.py"
        pr = subprocess.Popen([sys.executable, "-I", str(ROOT / script)], env=env, cwd=ROOT)
        self.p[name] = pr
        self.run.pids[name] = pr.pid
        self.run.meta.setdefault("procs", {})[name] = [pr.pid, start_ticks(pr.pid)]
        self.run.save()
        wait_up(port)
        return {"url": f"http://127.0.0.1:{port}", "pid": pr.pid}

    def stop(self, name: str) -> None:
        pr = self.p.pop(name, None)
        if pr is not None:
            self.run.peaks()  # VmHWM of the mock, before it ends
            pr.terminate()
            try:
                pr.wait(30)
            except subprocess.TimeoutExpired:
                pr.kill()
        self.run.pids.pop(name, None)
        self.run.meta.get("procs", {}).pop(name, None)

    def stop_all(self) -> None:
        for n in list(self.p):
            self.stop(n)


def probe(env: dict[str, Any], idx: int) -> dict[str, Any]:
    """What the database says about cycle `idx` (base generation idx). The database is the truth."""
    with psycopg.connect(dsn("nsadmin", env["db"]), autocommit=True) as c:
        b = c.execute("SELECT id, state, version FROM batch WHERE tenant_id = %s AND base_generation = %s"
                      " ORDER BY created_at DESC LIMIT 1", (env["tenant"], idx)).fetchone()
        out: dict[str, Any] = {"batch": None, "state": None, "version": None, "assessment": None,
                               "op_state": None, "manifest": None}
        if b is None:
            return out
        out.update(batch=b[0], state=b[1], version=b[2])
        a = c.execute("SELECT id FROM assessment WHERE batch_id = %s AND batch_version = %s"
                      " ORDER BY id DESC LIMIT 1", (b[0], b[2])).fetchone()
        out["assessment"] = a[0] if a else None
        o = c.execute("SELECT state FROM operation WHERE batch_id = %s", (b[0],)).fetchone()
        out["op_state"] = o[0] if o else None
        m = c.execute("SELECT manifest_digest, canonical_digest, diff_digest, manifest_text::jsonb->'diff_counts'"
                      " FROM batch_manifest WHERE batch_id = %s", (b[0],)).fetchone()
        if m:
            out["manifest"] = {"manifest_digest": m[0], "canonical_digest": m[1], "diff_digest": m[2],
                               "diff_counts": m[3]}
        return out


def verify_saved(run: Run, tag: str, st: dict[str, Any], env: dict[str, Any]) -> None:
    """Refuse a resume when the saved digests do not match the data: database and artifact bytes."""
    saved = run.res.get(f"{tag}_digests")
    if saved is None:
        return
    if st["manifest"] is None:
        raise Refuse(f"the state file has digests for cycle {tag}, the database has no batch for it")
    for key in ("manifest_digest", "canonical_digest", "diff_digest"):
        if st["manifest"][key] != saved[key]:
            raise Refuse(f"cycle {tag}: {key} in the database differs from the saved digest")
    for key in ("canonical_digest", "diff_digest"):
        try:
            data = env["store"].get(env["tenant"], saved[key])
        except Exception as e:
            raise Refuse(f"cycle {tag}: artifact {key} cannot be read: {type(e).__name__}") from e
        if hashlib.sha256(data).hexdigest() != saved[key]:
            raise Refuse(f"cycle {tag}: artifact {key} changed on disk")


def ledger_counts(work: Path, gen: int) -> dict[str, int]:
    """Target ledger read by the benchmark as the test oracle (read-only file, not through NullShift)."""
    with sqlite3.connect(f"file:{work / 'iga.sqlite'}?mode=ro", uri=True) as c:
        return {"apply_log": c.execute("SELECT count(*) FROM apply_log WHERE generation=?", (gen,)).fetchone()[0],
                "effects": c.execute("SELECT count(*) FROM effect WHERE generation=?", (gen,)).fetchone()[0],
                "apply_log_all": c.execute("SELECT count(*) FROM apply_log").fetchone()[0]}


def cycle(run: Run, tag: str, idx: int, env: dict[str, Any], procs: Procs, delta: bool = False) -> None:
    res = run.res
    k = lambda s: f"{tag}_{s}"
    tenant, db, store = env["tenant"], env["db"], env["store"]
    st = probe(env, idx)
    verify_saved(run, tag, st, env)

    # ---- seal (HR publish setup, HR fetch, seal) ----
    run.pause_point(f"before {k('seal')}")
    if st["batch"] is None:
        if k("seal") in res["done"]:
            raise Refuse(f"the state file says {k('seal')} is done, the database has no batch")
        run.die_at(k("seal"), "before")
        hr_p = procs.start("mock_hr")
        hr = {"url": hr_p["url"], "token": procs.sec["hr_token"], "control": procs.sec["hr_control"]}
        t = time.perf_counter()
        run.res["current_stage"] = k("source_publish_setup")
        for j in range(idx + 1):  # replay the earlier generations: generation numbers stay equal
            r = httpx.post(hr["url"] + "/_control/generations", content=body_stream(run.n, j > 0),
                           headers={"X-Control-Token": hr["control"], "Content-Type": "application/json"},
                           timeout=HR_POST_TIMEOUT_S)
            r.raise_for_status()
        res["stages"][k("source_publish_setup")] = round(time.perf_counter() - t, 3)
        run.rows_done = 0
        client = BenchHr(hr["url"], hr["token"], "hr-1", "employees", Limits(timeout_s=60.0))
        client.run = run
        held_fetch = [timed(run, k("hr_fetch"), lambda: client.fetch("delta", from_generation=idx) if delta
                            else client.fetch("snapshot"))]  # list: freed after seal
        res[k("parts")] = len(held_fetch[0].parts)
        run.pause_point(f"between {k('hr_fetch')} and {k('seal')}")
        with psycopg.connect(dsn("ns_ingestion", db)) as c:
            timed(run, k("seal"), lambda: seal(c, store, tenant, env["domain"], env["source"], "hr-1",
                                               held_fetch[0]))
        held_fetch.clear()
        del client
        procs.stop("mock_hr")
        run.rows_done = run.n
        run.die_at(k("seal"), "after")
        st = probe(env, idx)
        recovered = False
    else:
        recovered = k("seal") not in res["done"]
    res[f"{tag}_digests"] = st["manifest"]
    res[f"{tag}_batch"] = str(st["batch"])
    run.finish_unit(k("seal"), recovered)

    # ---- hold and assess ----
    run.pause_point(f"before {k('hold_and_assess')}")
    if st["state"] == "sealed":
        run.die_at(k("assess"), "before")
        with psycopg.connect(dsn("ns_assessment", db)) as c:
            timed(run, k("hold_and_assess"), lambda: hold_and_assess(c, store, tenant, st["batch"]))
        run.die_at(k("assess"), "after")
        st = probe(env, idx)
        rec = False
    elif st["state"] == "held" and st["assessment"] is None:
        with psycopg.connect(dsn("ns_assessment", db)) as c:
            timed(run, k("hold_and_assess"), lambda: assess(c, store, tenant, st["batch"]))
        st = probe(env, idx)
        rec = False
    else:
        rec = k("assess") not in res["done"]
    run.finish_unit(k("assess"), rec)

    # ---- approve ----
    run.pause_point(f"before {k('approve')}")
    if st["state"] == "held":
        run.die_at(k("approve"), "before")
        with psycopg.connect(dsn("nsadmin", db), autocommit=True) as a_:  # the decision trigger needs a recommendation
            a_.execute("INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s, 'bench-recommender',"
                       " 'review_recommend', %s::jsonb)",
                       (tenant, json.dumps({"batch": str(st["batch"]), "version": st["version"],
                                            "digest": st["manifest"]["manifest_digest"], "assessment": st["assessment"],
                                            "verdict": "approve", "by": "bench-recommender"})))
        with psycopg.connect(dsn("ns_release", db)) as c:
            timed(run, k("approve"), lambda: approve(c, tenant, st["batch"], st["version"],
                                                     st["manifest"]["manifest_digest"], "bench-rev", st["assessment"]))
        run.die_at(k("approve"), "after")
        st = probe(env, idx)
        rec = False
    else:
        rec = k("approve") not in res["done"]
    run.finish_unit(k("approve"), rec)

    # ---- publish to the mock IGA. Only a NOT_SENT operation is ever sent. ----
    run.pause_point(f"before {k('publish')}")
    iga_p: dict[str, Any] | None = None
    sec = procs.sec
    if st["state"] != "reconciled":
        iga_p = procs.start("mock_iga")
        iga = {"url": iga_p["url"], "push": sec["push"], "readback": sec["readback"], "key": bytes.fromhex(sec["key"])}
        if st["op_state"] not in ("CONFIRMED", "UNCERTAIN", "MANUAL") and st["state"] in ("approved", "publishing"):
            target = BenchIga(iga["url"], iga["push"], iga["key"], IGA_TIMEOUT_S)
            target.run, target.tag = run, tag
            pub = Publisher(lambda: psycopg.connect(dsn("ns_publisher", db)), store, target,
                            "iga-1", "pub-bench", sleep=lambda _s: None)
            rep = None
            for _try in range(4):  # a lease held by a live worker: wait for its expiry (30 s TTL)
                rep = timed(run, k("publish"), lambda: pub.run_once([tenant]), {"mock_iga": iga_p["pid"]})
                if not rep.locked:
                    break
                time.sleep(31)
            assert rep is not None
            res[k("outcome")] = asdict(rep)
            run.die_at(k("publish"), "after")
            st = probe(env, idx)
            if st["op_state"] not in ("CONFIRMED", "UNCERTAIN", "MANUAL"):
                raise Blocked(f"{k('publish')} did not reach the target: {asdict(rep)}")
        rec = k("publish") not in res["done"]
    else:
        rec = k("publish") not in res["done"]
    run.finish_unit(k("publish"), rec)

    # ---- reconcile by readback ----
    run.pause_point(f"before {k('reconcile')}")
    if st["state"] != "reconciled":
        assert iga_p is not None
        run.die_at(k("reconcile"), "before")
        recn = Reconciler(lambda: psycopg.connect(dsn("ns_reconciler", db)),
                          IgaClient(iga_p["url"], sec["readback"], bytes.fromhex(sec["key"]), IGA_TIMEOUT_S), "rec-bench")
        rr = timed(run, k("reconcile"), lambda: recn.run_once([tenant]))
        res.setdefault(k("outcome"), {}).update(reconciled=rr.reconciled, reconcile_pending=rr.pending,
                                                reconcile_manual=rr.manual, reconcile_unreachable=rr.unreachable)
        st = probe(env, idx)
        if st["state"] != "reconciled":
            raise Blocked(f"{k('reconcile')} did not finish: batch {st['state']}, operation {st['op_state']}."
                          " A person decides this release. The run never sends it again")
        rec = False
    else:
        rec = k("reconcile") not in res["done"]
    procs.stop("mock_iga")
    cnt = ledger_counts(env["work"], idx + 1)
    dc = st["manifest"]["diff_counts"]
    want = sum(int(dc[x]) for x in ("added", "changed", "deleted")) if isinstance(dc, dict) else -1
    res[k("target_apply_log")] = cnt["apply_log_all"]
    res[k("final")] = {"batch_state": st["state"], "op_state": st["op_state"], "ledger": cnt,
                       "diff_counts": dc, "ledger_matches_diff": cnt["effects"] == want and cnt["apply_log"] == 1}
    with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as c:
        res[k("db_bytes")] = c.execute("SELECT pg_database_size(%s)", (db,)).fetchone()[0]
    res[k("wal_bytes")] = dir_bytes(ROOT / "var" / "pgdata" / "pg_wal")
    run.finish_unit(k("reconcile"), rec)


def drill(db: str, work: Path, tenant: uuid.UUID) -> dict[str, Any]:
    """Back up the live run, restore into a new database, check the artifacts, then drop the copy."""
    from nullshift import ops
    t = time.perf_counter()
    m = ops.backup(db, work / "art", work / "bk")
    backup_s = time.perf_counter() - t
    new = db + "_r"
    t = time.perf_counter()
    ops.restore(work / "bk", new, work / "art2")
    restore_s = time.perf_counter() - t
    try:
        with psycopg.connect(dsn("ns_backup", new)) as c:
            chk = ops.verify_artifacts(c, FileArtifactStore(work / "art2"), tenant)
    finally:
        psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True).execute(
            f'DROP DATABASE IF EXISTS "{new}" WITH (FORCE)')
    return {**m, "backup_s": round(backup_s, 2), "restore_s": round(restore_s, 2),
            "artifacts_checked": chk.checked, "artifacts_ok": chk.ok}


def _live(meta: dict[str, Any]) -> bool:
    return alive(int(meta.get("pid", 0)), int(meta.get("pid_ticks", 0)))


def load_state(run_id: str) -> dict[str, Any] | None:
    p = BENCH / run_id / "state.json"
    return json.loads(p.read_text()) if p.exists() else None


def drop_db(db: str) -> None:
    with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)')


def status(run_id: str) -> int:
    s = load_state(run_id)
    if s is None:
        print(f"no run {run_id}")
        return 1
    r, m = s["res"], s["meta"]
    state = "paused" if PAUSE.exists() and _live(m) else ("running" if _live(m) else "not running")
    print(f"run {run_id}: {r['status']} ({state}), rows {r['rows']}, active {r.get('active_s')} s,"
          f" paused {r.get('paused_s')} s, sessions {r.get('sessions')}")
    print(f"current stage: {r.get('current_stage')}, done: {', '.join(r['done']) or 'none'}")
    print(f"peak RSS sum {r.get('peak_rss_sum_kb', 0) // 1024} MiB, pause file {PAUSE} "
          f"{'exists' if PAUSE.exists() else 'absent'}")
    hb = BENCH / run_id / "heartbeat.log"
    if hb.exists():
        print("last heartbeat:", hb.read_text().splitlines()[-1])
    return 0


def run_it(a: argparse.Namespace, run_id: str, n: int, st: dict[str, Any] | None) -> int:
    out = a.out or (Path(st["meta"]["out"]) if st else None) or ROOT / "docs" / "evidence" / "perf" / f"tier-{n}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    run = Run(run_id, n, out, st)
    if st:
        if _live(st["meta"]) and st["meta"]["pid"] != os.getpid():
            raise Refuse(f"run {run_id} is still running (pid {st['meta']['pid']})")
        no_b = bool(st["meta"]["no_b"])
        if n != st["res"]["rows"]:
            raise Refuse(f"run {run_id} has {st['res']['rows']} rows, not {n}")
    else:
        no_b = bool(a.no_b)
        run.meta.update(out=str(out), no_b=no_b, delta=bool(a.delta), db="ns_b_" + run_id.replace("-", "_"), drill=bool(a.drill),
                        secrets={"hr_token": secrets.token_hex(16), "hr_control": secrets.token_hex(16),
                                 **{k: secrets.token_hex(16) for k in ("push", "readback", "oracle", "control")},
                                 "key": secrets.token_hex(32)})
    db = run.meta["db"]
    work = run.dir / "work"
    procs = Procs(run, work)

    def stop_mocks() -> None:
        procs.stop_all()

    run.on_stop = stop_mocks
    run.save()
    threading.Thread(target=run.guard, daemon=True).start()
    run.log(f"{'resume' if st else 'start'} run {run_id}, {n} rows, session {run.res['sessions']}")
    try:
        procs.kill_leftovers()
        os.environ["NS_DB_URL"] = (f"postgresql+psycopg://ns_owner:{(SECRETS / 'ns_owner').read_text().strip()}"
                                   f"@127.0.0.1:{PORT}/{db}")
        if "setup" not in run.res["done"]:  # a crash inside setup leaves nothing to keep: start it again
            drop_db(db)
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True)
            run.res["current_stage"] = "setup"
            with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as c:
                c.execute(f'CREATE DATABASE "{db}" OWNER ns_owner')
            command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
            tenant, domain, source = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
            with psycopg.connect(dsn("nsadmin", db), autocommit=True) as a_:
                a_.execute("INSERT INTO tenant (id, name) VALUES (%s, 'bench')", (tenant,))
                a_.execute("INSERT INTO identity_domain (tenant_id, id, approved_generation,"
                           " reconciled_generation) VALUES (%s, %s, 0, 0)", (tenant, domain))
                a_.execute("INSERT INTO source (tenant_id, id, domain_id, external_id) VALUES (%s,%s,%s,'hr-1')",
                           (tenant, source, domain))
            store = FileArtifactStore(work / "art")
            with psycopg.connect(dsn("ns_training", db)) as c:
                m = registry.register(c, tenant, store, model_bytes(), "trainer")
            with psycopg.connect(dsn("ns_release", db)) as c:
                amodels.bootstrap(c, Principal("bench", "bench", tenant, frozenset([domain]),
                                               frozenset(["model_approver"])), m)
            run.meta.update(tenant=str(tenant), domain=str(domain), source=str(source))
            run.res["setup_s"] = round(run.active_s(), 2)
            run.finish_unit("setup")
        env = {"db": db, "tenant": uuid.UUID(run.meta["tenant"]), "domain": uuid.UUID(run.meta["domain"]),
               "source": uuid.UUID(run.meta["source"]), "store": FileArtifactStore(work / "art"), "work": work}
        cycle(run, "A", 0, env, procs)
        if not no_b:
            cycle(run, "B", 1, env, procs, bool(run.meta.get("delta")))
        if run.meta.get("drill"):
            run.res["drill"] = drill(db, work, env["tenant"])
        run.res["artifact_bytes"] = dir_bytes(work / "art")
        run.res["status"] = "ok"
        return 0
    except Refuse as e:
        run.res["status"] = f"refused: {e}"
        print(f"REFUSED: {e}", file=sys.stderr)
        return EXIT_REFUSED
    except Blocked as e:
        run.res["status"] = f"blocked: {e}"
        print(f"BLOCKED: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    except BaseException as e:
        run.res["status"] = f"error: {type(e).__name__}: {e}"[:500]
        raise
    finally:
        run.stop.set()
        procs.stop_all()
        run.peaks()
        run.save()
        if run.res["status"] == "ok":  # a finished run leaves nothing behind. Every other run is kept.
            drop_db(db)
            shutil.rmtree(run.dir, ignore_errors=True)
        else:
            run.log(f"kept run {run_id}: {run.res['status']}. Resume: run_tier.py --resume {run_id}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rows", type=int, nargs="?")
    ap.add_argument("--run-id")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--no-b", action="store_true")
    ap.add_argument("--delta", action="store_true", help="cycle B fetches a sparse delta (only the changed rows)")
    ap.add_argument("--drill", action="store_true", help="time backup and restore of this run (SRE-03)")
    ap.add_argument("--pause", action="store_true", help="create the pause file")
    ap.add_argument("--resume", metavar="RUN_ID", help="remove the pause file, or continue a stopped run")
    ap.add_argument("--status", metavar="RUN_ID")
    ap.add_argument("--clean", metavar="RUN_ID", help="drop the database and files of a kept run")
    a = ap.parse_args()
    if a.pause:
        PAUSE.parent.mkdir(parents=True, exist_ok=True)
        PAUSE.touch()
        print(f"pause file created: {PAUSE}")
        return 0
    if a.status:
        return status(a.status)
    if a.clean:
        s = load_state(a.clean)
        if s and _live(s["meta"]):
            print("run is still running", file=sys.stderr)
            return 1
        drop_db("ns_b_" + a.clean.replace("-", "_"))
        shutil.rmtree(BENCH / a.clean, ignore_errors=True)
        print(f"cleaned {a.clean}")
        return 0
    try:
        if a.resume:
            s = load_state(a.resume)
            if s is None:
                print(f"no run {a.resume}", file=sys.stderr)
                return 1
            if _live(s["meta"]):
                if PAUSE.exists():
                    PAUSE.unlink()
                    print("pause file removed: the run resumes")
                else:
                    print("the run is running and not paused")
                return 0
            PAUSE.unlink(missing_ok=True)
            return run_it(a, a.resume, int(s["res"]["rows"]), s)
        if a.rows is None:
            ap.error("rows is required")
        run_id = a.run_id or uuid.uuid4().hex[:10]
        if not run_id.replace("-", "").replace("_", "").isalnum() or len(run_id) > 40 or not run_id.islower() and not run_id.isdigit():
            ap.error("run id: lower case letters, digits, - and _")
        return run_it(a, run_id, a.rows, load_state(run_id))
    except Refuse as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
