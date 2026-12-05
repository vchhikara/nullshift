# ruff: noqa: F811
"""G3: three tenants release at the same time, and a soak with real worker processes.

The soak length comes from NS_SOAK_SECONDS (default 12 s, a smoke run). The rate comes from NS_SOAK_RATE
(batches per second, default 1). The evidence run uses 1800 s and NS_SOAK_OUT=<file> for the JSON result.
ADR-0017 rule: after the first NS_SOAK_WARMUP seconds (default 300) the worker memory stays within 10% of its
value at that time. The rule applies only when the run is longer than twice the warm-up. The soak drives one batch after another through the two real worker
processes and samples worker memory, database size and connection count."""
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "safety"))  # reuse the worker test helpers
from test_push_delivery import rig  # noqa: F401
from test_worker_e2e import env, secrets_dir, until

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


def held_with_date(r: Rig, rows: list[dict[str, object]], i: int) -> tuple[object, str, int]:
    """Like Rig.held, but each generation gets its own as_of (the mock HR default allows only 31 days)."""
    from datetime import UTC, datetime, timedelta

    from nullshift.ingest.seal import hold_for_review, seal
    as_of = (datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=i + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r.hr._c("POST", "/_control/generations", json={"rows": rows, "page_size": 3, "as_of": as_of})
    f = r.hr.client().fetch("snapshot")
    with connect("ns_ingestion", r.db) as c:
        s = seal(c, r.store, r.tenant, r.domain, r.source, "hr-1", f)
    with connect("ns_assessment", r.db) as c:
        v = hold_for_review(c, r.tenant, s.batch_id)
    return s.batch_id, s.manifest_digest, v


def rss_kb(pid: int) -> int:
    for ln in Path(f"/proc/{pid}/status").read_text().splitlines():
        if ln.startswith("VmRSS:"):
            return int(ln.split()[1])
    return 0


def smaps_kb(pid: int) -> dict[str, int]:
    out = {}
    for ln in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
        k, _, v = ln.partition(":")
        if k in ("Anonymous", "Private_Dirty"):
            out[k] = int(v.split()[0])
    return out


def test_soak_with_real_workers(rig: Rig, tmp_path: Path) -> None:
    seconds = float(os.environ.get("NS_SOAK_SECONDS", "12"))
    period = 1 / float(os.environ.get("NS_SOAK_RATE", "1"))
    warmup = float(os.environ.get("NS_SOAK_WARMUP", "300"))
    sec = secrets_dir(rig, tmp_path)
    e = env(rig, tmp_path, sec, NS_WORKER_INTERVAL=os.environ.get("NS_SOAK_INTERVAL", "0.3"))
    logs = {m: open(tmp_path / f"{m}.log", "w") for m in ("publish", "reconcile")}  # a pipe would fill in a long run  # noqa: SIM115
    trace = os.environ.get("NS_SOAK_TRACE")  # debug: heap snapshots, see trace_worker.py
    if trace:
        e = {**e, "NS_TRACE_DIR": trace}
    pub, rec = (subprocess.Popen([sys.executable, str(Path(__file__).with_name("trace_worker.py")), m] if trace
                                 else [sys.executable, "-m", "nullshift.worker", m], env=e, text=True,
                                 stdout=logs[m], stderr=subprocess.STDOUT) for m in ("publish", "reconcile"))
    samples: list[dict[str, float]] = []
    done, t0, i = 0, time.time(), 0
    try:
        while time.time() - t0 < seconds:
            tick = time.time()
            b, d, v = held_with_date(rig, org(8 + i % 40), i)
            rig.approve(b, d, v)
            i += 1
            assert until(lambda: rig.pointers() == (i, i), 60), (
                f"batch {i} was not delivered", rig.pointers(), ("pub alive", pub.poll(), "rec alive", rec.poll()),
                rig.world.admin.execute("SELECT holder, expires_at > now() AS live, expires_at FROM lease").fetchall(),
                rig.world.row("SELECT state FROM batch WHERE id=%s", b),
                rig.world.admin.execute("SELECT state, count(*) FROM operation GROUP BY state").fetchall(),
                rig.world.admin.execute("SELECT state, count(*) FROM batch WHERE tenant_id = %s GROUP BY state", (rig.tenant,)).fetchall(),
                rig.world.admin.execute("SELECT o.status, o.release_generation, o.created_at FROM outbox o"
                                        " WHERE o.batch_id = %s", (b,)).fetchall())
            done = i
            if i % 10 == 1 or time.time() - t0 >= seconds:
                db = rig.world.row("SELECT pg_database_size(current_database()),"
                                   " (SELECT count(*) FROM pg_stat_activity)")
                samples.append({"t": round(time.time() - t0, 1), "batches": i, "pub_rss_kb": rss_kb(pub.pid),
                                "rec_rss_kb": rss_kb(rec.pid), "db_bytes": db[0], "connections": db[1],
                                "pub_anon_kb": smaps_kb(pub.pid)["Anonymous"], "rec_anon_kb": smaps_kb(rec.pid)["Anonymous"]})  # type: ignore[index]
            time.sleep(max(0.0, period - (time.time() - tick)))  # fixed rate
    finally:
        for p in (pub, rec):
            p.send_signal(signal.SIGTERM)
        for p in (pub, rec):
            p.wait(timeout=30)
        for m in logs:
            lines = (tmp_path / f"{m}.log").read_text().splitlines()
            print(m, "log tail:", *lines[-6:], sep="\n  ")
            if out := os.environ.get("NS_SOAK_OUT"):  # keep the log: a failed soak needs it
                Path(out).with_suffix(f".{m}.log").write_text("\n".join(lines[-400:]) + "\n")
    assert done >= 1 and len(rig.iga.ledger()["apply_log"]) == done
    assert unapproved_effects(rig.world, rig.iga) == []
    model_invariants(rig.world, rig.iga, rig.tenant)
    held_left = rig.world.admin.execute("SELECT state, count(*) FROM batch WHERE tenant_id = %s GROUP BY state", (rig.tenant,)).fetchall()
    assert [r[0] for r in held_left if r[0] in ("sealed", "assessing", "held", "approved")] == [], held_left  # no hold left behind
    assert rig.world.row("SELECT count(*) FROM outbox WHERE status <> 'done' AND tenant_id = %s", rig.tenant)[0] == 0  # type: ignore[index]
    late = [x for x in samples if x["t"] >= warmup]
    ratios = {k: max(x[k] for x in late) / late[0][k] for k in ("pub_rss_kb", "rec_rss_kb")} if late else {}
    result = {"seconds": round(time.time() - t0), "batches": done, "rate_per_s": 1 / period, "warmup_s": warmup,
              "peak_over_warmup_value": ratios, "batch_states": [list(r) for r in held_left],
              "max_connections": max(s["connections"] for s in samples), "samples": samples}
    if out := os.environ.get("NS_SOAK_OUT"):
        Path(out).write_text(json.dumps(result, indent=1))
    if seconds > 2 * warmup:
        assert all(r <= 1.10 for r in ratios.values()), result  # ADR-0017 G3 (3)
