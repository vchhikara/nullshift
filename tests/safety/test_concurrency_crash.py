# ruff: noqa: F811
"""GOV-01, GOV-03, GOV-04, GOV-08: many callers at once, and repeated restarts.

Real PostgreSQL, real mock IGA process. A finite run is evidence, not a proof.
"""
import threading
import uuid
from typing import Any

import pytest
from test_push_delivery import Crash, CrashingTarget, clean, expire_lease, rig  # noqa: F401

from conftest import World, connect
from delfix import Rig
from nullshift.control.release import Refused, approve, reject, supersede


def A(world: World, t: uuid.UUID, b: uuid.UUID, digest: str, v: int = 0) -> int:
    return world.assessment(t, b, digest, v)


def counts(world: World, tenant: uuid.UUID, batch: uuid.UUID) -> dict[str, Any]:
    q = world.row
    return {"state": q("SELECT state FROM batch WHERE id=%s", batch)[0],  # type: ignore[index]
            "decisions": q("SELECT count(*) FROM decision WHERE batch_id=%s", batch)[0],  # type: ignore[index]
            "outbox": q("SELECT count(*) FROM outbox WHERE batch_id=%s", batch)[0]}  # type: ignore[index]


def race(db: str, actions: list[Any]) -> list[BaseException | None]:
    """Run every action in its own connection at the same instant. Return each outcome."""
    barrier = threading.Barrier(len(actions))
    out: list[BaseException | None] = [None] * len(actions)

    def run(i: int) -> None:
        with connect("ns_release", db) as c:
            barrier.wait()
            try:
                actions[i](c)
            except BaseException as e:  # noqa: BLE001 - the test inspects every outcome
                out[i] = e

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(actions))]
    [th.start() for th in threads]
    [th.join() for th in threads]
    return out


def test_eight_approvers_race_on_one_batch_and_exactly_one_wins(db: str, world: World) -> None:
    for _ in range(10):
        t = world.tenant()
        d = world.domain(t)
        b, digest = world.batch(t, d)
        a = A(world, t, b, digest, 0)
        out = race(db, [lambda c, i=i: approve(c, t, b, 0, digest, f"r{i}", a) for i in range(8)])
        assert sorted(type(o).__name__ for o in out) == ["NoneType"] + ["Refused"] * 7, out
        assert counts(world, t, b) == {"state": "approved", "decisions": 1, "outbox": 1}
        assert world.row("SELECT approved_generation FROM identity_domain WHERE id=%s", d) == (1,)


def test_eight_batches_on_one_base_race_and_the_domain_takes_one(db: str, world: World) -> None:
    for _ in range(10):
        t = world.tenant()
        d = world.domain(t)
        bs = [world.batch(t, d) for _ in range(8)]
        acts = [lambda c, b=b, g=g: approve(c, t, b, 0, g, "r", A(world, t, b, g, 0)) for b, g in bs]
        out = race(db, acts)
        assert sum(o is None for o in out) == 1, out
        assert world.row("SELECT approved_generation FROM identity_domain WHERE id=%s", d) == (1,)
        assert world.row("SELECT count(*) FROM outbox WHERE domain_id=%s", d) == (1,)
        assert world.row("SELECT count(*) FROM batch WHERE domain_id=%s AND state='approved'", d) == (1,)


def test_mixed_approve_reject_supersede_on_one_batch_leave_one_decision(db: str, world: World) -> None:
    for _ in range(15):
        t = world.tenant()
        d = world.domain(t)
        b, digest = world.batch(t, d)
        a = A(world, t, b, digest, 0)
        out = race(db, [lambda c: approve(c, t, b, 0, digest, "r1", a),
                        lambda c: reject(c, t, b, 0, digest, "r2"),
                        lambda c: supersede(c, t, b, 0, digest, "r3"),
                        lambda c: reject(c, t, b, 0, digest, "r4")])
        assert sum(o is None for o in out) == 1 and all(o is None or isinstance(o, Refused) for o in out), out
        assert counts(world, t, b)["decisions"] == 1


def test_two_tenants_decide_at_the_same_time_without_touching_each_other(db: str, world: World) -> None:
    ta, tb = world.tenant(), world.tenant()
    da, dbm = world.domain(ta), world.domain(tb)
    (ba, ga), (bb, gb) = world.batch(ta, da), world.batch(tb, dbm)
    out = race(db, [lambda c: approve(c, ta, ba, 0, ga, "r", A(world, ta, ba, ga, 0)),
                    lambda c: reject(c, tb, bb, 0, gb, "r")])
    assert out == [None, None]
    assert counts(world, ta, ba)["state"] == "approved" and counts(world, tb, bb)["state"] == "rejected"
    assert world.row("SELECT approved_generation FROM identity_domain WHERE id=%s", dbm) == (0,)


def test_a_connection_that_dies_mid_decision_leaves_nothing_behind(db: str, world: World) -> None:
    """The decision is one transaction. A connection closed before commit changes nothing."""
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d)
    c = connect("ns_release", db)
    cur = c.cursor()
    cur.execute("BEGIN")
    cur.execute("SELECT set_config('app.tenant', %s, true)", (str(t),))
    cur.execute("SELECT * FROM identity_domain WHERE id = %s FOR UPDATE", (d,))
    c.close()  # the process dies with the locks held and nothing committed
    assert counts(world, t, b) == {"state": "held", "decisions": 0, "outbox": 0}
    with connect("ns_release", db) as c2:  # the locks are gone: a new decision works
        assert approve(c2, t, b, 0, digest, "r", A(world, t, b, digest, 0)) == 1


@pytest.mark.parametrize("when", ["before", "after"])
def test_restart_after_a_crash_three_times_never_resends(rig: Rig, when: str) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    pub = rig.publisher()
    pub.target = CrashingTarget(rig.iga.client(), when)
    with pytest.raises(Crash):
        pub.run_once([rig.tenant])
    n = 1 if when == "after" else 0
    for k in range(3):  # restart, crash-free, three times, with the lease expiring between
        expire_lease(rig)
        rig.publisher(holder=f"pub-{k}").run_once([rig.tenant])
        rig.reconciler(manual_after=1).run_once([rig.tenant])
        assert len(rig.iga.ledger()["apply_log"]) == n, f"restart {k}"
    clean(rig)


def test_a_worker_that_lost_its_lease_cannot_finish_but_the_next_one_can_read_back(rig: Rig) -> None:
    """Lease expiry in the middle of a send: the late worker's confirmation is refused."""
    b, d, v = rig.held()
    rig.approve(b, d, v)
    pub = rig.publisher()
    real = pub.target.send

    def slow_send(*a: Any) -> Any:
        ack = real(*a)  # the target applied the import
        expire_lease(rig)  # the lease ran out while the call was open
        return ack

    pub.target.send = slow_send  # type: ignore[method-assign]
    rep = pub.run_once([rig.tenant])
    assert rep.confirmed == 0 and rep.refused, rep  # the database refused the stale confirmation
    assert len(rig.iga.ledger()["apply_log"]) == 1
    rig.reconciler(manual_after=1).run_once([rig.tenant])  # readback proves the effect
    assert rig.pointers() == (1, 1) and len(rig.iga.ledger()["apply_log"]) == 1
    clean(rig)


def test_two_publishers_at_once_send_one_import(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    reports: list[Any] = []

    def go(name: str) -> None:
        reports.append(rig.publisher(holder=name).run_once([rig.tenant]))

    ts = [threading.Thread(target=go, args=(f"pub-{i}",)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(rig.iga.ledger()["apply_log"]) == 1
    assert sum(r.confirmed for r in reports) == 1
    rig.reconciler().run_once([rig.tenant])
    clean(rig)
