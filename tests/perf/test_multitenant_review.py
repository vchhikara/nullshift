# ruff: noqa: F811
"""G3 (1): two tenants with interleaved batches and their own reviewers, through the real review app and the
real worker processes. Tenant A never reads, decides or releases a batch of tenant B, and the reverse.
Mock HR and mock IGA run as separate processes. Reviewers here are scripts."""
import json
import signal
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "safety"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sre"))
from test_multitenant_soak import held_with_date
from test_push_delivery import rig  # noqa: F401
from test_review_ui import UI, loaded, ui  # noqa: F401
from test_worker_e2e import env, secrets_dir, until

from delfix import Rig, model_invariants, unapproved_effects
from hrfix import org
from nullshift.review import evidence

PER_TENANT = 4


def make(r: Rig, ui: UI, i: int) -> tuple[uuid.UUID, str, int, int]:
    """Seal one batch of rig r through the real ingest path and attach a full review assessment."""
    b, digest, version = held_with_date(r, org(8 + i), i)  # type: ignore[misc]
    day = ui.stream[522]
    ids = [f"E{k:05d}" for k in range(5)]
    ev = evidence.build(ui.loaded, day.iso, day.f, changes=[{"id": k, "fields": ["department"]} for k in ids],
                        impact={"effects": [[k, "update"] for k in ids], "privileged_grants": [], "role_changes": []},
                        plans=[{"plan_id": "p", "size": 5}])
    return b, digest, version, r.world.assessment(r.tenant, b, digest, version, evidence=json.dumps(ev), recommend=False)


def test_two_tenants_interleaved_reviewers_and_workers(rig: Rig, ui: UI, tmp_path: Path) -> None:
    a = rig
    b = Rig(rig.db, rig.world, rig.hr, rig.iga, rig.store.root, holder="pub-2")  # same store root, own tenant
    assert a.tenant != b.tenant
    ui.t = a.tenant  # the UI helper signs tokens for ui.t by default
    rev = {x.tenant: (ui.h("rita", "reviewer", tenant=x.tenant, domains=[x.domain]),
                      ui.h("alan", "approver", tenant=x.tenant, domains=[x.domain])) for x in (a, b)}
    sec = secrets_dir(rig, tmp_path)
    e = env(rig, tmp_path, sec, NS_WORKER_TENANTS=f"{a.tenant},{b.tenant}")
    logs = {m: open(tmp_path / f"{m}.log", "w") for m in ("publish", "reconcile")}  # noqa: SIM115
    procs = [subprocess.Popen([sys.executable, "-m", "nullshift.worker", m], env=e, text=True,
                              stdout=logs[m], stderr=subprocess.STDOUT) for m in logs]
    c = ui.client
    try:
        for rnd in range(PER_TENANT):  # a domain takes one open batch at a time (base generation), so one round per generation
            items = {x.tenant: make(x, ui, rnd * 2 + (x is b)) for x in (a, b)}  # sealed in turn: A, B
            for x, y in ((a, b), (b, a)):  # reads: the own batch is visible, the other tenant's is not
                rita = rev[x.tenant][0]
                listing = c.get("/batches", headers=rita).text
                assert str(items[x.tenant][0]) in listing and str(items[y.tenant][0]) not in listing
                assert c.get(f"/batches/{items[x.tenant][0]}", headers=rita).status_code == 200
                bid, digest, ver, asm = items[y.tenant]
                assert c.get(f"/batches/{bid}", headers=rita).status_code == 404
                body = ui.form(bid, digest, asm, ver)  # a decision on the other tenant's batch is refused
                for verb, who in (("recommend", 0), ("approve", 1)):
                    assert c.post(f"/batches/{bid}/{verb}", content=body, headers=rev[x.tenant][who]).status_code in (403, 404, 409)
            assert rig.world.row("SELECT count(*) FROM decision WHERE tenant_id IN (%s, %s)", a.tenant, b.tenant) == (rnd * 2,)  # the refusals decided nothing
            assert {r[0] for r in rig.world.admin.execute("SELECT state FROM batch WHERE state IN ('held','approved') AND tenant_id IN (%s, %s)", (a.tenant, b.tenant)).fetchall()} == {"held"}
            for x in (a, b):  # decisions interleaved by tenant, each by its own reviewers
                bid, digest, ver, asm = items[x.tenant]
                body = ui.form(bid, digest, asm, ver)
                assert c.post(f"/batches/{bid}/recommend", content=body, headers=rev[x.tenant][0]).status_code == 200
                assert c.post(f"/batches/{bid}/approve", content=body, headers=rev[x.tenant][1]).status_code == 200
            assert until(lambda: a.pointers() == (rnd + 1, rnd + 1) and b.pointers() == (rnd + 1, rnd + 1), 60), (
                rnd, a.pointers(), b.pointers())
    finally:
        for p in procs:
            p.send_signal(signal.SIGTERM)
        for p in procs:
            p.wait(timeout=30)
    ledger = rig.iga.ledger()["apply_log"]
    assert len(ledger) == 2 * PER_TENANT
    for x in (a, b):  # each tenant's domain has exactly its own applies, generations 1..N, once each
        mine = sorted(e["generation"] for e in ledger if e["domain"] == str(x.domain))
        assert mine == list(range(1, PER_TENANT + 1)), mine
        model_invariants(rig.world, rig.iga, x.tenant)
        assert rig.world.row("SELECT count(*) FROM decision WHERE tenant_id=%s AND verdict='approve'", x.tenant) == (PER_TENANT,)
    assert unapproved_effects(rig.world, rig.iga) == []
