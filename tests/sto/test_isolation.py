"""STO-03, STO-05, SEC-02 (database part), SEC-06: real PostgreSQL role, RLS and trigger tests."""
import uuid

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from conftest import World, connect, dsn
from nullshift.control.release import tenant_tx

RUNTIME = ["ns_ingestion", "ns_assessment", "ns_release", "ns_publisher", "ns_reconciler", "ns_gateway"]


def test_no_tenant_context_sees_nothing(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    world.batch(t, d)
    for role in [*RUNTIME, "ns_owner"]:
        with connect(role, db) as c:
            for table in ["tenant", "identity_domain"]:
                try:
                    n = c.execute(f"SELECT count(*) FROM {table}").fetchone()
                except psycopg.errors.InsufficientPrivilege:
                    c.rollback()
                    continue  # no grant at all is also closed
                assert n == (0,), (role, table)
            c.rollback()


def test_tenant_sees_only_own_rows(db: str, world: World) -> None:
    ta, tb = world.tenant(), world.tenant()
    da, db_ = world.domain(ta), world.domain(tb)
    ba, _ = world.batch(ta, da)
    world.batch(tb, db_)
    with connect("ns_release", db) as c, tenant_tx(c, ta) as cur:
        cur.execute("SELECT id, tenant_id FROM batch")
        rows = cur.fetchall()
    assert [r["id"] for r in rows] == [ba] and rows[0]["tenant_id"] == ta


def test_pooled_connection_does_not_leak_tenant(db: str, world: World) -> None:
    ta, tb = world.tenant(), world.tenant()
    da, db_ = world.domain(ta), world.domain(tb)
    world.batch(ta, da)
    world.batch(tb, db_)
    with ConnectionPool(dsn("ns_release", db), min_size=1, max_size=1) as pool:
        with pool.connection() as c, tenant_tx(c, ta) as cur:
            cur.execute("SELECT count(*) AS n FROM batch")
            assert cur.fetchone() == {"n": 1}
        with pool.connection() as c:  # same physical connection, no tenant set
            assert c.execute("SELECT count(*) FROM batch").fetchone() == (0,)
        with pool.connection() as c, tenant_tx(c, tb) as cur:
            cur.execute("SELECT domain_id FROM batch")
            assert [r["domain_id"] for r in cur.fetchall()] == [db_]


def test_cross_tenant_foreign_key_denied(db: str, world: World) -> None:
    ta, tb = world.tenant(), world.tenant()
    db_ = world.domain(tb)
    with connect("ns_ingestion", db) as c, pytest.raises(psycopg.errors.ForeignKeyViolation):
        with tenant_tx(c, ta) as cur:
            cur.execute(
                "INSERT INTO batch (tenant_id, id, domain_id, base_generation,"
                " candidate_digest, state) VALUES (%s, %s, %s, 0, %s, 'receiving')",
                (ta, uuid.uuid4(), db_, "0" * 64))


def test_row_for_another_tenant_denied_by_policy(db: str, world: World) -> None:
    ta, tb = world.tenant(), world.tenant()
    db_ = world.domain(tb)
    with connect("ns_ingestion", db) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        with tenant_tx(c, ta) as cur:
            cur.execute(
                "INSERT INTO batch (tenant_id, id, domain_id, base_generation,"
                " candidate_digest, state) VALUES (%s, %s, %s, 0, %s, 'receiving')",
                (tb, uuid.uuid4(), db_, "0" * 64))


def test_no_runtime_role_owns_tables_or_bypasses_rls(db: str, world: World) -> None:
    bypass = {r[0] for r in world.admin.execute(
        "SELECT rolname FROM pg_roles WHERE rolname LIKE 'ns\\_%' AND (rolbypassrls OR rolsuper)"
    ).fetchall()}
    assert bypass == {"ns_backup"}
    owners = {r[0] for r in world.admin.execute(
        "SELECT DISTINCT tableowner FROM pg_tables WHERE schemaname = 'public'").fetchall()}
    assert owners == {"ns_owner"}


def test_owner_is_subject_to_rls(db: str, world: World) -> None:
    """FORCE ROW LEVEL SECURITY: the table owner sees nothing without a tenant."""
    t = world.tenant()
    world.domain(t)
    with connect("ns_owner", db) as c:
        assert c.execute("SELECT count(*) FROM identity_domain").fetchone() == (0,)


@pytest.mark.parametrize("role", RUNTIME + ["ns_owner"])
@pytest.mark.parametrize("table", ["decision", "audit_log"])
def test_append_only_for_every_role(db: str, world: World, role: str, table: str) -> None:
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d)
    world.admin.execute(
        "INSERT INTO audit_log (tenant_id, actor, event) VALUES (%s, 'a', 'e')", (t,))
    a = world.assessment(t, b, digest)
    with world.admin.transaction():
        world.admin.execute("SELECT set_config('app.tenant', %s, true)", (str(t),))
        world.admin.execute(
            "INSERT INTO decision (tenant_id, batch_id, verdict, reviewer, batch_version,"
            " candidate_digest, assessment_id) VALUES (%s, %s, 'approve', 'r', 0, %s, %s)",
            (t, b, digest, a))
    for sql in (f"UPDATE {table} SET tenant_id = tenant_id", f"DELETE FROM {table}"):
        with connect(role, db) as c, pytest.raises(
                (psycopg.errors.InsufficientPrivilege, psycopg.errors.RaiseException)):
            with tenant_tx(c, t) as cur:
                cur.execute(sql)  # type: ignore[call-overload]


def test_publisher_cannot_read_candidate_batches(db: str, world: World) -> None:
    t = world.tenant()
    with connect("ns_publisher", db) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        with tenant_tx(c, t) as cur:
            cur.execute("SELECT * FROM batch")


def test_ingestion_cannot_create_or_change_released_batches(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    b, _ = world.batch(t, d, state="held")
    with connect("ns_ingestion", db) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        with tenant_tx(c, t) as cur:  # insert in a later state: restrictive policy
            cur.execute(
                "INSERT INTO batch (tenant_id, id, domain_id, base_generation,"
                " candidate_digest, state) VALUES (%s, %s, %s, 0, %s, 'approved')",
                (t, uuid.uuid4(), d, "1" * 64))
    # Since migration 0002 ingestion and assessment may update batches, but only along their own
    # edge. A held batch is invisible to their UPDATE, so nothing changes (ADR-0010).
    # `version + 1` keeps the version guard quiet, so only the row policy can stop the update.
    for role in ("ns_ingestion", "ns_assessment"):
        with connect(role, db) as c, tenant_tx(c, t) as cur:
            cur.execute("UPDATE batch SET state = 'approved', version = version + 1"
                        " WHERE id = %s", (b,))
            assert cur.rowcount == 0
    receiving, _ = world.batch(t, d, state="receiving")
    for role, target in (("ns_ingestion", "held"), ("ns_assessment", "held")):
        with connect(role, db) as c, tenant_tx(c, t) as cur:
            if role == "ns_assessment":  # receiving is outside assessment's reach
                cur.execute("UPDATE batch SET state = 'sealed', version = version + 1"
                            " WHERE id = %s", (receiving,))
                assert cur.rowcount == 0
            else:  # ingestion may only seal, never skip to a later state
                with pytest.raises((psycopg.errors.InsufficientPrivilege,
                                    psycopg.errors.RaiseException)):
                    cur.execute("UPDATE batch SET state = %s, version = version + 1"
                                " WHERE id = %s", (target, receiving))
    assert world.row("SELECT state FROM batch WHERE id = %s", receiving) == ("receiving",)
    assert world.row("SELECT state, version FROM batch WHERE id = %s", b) == ("held", 0)
    sealed, _ = world.batch(t, d, state="sealed")
    with connect("ns_ingestion", db) as c, tenant_tx(c, t) as cur:  # sealed is out of its reach
        cur.execute("UPDATE batch SET state = 'assessing', version = 1 WHERE id = %s", (sealed,))
        assert cur.rowcount == 0
    denied = (psycopg.errors.InsufficientPrivilege, psycopg.errors.RaiseException)
    with connect("ns_assessment", db) as c, pytest.raises(denied):  # trigger or policy refuses
        with tenant_tx(c, t) as cur:  # assessment may not approve, even from sealed
            cur.execute("UPDATE batch SET state = 'approved', version = 1 WHERE id = %s", (sealed,))


def test_release_role_cannot_change_digest_or_skip_states(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    b, _ = world.batch(t, d, state="held")
    with connect("ns_release", db) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        with tenant_tx(c, t) as cur:
            cur.execute("UPDATE batch SET candidate_digest = %s WHERE id = %s", ("2" * 64, b))
    with connect("ns_release", db) as c, pytest.raises(psycopg.errors.RaiseException):
        with tenant_tx(c, t) as cur:  # held -> publishing is not a legal transition
            cur.execute(
                "UPDATE batch SET state = 'publishing', version = version + 1 WHERE id = %s",
                (b,))
    with connect("ns_release", db) as c, pytest.raises(psycopg.errors.RaiseException):
        with tenant_tx(c, t) as cur:  # version must move by one
            cur.execute(
                "UPDATE batch SET state = 'approved', version = version + 5 WHERE id = %s",
                (b,))
    with connect("ns_release", db) as c, pytest.raises(psycopg.errors.RaiseException):
        with tenant_tx(c, t) as cur:  # approved generation moves by one at most
            cur.execute("UPDATE identity_domain SET approved_generation = 5 WHERE id = %s", (d,))


def test_database_allows_one_release_per_generation(db: str, world: World) -> None:
    """Defense in depth: even wrong application code cannot release two batches per generation."""
    t = world.tenant()
    d = world.domain(t)
    (b1, g1), (b2, g2) = world.batch(t, d), world.batch(t, d)
    sql = ("INSERT INTO outbox (tenant_id, batch_id, domain_id, candidate_digest,"
           " release_generation) VALUES (%s, %s, %s, %s, 1)")
    with connect("ns_release", db) as c:
        with tenant_tx(c, t) as cur:
            cur.execute(sql, (t, b1, d, g1))  # type: ignore[call-overload]
        with pytest.raises(psycopg.errors.UniqueViolation), tenant_tx(c, t) as cur:
            cur.execute(sql, (t, b2, d, g2))  # type: ignore[call-overload]
