"""REV-BIND: a batch approval names an assessment whose model is the champion at commit time.

The many-round race cannot see commit order, so the two interleave tests below hold one side
open and prove the lock: promote waits for an open approve, and approve waits for an open promote.
"""
import threading
import time
import uuid
from typing import Any

import psycopg
import pytest

from conftest import World, connect
from nullshift.control.release import Refused, approve, tenant_tx


def promote(c: psycopg.Connection[Any], t: uuid.UUID, m: uuid.UUID, gen: int) -> None:
    with tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_model_promote(%s, %s, 'mia')", (m, gen))


def setup(world: World) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, str, int, uuid.UUID]:
    """Tenant, batch, digest, assessment on champion m1, and a promotable model m2."""
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d)
    m1 = world.champion(t)
    a = world.assessment(t, b, digest)
    m2 = world.model(t, "shadow_passed")
    return t, b, m1, digest, a, m2


def waiting(world: World) -> int:
    row = world.row("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
                    " AND datname = current_database()")
    return int(row[0])  # type: ignore[index]


def wait_for_lock(world: World, before: int) -> None:
    for _ in range(100):
        if waiting(world) > before:
            return
        time.sleep(0.05)
    raise AssertionError("no session waits on a lock")


def test_approve_after_promotion_is_refused_and_leaves_nothing(db: str, world: World) -> None:
    t, b, _m1, digest, a, m2 = setup(world)
    with connect("ns_release", db) as c:
        promote(c, t, m2, 1)
        with pytest.raises(Refused, match="champion"):
            approve(c, t, b, 0, digest, "r1", a)
    assert world.row("SELECT count(*) FROM decision WHERE batch_id=%s", b) == (0,)
    assert world.row("SELECT count(*) FROM outbox WHERE batch_id=%s", b) == (0,)
    assert world.row("SELECT state FROM batch WHERE id=%s", b) == ("held",)


def test_direct_insert_cannot_skip_the_binding(db: str, world: World) -> None:
    t, b, _m1, digest, a, _m2 = setup(world)
    other_b, other_digest = world.batch(t, world.domain(t))
    sql = ("INSERT INTO decision (tenant_id, batch_id, verdict, reviewer, batch_version,"
           " candidate_digest, assessment_id) VALUES (%s,%s,'approve','x',0,%s,%s)")
    with connect("ns_release", db) as c:
        for args in [(t, b, digest, None), (t, b, digest, a + 1000),  # none, unknown
                     (t, other_b, other_digest, a),  # assessment of another batch
                     (t, b, "f" * 64, a)]:  # other digest
            with pytest.raises(psycopg.Error), c.transaction(), c.cursor() as cur:
                cur.execute("SELECT set_config('app.tenant', %s, true)", (str(t),))
                cur.execute(sql, args)
    assert world.row("SELECT count(*) FROM decision WHERE tenant_id=%s", t) == (0,)


def test_open_approve_blocks_promote_and_decision_names_the_old_champion(
        db: str, world: World) -> None:
    t, b, m1, digest, a, m2 = setup(world)
    before = waiting(world)
    done: list[BaseException | None] = []

    def promoter() -> None:
        try:
            with connect("ns_release", db) as c:
                promote(c, t, m2, 1)
            done.append(None)
        except BaseException as e:  # noqa: BLE001
            done.append(e)

    with connect("ns_release", db) as c, c.transaction():  # outer tx keeps approve uncommitted
        approve(c, t, b, 0, digest, "r1", a)
        th = threading.Thread(target=promoter)
        th.start()
        wait_for_lock(world, before)
        assert done == [], "promote did not wait for the open approve"
    th.join(10)
    assert done == [None]
    assert world.row("SELECT a.model_id FROM decision d JOIN assessment a ON a.id = d.assessment_id"
                     " WHERE d.batch_id=%s", b) == (m1,)
    assert world.row("SELECT champion_id FROM model_pointer WHERE tenant_id=%s", t) == (m2,)


def test_open_promote_blocks_approve_and_approve_is_then_refused(db: str, world: World) -> None:
    t, b, _m1, digest, a, m2 = setup(world)
    before = waiting(world)
    out: list[BaseException | int] = []

    def approver() -> None:
        try:
            with connect("ns_release", db) as c:
                out.append(approve(c, t, b, 0, digest, "r1", a))
        except BaseException as e:  # noqa: BLE001
            out.append(e)

    with connect("ns_release", db) as c, c.transaction():
        promote(c, t, m2, 1)
        th = threading.Thread(target=approver)
        th.start()
        wait_for_lock(world, before)
        assert out == [], "approve did not wait for the open promotion"
    th.join(10)
    assert len(out) == 1 and isinstance(out[0], Refused), out
    assert world.row("SELECT count(*) FROM decision WHERE batch_id=%s", b) == (0,)
    assert world.row("SELECT count(*) FROM outbox WHERE batch_id=%s", b) == (0,)


def test_many_rounds_every_committed_decision_names_a_model_that_was_champion(
        db: str, world: World) -> None:
    for _ in range(30):
        t, b, m1, digest, a, m2 = setup(world)
        barrier = threading.Barrier(2)
        out: dict[str, BaseException | int | None] = {}

        def do_approve() -> None:
            with connect("ns_release", db) as c:
                barrier.wait()
                try:
                    out["a"] = approve(c, t, b, 0, digest, "r1", a)
                except Refused as e:
                    out["a"] = e

        def do_promote() -> None:
            with connect("ns_release", db) as c:
                barrier.wait()
                promote(c, t, m2, 1)

        ths = [threading.Thread(target=f) for f in (do_approve, do_promote)]
        [th.start() for th in ths]
        [th.join(20) for th in ths]
        champion = world.row("SELECT champion_id FROM model_pointer WHERE tenant_id=%s", t)
        assert champion == (m2,)  # the promotion always lands
        rows = world.admin.execute(
            "SELECT a.model_id FROM decision d JOIN assessment a ON a.id = d.assessment_id"
            " WHERE d.batch_id=%s", (b,)).fetchall()
        if isinstance(out["a"], Refused):
            assert rows == []
        else:
            assert rows == [(m1,)]  # approved while m1 was still champion (it committed first)
