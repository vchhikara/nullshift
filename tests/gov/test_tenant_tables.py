"""C3: every tenant table is protected by row security that forces a tenant to be set.

With no tenant set (`app.tenant` empty), every service login reads 0 rows and its writes are refused,
for every table in the schema, with rows present for other tenants. The test finds the tables from the
catalog, so a new table without a policy fails here.
"""
import uuid

import psycopg
import pytest

from conftest import World, connect
from nullshift.control.release import approve, tenant_tx

LOGINS = ["ns_ingestion", "ns_assessment", "ns_release", "ns_reconciler", "ns_training"]


def tables(w: World) -> tuple[list[str], list[str]]:
    """(tables with row security, tables with a tenant_id column), public schema, ordinary tables."""
    rls = [r[0] for r in w.admin.execute(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') AND c.relrowsecurity AND c.relforcerowsecurity"
        " ORDER BY 1").fetchall()]
    with_tenant = [r[0] for r in w.admin.execute(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'tenant_id' AND NOT a.attisdropped"
        " WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') ORDER BY 1").fetchall()]
    return rls, with_tenant


def seed(db: str, w: World) -> uuid.UUID:
    """Rows in as many tables as the fixtures reach: batch, manifest, model, assessment, decision, outbox, label."""
    t = w.tenant()
    d = w.domain(t)
    b, digest = w.batch(t, d)
    a = w.assessment(t, b, digest)
    w.admin.execute("INSERT INTO training_policy (tenant_id, label_delay) VALUES (%s, '0 seconds')", (t,))
    with connect("ns_release", db) as c:
        approve(c, t, b, 0, digest, "alan", a, "sub-2")
        with tenant_tx(c, t) as cur:
            cur.execute("SELECT ns_label_add(%s, 'verified_clean', 'human_check', 'bob', 'sub-3')", (b,))
    return t


def test_every_table_with_a_tenant_column_has_forced_row_security(db: str, world: World) -> None:
    rls, with_tenant = tables(world)
    assert set(with_tenant) <= set(rls), sorted(set(with_tenant) - set(rls))
    assert "tenant" in rls and len(rls) >= 15
    for name in rls:  # a permissive policy exists and every permissive one reads the tenant setting
        # (restrictive policies only narrow further, they cannot open a table)
        quals = [r[0] for r in world.admin.execute(
            "SELECT coalesce(qual, '') || coalesce(with_check, '') FROM pg_policies"
            " WHERE schemaname = 'public' AND tablename = %s AND permissive = 'PERMISSIVE'", (name,)).fetchall()]
        assert quals and all("app.tenant" in q for q in quals), name


def refused(c: psycopg.Connection, sql: str, *args: object) -> bool:
    try:
        n = c.execute(sql, args).rowcount
    except psycopg.Error:
        c.rollback()
        return True
    c.rollback()
    return n == 0


@pytest.mark.parametrize("login", LOGINS)
def test_with_no_tenant_set_reads_give_zero_rows_and_writes_are_refused(db: str, world: World, login: str) -> None:
    seed(db, world)
    rls, _ = tables(world)
    seeded = [n for n in rls if world.admin.execute(f'SELECT 1 FROM "{n}" LIMIT 1').fetchone()]
    assert len(seeded) >= 12, seeded
    readable = writable = 0
    before = {n: world.row(f'SELECT count(*) FROM "{n}"') for n in rls}
    with connect(login, db) as c:
        assert c.execute("SELECT current_setting('app.tenant', true)").fetchone()[0] in (None, "")
        for name in rls:
            def can(priv: str) -> bool:
                return bool(c.execute("SELECT has_table_privilege(%s, %s)", (name, priv)).fetchone()[0])  # type: ignore[index]
            if can("SELECT"):
                readable += 1
                assert c.execute(f'SELECT count(*) FROM "{name}"').fetchone() == (0,), (login, name)
            row = world.admin.execute(f'SELECT to_jsonb(t) FROM "{name}" t LIMIT 1').fetchone()
            if row is None:
                continue
            if can("INSERT"):
                writable += 1
                assert refused(c, f'INSERT INTO "{name}" OVERRIDING SYSTEM VALUE'
                                  f' SELECT * FROM jsonb_populate_record(NULL::"{name}", %s::jsonb)',
                               psycopg.types.json.Jsonb(row[0])), (login, name, "insert")
            if can("UPDATE"):
                assert refused(c, f'UPDATE "{name}" SET tenant_id = tenant_id') if name != "tenant" \
                    else refused(c, 'UPDATE "tenant" SET name = name'), (login, name, "update")
            if can("DELETE"):
                assert refused(c, f'DELETE FROM "{name}"'), (login, name, "delete")
    assert readable >= 1
    assert before == {n: world.row(f'SELECT count(*) FROM "{n}"') for n in rls}, "a write got through"
