"""E12: one model and one pointer per (tenant, domain). A model of one domain never serves another."""
import hashlib
import uuid
from typing import Any

import psycopg
import pytest

from conftest import World, connect
from nullshift.control.release import Refused, approve, tenant_tx


def two_domains(world: World) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    t = world.tenant()
    return t, world.domain(t), world.domain(t)


def model(world: World, t: uuid.UUID, d: uuid.UUID, state: str = "candidate") -> uuid.UUID:
    m = uuid.uuid4()
    world.admin.execute(
        "INSERT INTO model_artifact (tenant_id, domain_id, id, digest, feature_version, policy_version,"
        " proposer, state) VALUES (%s,%s,%s,%s,'f1','p1','trainer',%s)",
        (t, d, m, hashlib.sha256(m.bytes).hexdigest(), state))
    return m


def champion(world: World, t: uuid.UUID, d: uuid.UUID) -> uuid.UUID:
    m = model(world, t, d, "champion")
    world.admin.execute("INSERT INTO model_pointer (tenant_id, domain_id, champion_id, generation)"
                        " VALUES (%s,%s,%s,1)", (t, d, m))
    world.admin.execute("INSERT INTO model_event (tenant_id, kind, model_id, generation, actor)"
                        " VALUES (%s,'bootstrap',%s,1,'fixture')", (t, m))
    return m


def call(c: psycopg.Connection[Any], t: uuid.UUID, sql: str, *args: Any) -> Any:
    with tenant_tx(c, t) as cur:
        cur.execute(sql, args)
        return cur.fetchone()


def test_a_tenant_with_two_domains_must_name_the_domain(db: str, world: World) -> None:
    t, a, _b = two_domains(world)
    with connect("ns_training", db) as c:
        with pytest.raises(psycopg.Error, match="name the domain"):
            call(c, t, "SELECT ns_model_register(%s, 'f1', 'p1', 'trainer')", "a" * 64)
        assert call(c, t, "SELECT ns_model_register(%s, 'f1', 'p1', 'trainer', %s) AS m", "a" * 64, a)
    assert world.row("SELECT domain_id FROM model_artifact WHERE tenant_id=%s", t) == (a,)


def test_a_one_domain_tenant_may_leave_the_domain_out(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    with connect("ns_training", db) as c:
        call(c, t, "SELECT ns_model_register(%s, 'f1', 'p1', 'trainer')", "b" * 64)
    assert world.row("SELECT domain_id FROM model_artifact WHERE tenant_id=%s", t) == (d,)


def test_each_domain_has_its_own_champion_and_generation(db: str, world: World) -> None:
    t, a, b = two_domains(world)
    ma, mb = champion(world, t, a), champion(world, t, b)
    a2 = model(world, t, a, "shadow_passed")
    with connect("ns_release", db) as c:
        assert call(c, t, "SELECT ns_model_promote(%s, 1, 'mia') AS g", a2)["g"] == 2
        with pytest.raises(psycopg.Error, match="stale"):
            call(c, t, "SELECT ns_model_promote(%s, 2, 'mia')", model(world, t, b, "shadow_passed"))
        call(c, t, "SELECT ns_model_freeze(true, 'mia', %s)", b)
    rows = dict(world.admin.execute("SELECT domain_id, champion_id FROM model_pointer WHERE tenant_id=%s",
                                    (t,)).fetchall())
    assert rows == {a: a2, b: mb} and ma != a2
    frozen = dict(world.admin.execute("SELECT domain_id, frozen FROM model_pointer WHERE tenant_id=%s",
                                      (t,)).fetchall())
    assert frozen == {a: False, b: True}


def test_a_pointer_cannot_name_a_model_of_another_domain(db: str, world: World) -> None:
    t, a, b = two_domains(world)
    foreign = model(world, t, b, "champion")
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        world.admin.execute("INSERT INTO model_pointer (tenant_id, domain_id, champion_id, generation)"
                            " VALUES (%s,%s,%s,1)", (t, a, foreign))


def test_a_batch_is_assessed_only_by_the_champion_of_its_own_domain(db: str, world: World) -> None:
    t, a, b = two_domains(world)
    ma, mb = champion(world, t, a), champion(world, t, b)
    batch, digest = world.batch(t, b)
    with connect("ns_assessment", db) as c:
        with pytest.raises(psycopg.Error, match="not the champion"):
            call(c, t, "SELECT ns_assessment_add(%s, 0, %s, %s, '{}'::jsonb)", batch, digest, ma)
        assert call(c, t, "SELECT ns_assessment_add(%s, 0, %s, %s, '{}'::jsonb) AS i", batch, digest, mb)


def test_a_promotion_in_one_domain_leaves_the_other_domains_assessment_current(db: str, world: World) -> None:
    t, a, b = two_domains(world)
    champion(world, t, a)
    mb = champion(world, t, b)
    ba, da = world.batch(t, a)
    bb, db_ = world.batch(t, b)
    with connect("ns_assessment", db) as c:
        ma = world.row("SELECT champion_id FROM model_pointer WHERE tenant_id=%s AND domain_id=%s", t, a)[0]  # type: ignore[index]
        ia = call(c, t, "SELECT ns_assessment_add(%s, 0, %s, %s, '{}'::jsonb) AS i", ba, da, ma)["i"]
        ib = call(c, t, "SELECT ns_assessment_add(%s, 0, %s, %s, '{}'::jsonb) AS i", bb, db_, mb)["i"]
    with connect("ns_release", db) as c:
        call(c, t, "SELECT ns_model_promote(%s, 1, 'mia')", model(world, t, a, "shadow_passed"))
        cur = "SELECT ns_assessment_current(%s, %s, 0, %s) AS ok"
        assert call(c, t, cur, ia, ba, da)["ok"] is False
        assert call(c, t, cur, ib, bb, db_)["ok"] is True


def test_the_decision_binds_the_champion_of_the_batch_domain(db: str, world: World) -> None:
    t, a, b = two_domains(world)
    ma = champion(world, t, a)
    champion(world, t, b)
    batch, digest = world.batch(t, b)
    # An assessment that names the champion of domain A for a batch of domain B (written as admin).
    row = world.row(
        "INSERT INTO assessment (tenant_id, batch_id, batch_version, candidate_digest, model_id,"
        " feature_version, policy_version, evidence, evidence_digest)"
        " SELECT %s,%s,0,%s,id,feature_version,policy_version,'{}'::jsonb,%s FROM model_artifact"
        " WHERE id=%s RETURNING id", t, batch, digest, "0" * 64, ma)
    assert row
    with connect("ns_release", db) as c, pytest.raises(Refused, match="champion"):
        approve(c, t, batch, 0, digest, "r1", row[0])
    assert world.row("SELECT count(*) FROM decision WHERE batch_id=%s", batch) == (0,)
