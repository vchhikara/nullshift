"""PERF-01: time one workload tier through the real pipeline (see PLAN.md decision "M5 design").

    uv run python benchmarks/run_tier.py <rows> [--out FILE] [--no-b]

Real PostgreSQL, real artifact store, the separate mock HR and mock IGA processes. Cycle A loads N
rows into an empty base. Cycle B is a second full snapshot with 1 percent of rows changed.
Each stage is wall time (perf_counter). The run stops itself on a memory guard and reports it.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import socket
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
from nullshift.review.assess import hold_and_assess
from nullshift.training import artifact, registry

SECRETS = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
PORT = int(os.environ.get("NS_PG_PORT", "54329"))
RSS_STOP_KB = 8 * 1024 * 1024  # section 9 says 10 GiB, this host is shared, so the guard is stricter
MEM_AVAIL_STOP_KB = 1536 * 1024  # other stream share this host: keep 1.5 GiB free
TIMEOUT_S = 3600
PAGE = 5000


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


class Run:
    def __init__(self, n: int, out: Path) -> None:
        self.n, self.out = n, out
        self.res: dict[str, Any] = {"rows": n, "status": "running", "stages": {}, "peak_rss_kb": {}}
        self.pids: dict[str, int] = {"bench": os.getpid()}
        self.t0 = time.perf_counter()
        self.stop = threading.Event()
        self.on_stop: Any = None  # cleanup that the guard runs before it ends the process
        threading.Thread(target=self.guard, daemon=True).start()

    def save(self) -> None:
        self.res["elapsed_s"] = round(time.perf_counter() - self.t0, 2)
        self.out.write_text(json.dumps(self.res, indent=1, sort_keys=True))

    def peaks(self) -> None:
        self.res["peak_rss_kb"] = {k: kb(p, "VmHWM") for k, p in self.pids.items()}

    def guard(self) -> None:
        while not self.stop.wait(0.5):
            rss = sum(kb(p, "VmRSS") for p in self.pids.values())
            why = None
            if rss > RSS_STOP_KB:
                why = f"blocked: RSS sum {rss // 1024} MiB passed 8 GiB"
            elif mem_available_kb() < MEM_AVAIL_STOP_KB:
                why = "blocked: MemAvailable under 1.5 GiB"
            elif time.perf_counter() - self.t0 > TIMEOUT_S:
                why = "timed out after 60 min"
            if why:
                self.peaks()
                self.res["status"] = why
                self.res["rss_sum_kb_at_stop"] = rss
                self.save()
                if self.on_stop:
                    self.on_stop()
                os._exit(3)


def rows_for(n: int, changed: bool) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for k in range(n):
        dept = f"d{k % 50}"
        if changed and k % 100 == 7:  # 1 percent of rows get another department
            dept = f"d{(k + 1) % 50}"
        out.append({"id": f"e{k}", "status": "active", "manager_id": None if k == 0 else f"e{k // 2}",
                    "department": dept, "title": f"t{k % 20}", "privileged": k % 100 == 3})
    return out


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
    cache = ROOT / "var" / "bench" / "model-1001.bin"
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


def timed(res: dict[str, Any], key: str, fn: Any, watch: dict[str, int] | None = None) -> Any:
    """Wall time of one stage. `watch` names processes whose CPU seconds are also recorded."""
    res["current_stage"] = key
    c0 = {n: cpu_s(p) for n, p in (watch or {}).items()}
    t, p0, g0 = time.perf_counter(), time.process_time(), pg_cpu()
    r = fn()
    res["stages"][key] = round(time.perf_counter() - t, 3)
    res.setdefault("cpu_s", {})[key] = {"bench": round(time.process_time() - p0, 2), "postgres_all": round(pg_cpu() - g0, 2),
                                         **{n: round(cpu_s(p) - c0[n], 2) for n, p in (watch or {}).items()}}
    return r


def cycle(run: Run, tag: str, rows: list[dict[str, Any]], env: dict[str, Any]) -> None:
    res = run.res
    k = lambda s: f"{tag}_{s}"
    hr = env["hr"]
    t = time.perf_counter()
    r = httpx.post(hr["url"] + "/_control/generations", json={"rows": rows, "page_size": PAGE},
                   headers={"X-Control-Token": hr["control"]}, timeout=600)
    r.raise_for_status()
    res["stages"][k("source_publish_setup")] = round(time.perf_counter() - t, 3)
    client = HrClient(hr["url"], hr["token"], "hr-1", "employees", Limits(timeout_s=60.0))
    held_fetch = [timed(res, k("hr_fetch"), lambda: client.fetch("snapshot"))]  # list: freed after seal
    res[k("parts")] = len(held_fetch[0].parts)
    with psycopg.connect(dsn("ns_ingestion", env["db"])) as c:
        s = timed(res, k("seal"), lambda: seal(c, env["store"], env["tenant"], env["domain"],
                                                env["source"], "hr-1", held_fetch[0]))
    held_fetch.clear()
    with psycopg.connect(dsn("ns_assessment", env["db"])) as c:
        v, a = timed(res, k("hold_and_assess"),
                     lambda: hold_and_assess(c, env["store"], env["tenant"], s.batch_id))
    with psycopg.connect(dsn("ns_release", env["db"])) as c:
        timed(res, k("approve"), lambda: approve(c, env["tenant"], s.batch_id, v, s.manifest_digest,
                                                 "bench-rev", a))
    pub = Publisher(lambda: psycopg.connect(dsn("ns_publisher", env["db"])), env["store"],
                    IgaClient(env["iga"]["url"], env["iga"]["push"], env["iga"]["key"], 600.0),
                    "iga-1", "pub-bench", sleep=lambda _s: None)
    rep = timed(res, k("publish"), lambda: pub.run_once([env["tenant"]]), {"mock_iga": env["iga_pid"]})
    rec = Reconciler(lambda: psycopg.connect(dsn("ns_reconciler", env["db"])),
                     IgaClient(env["iga"]["url"], env["iga"]["readback"], env["iga"]["key"], 600.0),
                     "rec-bench")
    rr = timed(res, k("reconcile"), lambda: rec.run_once([env["tenant"]]))
    res[k("outcome")] = {**asdict(rep), "reconciled": rr.reconciled, "reconcile_pending": rr.pending}
    ledger = httpx.get(env["iga"]["url"] + "/oracle/ledger", timeout=600,
                       headers={"Authorization": f"Bearer {env['iga']['oracle']}"}).json()
    res[k("target_apply_log")] = len(ledger["apply_log"])
    run.peaks()
    run.save()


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rows", type=int)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--no-b", action="store_true")
    ap.add_argument("--drill", action="store_true", help="time backup and restore of this run (SRE-03)")
    a = ap.parse_args()
    out = a.out or ROOT / "docs" / "evidence" / "perf" / f"tier-{a.rows}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    run = Run(a.rows, out)
    work = ROOT / "var" / "bench" / f"run-{uuid.uuid4().hex[:8]}"
    work.mkdir(parents=True)
    db = "ns_b_" + uuid.uuid4().hex[:10]
    admin = psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True)
    admin.execute(f'CREATE DATABASE "{db}" OWNER ns_owner')
    os.environ["NS_DB_URL"] = (f"postgresql+psycopg://ns_owner:{(SECRETS / 'ns_owner').read_text().strip()}"
                               f"@127.0.0.1:{PORT}/{db}")
    procs: list[subprocess.Popen[bytes]] = []

    def cleanup() -> None:
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait(10)
        admin.execute(f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)')
        shutil.rmtree(work, ignore_errors=True)

    run.on_stop = cleanup
    try:
        command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
        hp, ip = free_port(), free_port()
        hr = {"url": f"http://127.0.0.1:{hp}", "token": secrets.token_hex(16),
              "control": secrets.token_hex(16)}
        iga = {"url": f"http://127.0.0.1:{ip}", **{k: secrets.token_hex(16)
               for k in ("push", "readback", "oracle", "control")}, "key": secrets.token_bytes(32)}
        penv = {**os.environ, "MOCK_HR_TOKEN": hr["token"], "MOCK_HR_CONTROL_TOKEN": hr["control"],
                "MOCK_HR_PORT": str(hp)}
        ienv = {**os.environ, "MOCK_IGA_PORT": str(ip), "MOCK_IGA_DB": str(work / "iga.sqlite"),
                "MOCK_IGA_PUSH_TOKEN": iga["push"], "MOCK_IGA_READBACK_TOKEN": iga["readback"],
                "MOCK_IGA_ORACLE_TOKEN": iga["oracle"], "MOCK_IGA_CONTROL_TOKEN": iga["control"],
                "MOCK_IGA_MAC_KEY": iga["key"].hex()}
        p1 = subprocess.Popen([sys.executable, "-I", str(ROOT / "services/mock_hr/main.py")],
                              env=penv, cwd=ROOT)
        p2 = subprocess.Popen([sys.executable, "-I", str(ROOT / "services/mock_iga/main.py")],
                              env=ienv, cwd=ROOT)
        procs += [p1, p2]
        run.pids.update(mock_hr=p1.pid, mock_iga=p2.pid)
        wait_up(hp)
        wait_up(ip)
        a_ = psycopg.connect(dsn("nsadmin", db), autocommit=True)
        tenant, domain, source = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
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
        env = {"db": db, "tenant": tenant, "domain": domain, "source": source, "store": store,
               "hr": hr, "iga": iga, "iga_pid": p2.pid}
        run.res["setup_s"] = round(time.perf_counter() - run.t0, 2)
        cycle(run, "A", rows_for(a.rows, False), env)
        if not a.no_b:
            cycle(run, "B", rows_for(a.rows, True), env)
        if a.drill:
            run.res["drill"] = drill(db, work, tenant)
        run.res["status"] = "ok"
        run.res["artifact_bytes"] = sum(f.stat().st_size for f in (work / "art").rglob("*") if f.is_file())
    except BaseException as e:
        run.res["status"] = f"error: {type(e).__name__}: {e}"[:500]
        raise
    finally:
        run.stop.set()
        run.peaks()
        run.save()
        cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
