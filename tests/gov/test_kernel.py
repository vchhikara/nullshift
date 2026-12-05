"""GOV-01, GOV-02, GOV-03, GOV-05 (kernel part): exact release, races and refusals."""
import threading
import uuid
from typing import Any

import pytest

from conftest import World, connect
from nullshift.control.release import Refused, approve, reject, supersede


def A(world: World, t: uuid.UUID, b: uuid.UUID, digest: str, v: int = 0) -> int:
    return world.assessment(t, b, digest, v)


def counts(world: World, tenant: uuid.UUID, batch: uuid.UUID) -> dict[str, Any]:
    q = world.row
    return {
        "state": q("SELECT state FROM batch WHERE id=%s", batch)[0],  # type: ignore[index]
        "decisions": q("SELECT count(*) FROM decision WHERE batch_id=%s", batch)[0],  # type: ignore[index]
        "outbox": q("SELECT count(*) FROM outbox WHERE batch_id=%s", batch)[0],  # type: ignore[index]
    }


def test_positive_control_approve_releases_exact_payload(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d)
    with connect("ns_release", db) as c:
        assert approve(c, t, b, 0, digest, "rev1", A(world, t, b, digest, 0)) == 1
    assert counts(world, t, b) == {"state": "approved", "decisions": 1, "outbox": 1}
    assert world.row("SELECT approved_generation FROM identity_domain WHERE id=%s", d) == (1,)
    assert world.row("SELECT candidate_digest, release_generation FROM outbox WHERE batch_id=%s",
                     b) == (digest, 1)
    assert world.row("SELECT count(*) FROM audit_log WHERE tenant_id=%s AND event <> 'review_recommend'", t) == (1,)  # the fixture adds the recommendation


@pytest.mark.parametrize("version,digest_ok", [(1, True), (0, False)])
def test_stale_version_or_changed_digest_refused(db: str, world: World, version: int,
                                                 digest_ok: bool) -> None:
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d)
    with connect("ns_release", db) as c, pytest.raises(Refused):
        approve(c, t, b, version, digest if digest_ok else "f" * 64, "rev1", A(world, t, b, digest if digest_ok else "f" * 64, version))
    assert counts(world, t, b) == {"state": "held", "decisions": 0, "outbox": 0}


@pytest.mark.parametrize("state", ["receiving", "sealed", "assessing", "approved", "rejected"])
def test_only_held_batches_can_be_decided(db: str, world: World, state: str) -> None:
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d, state=state)
    with connect("ns_release", db) as c:
        a = A(world, t, b, digest, 0)
        for act in (lambda *x: approve(*x, a), reject, supersede):
            with pytest.raises(Refused):
                act(c, t, b, 0, digest, "rev1")
    assert counts(world, t, b)["decisions"] == 0


def test_second_decision_refused_and_no_duplicate_outbox(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d)
    with connect("ns_release", db) as c:
        approve(c, t, b, 0, digest, "rev1", A(world, t, b, digest, 0))
        with pytest.raises(Refused):
            approve(c, t, b, 0, digest, "rev2", A(world, t, b, digest, 0))
        with pytest.raises(Refused):
            reject(c, t, b, 1, digest, "rev2")
    assert counts(world, t, b) == {"state": "approved", "decisions": 1, "outbox": 1}


def test_rejected_batch_cannot_be_approved_and_pointer_stays(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d)
    with connect("ns_release", db) as c:
        reject(c, t, b, 0, digest, "rev1")
        with pytest.raises(Refused):
            approve(c, t, b, 1, digest, "rev2", A(world, t, b, digest, 1))
    assert world.row("SELECT approved_generation FROM identity_domain WHERE id=%s", d) == (0,)
    assert counts(world, t, b) == {"state": "rejected", "decisions": 1, "outbox": 0}


def test_wrong_tenant_cannot_decide(db: str, world: World) -> None:
    ta, tb = world.tenant(), world.tenant()
    b, digest = world.batch(ta, world.domain(ta))
    with connect("ns_release", db) as c, pytest.raises(Refused):
        approve(c, tb, b, 0, digest, "rev1", A(world, ta, b, digest, 0))
    assert counts(world, ta, b)["state"] == "held"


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


def test_concurrent_approve_and_reject_one_winner(db: str, world: World) -> None:
    for _ in range(40):
        t = world.tenant()
        d = world.domain(t)
        b, digest = world.batch(t, d)
        a = A(world, t, b, digest, 0)
        out = race(db, [lambda c: approve(c, t, b, 0, digest, "r1", a),
                        lambda c: reject(c, t, b, 0, digest, "r2")])
        assert sorted(type(o).__name__ for o in out) == ["NoneType", "Refused"], out
        got = counts(world, t, b)
        assert got["decisions"] == 1 and got["state"] in ("approved", "rejected")
        assert got["outbox"] == (1 if got["state"] == "approved" else 0)
        gen = 1 if got["state"] == "approved" else 0
        assert world.row("SELECT approved_generation FROM identity_domain WHERE id=%s", d) == (gen,)


def test_two_batches_same_base_cannot_both_be_approved(db: str, world: World) -> None:
    """Write skew: each batch row is fine alone, the domain pointer allows one only."""
    for _ in range(40):
        t = world.tenant()
        d = world.domain(t)
        (b1, g1), (b2, g2) = world.batch(t, d), world.batch(t, d)
        a1, a2 = A(world, t, b1, g1, 0), A(world, t, b2, g2, 0)
        out = race(db, [lambda c: approve(c, t, b1, 0, g1, "r1", a1),
                        lambda c: approve(c, t, b2, 0, g2, "r2", a2)])
        assert sorted(type(o).__name__ for o in out) == ["NoneType", "Refused"], out
        assert world.row("SELECT approved_generation FROM identity_domain WHERE id=%s", d) == (1,)
        assert world.row("SELECT count(*) FROM outbox WHERE tenant_id=%s", t) == (1,)


def test_dependent_batch_waits_for_reconciliation(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    (b1, g1), (b2, g2) = world.batch(t, d, base=0), world.batch(t, d, base=1)
    with connect("ns_release", db) as c:
        approve(c, t, b1, 0, g1, "r1", A(world, t, b1, g1, 0))
        with pytest.raises(Refused):  # predecessor released but not reconciled
            approve(c, t, b2, 0, g2, "r1", A(world, t, b2, g2, 0))
    world.admin.execute("UPDATE identity_domain SET reconciled_generation = 1 WHERE id = %s",
                        (d,))  # setup shortcut: the real reconciler is in tests/safety
    with connect("ns_release", db) as c:
        assert approve(c, t, b2, 0, g2, "r1", A(world, t, b2, g2, 0)) == 2
