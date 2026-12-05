# ruff: noqa: F811
"""G3: three tenants release at the same time, and a soak with real worker processes.

The soak length comes from NS_SOAK_SECONDS (default 12 s, a smoke run). The evidence run uses 1800 s and
NS_SOAK_OUT=<file> for the JSON result. The soak drives one batch after another through the two real worker
processes and samples worker memory, database size and connection count."""
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "safety"))  # reuse the worker test helpers
from test_push_delivery import rig  # noqa: F401
from test_worker_e2e import env, secrets_dir, start, until

from conftest import connect
from delfix import Rig, model_invariants, unapproved_effects
from hrfix import org


def test_three_tenants_release_concurrently_without_crossing(rig: Rig, tmp_path: Path) -> None:
    rigs = [rig]
    for i in (1, 2):
        r = Rig(rig.db, rig.world, rig.hr, rig.iga, tmp_path / f"art{i}", holder=f"pub-{i}")
        rigs.append(r)
    held = []
    for i, r in enumerate(rigs):  # one HR source: the tenants fetch one after another, then deliver together
        b, d, v = r.held(org(8 + i))
        held.append((r, r.approve(b, d, v)))
    errors: list[BaseException] = []

    def deliver(r: Rig) -> None:
        try:
            r.deliver()
        except BaseException as e:  # noqa: BLE001 - reported below
            errors.append(e)

    ts = [threading.Thread(target=deliver, args=(r,)) for r, _ in held]
    for t in ts:
        t.start()
    for t in ts:
        t.join(60)
    assert errors == []
    assert all(r.pointers() == (1, 1) for r, _ in held)
    assert len(rig.iga.ledger()["apply_log"]) == 3
    assert unapproved_effects(rig.world, rig.iga) == []
    for r, _ in held:
        model_invariants(rig.world, rig.iga, r.tenant)
        with connect("ns_release", rig.db) as c:  # row security: a tenant sees only its own rows
            from nullshift.control.release import tenant_tx
            with tenant_tx(c, r.tenant) as cur:
                cur.execute("SELECT count(*) AS n, count(DISTINCT tenant_id) AS t FROM batch")
                row = cur.fetchone()
                assert (row["n"], row["t"]) == (1, 1)  # type: ignore[index]
        others = [x for x, _ in held if x is not r]
        assert all(r.store.inventory(x.tenant) == [] for x in others)  # no artifact of another tenant in its store


def rss_kb(pid: int) -> int:
    for ln in Path(f"/proc/{pid}/status").read_text().splitlines():
        if ln.startswith("VmRSS:"):
            return int(ln.split()[1])
    return 0


def test_soak_with_real_workers(rig: Rig, tmp_path: Path) -> None:
    seconds = float(os.environ.get("NS_SOAK_SECONDS", "12"))
    sec = secrets_dir(rig, tmp_path)
    e = env(rig, tmp_path, sec, NS_WORKER_INTERVAL="0.3")
    pub, rec = start("publish", e), start("reconcile", e)
    samples: list[dict[str, float]] = []
    done, t0, i = 0, time.time(), 0
    try:
        while time.time() - t0 < seconds:
            b, d, v = rig.held(org(8 + i % 40))
            rig.approve(b, d, v)
            i += 1
            assert until(lambda: rig.pointers() == (i, i), 60), f"batch {i} was not delivered"
            done = i
            if i % 10 == 1 or time.time() - t0 >= seconds:
                db = rig.world.row("SELECT pg_database_size(current_database()),"
                                   " (SELECT count(*) FROM pg_stat_activity)")
                samples.append({"t": round(time.time() - t0, 1), "batches": i, "pub_rss_kb": rss_kb(pub.pid),
                                "rec_rss_kb": rss_kb(rec.pid), "db_bytes": db[0], "connections": db[1]})  # type: ignore[index]
    finally:
        for p in (pub, rec):
            p.send_signal(signal.SIGTERM)
        for p in (pub, rec):
            p.communicate(timeout=30)
    assert done >= 1 and len(rig.iga.ledger()["apply_log"]) == done
    assert unapproved_effects(rig.world, rig.iga) == []
    model_invariants(rig.world, rig.iga, rig.tenant)
    first, last = samples[1] if len(samples) > 2 else samples[0], samples[-1]  # skip the warm-up sample
    growth_mb = max(last["pub_rss_kb"] - first["pub_rss_kb"], last["rec_rss_kb"] - first["rec_rss_kb"]) / 1024
    result = {"seconds": round(time.time() - t0), "batches": done, "worker_rss_growth_mib": round(growth_mb, 1),
              "max_connections": max(s["connections"] for s in samples), "samples": samples}
    if out := os.environ.get("NS_SOAK_OUT"):
        Path(out).write_text(json.dumps(result, indent=1))
    assert growth_mb < 100, result
