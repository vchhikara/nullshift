"""SEC-02, STO-05, GOV-03: the exact rights of every runtime login, and row security on every table.

Part 1 compares the rights found in the catalog with a reviewed list (`privileges.golden.txt`).
Any new grant must be added to that file in the same change. A reviewer then sees it.
Part 2 checks every table with a direct SQL query as every login that may read it:
no tenant set shows nothing, and tenant A never shows a row of tenant B.
Regenerate the list with: `uv run python tests/gov/test_privileges.py` (prints to stdout).
"""
import os
import sys
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from conftest import World, connect, dsn

GOLDEN = Path(__file__).with_name("privileges.golden.txt")
RUNTIME = ["ns_assessment", "ns_backup", "ns_gateway", "ns_ingestion", "ns_publisher", "ns_reconciler",
           "ns_release", "ns_training"]
PRIVS = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")

TABLES_SQL = ("SELECT c.relname, c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
              "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'v') ORDER BY 1")


def snapshot(admin: psycopg.Connection[Any]) -> list[str]:
    """One line per (login, table or function): the rights, with column lists for column grants."""
    out: list[str] = []
    for role in RUNTIME:
        for rel, _kind in admin.execute(TABLES_SQL).fetchall():
            whole = [p for p in PRIVS if admin.execute(
                "SELECT has_table_privilege(%s, %s::regclass, %s)", (role, f"public.{rel}", p)).fetchone()[0]]  # type: ignore[index]
            cols = admin.execute(
                "SELECT privilege_type, string_agg(column_name, ',' ORDER BY column_name) "
                "FROM information_schema.column_privileges WHERE grantee = %s AND table_schema = 'public' "
                "AND table_name = %s AND privilege_type IN ('INSERT', 'UPDATE', 'SELECT') GROUP BY 1 ORDER BY 1",
                (role, rel)).fetchall()
            col_part = []
            for p, names in cols:
                if p in whole:
                    continue  # the whole table is granted: the column list adds nothing
                col_part.append(f"{p}({names})")
            if whole or col_part:
                out.append(f"table {role} {rel}: {','.join(whole)}{' ' if whole and col_part else ''}{' '.join(col_part)}")
        funcs = admin.execute(
            "SELECT p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')' FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public' "
            "AND has_function_privilege(%s, p.oid, 'EXECUTE') AND p.proowner = "
            "(SELECT oid FROM pg_roles WHERE rolname = 'ns_owner') ORDER BY 1", (role,)).fetchall()
        out += [f"function {role} {f[0]}" for f in funcs]
    return out


def test_every_login_has_exactly_the_reviewed_rights(db: str) -> None:
    with psycopg.connect(dsn("nsadmin", db), autocommit=True) as admin:
        found = snapshot(admin)
    want = GOLDEN.read_text().splitlines()
    assert found == want, "rights changed. Review the difference and update privileges.golden.txt:\n" + "\n".join(
        [f"+ {x}" for x in found if x not in want] + [f"- {x}" for x in want if x not in found])


def test_no_runtime_login_is_privileged_and_none_owns_a_table(db: str) -> None:
    with psycopg.connect(dsn("nsadmin", db), autocommit=True) as admin:
        for role in RUNTIME:
            r = admin.execute("SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls "
                              "FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
            assert r is not None
            want = (False, False, False, False, role == "ns_backup")  # only the backup login bypasses row security
            assert tuple(r) == want, role
            owned = admin.execute("SELECT count(*) FROM pg_class c WHERE pg_get_userbyid(c.relowner) = %s", (role,)).fetchone()
            assert owned == (0,), role


def test_every_table_forces_row_security_with_a_policy_and_a_tenant_column(db: str) -> None:
    with psycopg.connect(dsn("nsadmin", db), autocommit=True) as admin:
        rows = admin.execute(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, "
            "(SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid), "
            "EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attname = 'tenant_id' AND NOT a.attisdropped) "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind = 'r' ORDER BY 1").fetchall()
    assert len(rows) >= 20
    for name, rls, force, pol, has_tenant in rows:
        if name == "alembic_version":  # holds only the migration number. No runtime login but backup may read it
            continue
        assert rls and force and pol >= 1, name
        assert has_tenant or name == "tenant", name  # `tenant` is keyed by `id`


@pytest.fixture
def two_tenants(db: str, world: World) -> tuple[uuid.UUID, uuid.UUID]:
    a, b = world.tenant(), world.tenant()
    for t in (a, b):
        d = world.domain(t)
        batch, digest = world.batch(t, d)
        world.assessment(t, batch, digest)
        world.admin.execute("INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s, 'x', 'e', '{}')", (t,))
    return a, b


def readable_tables(admin: psycopg.Connection[Any], role: str) -> list[str]:
    return [rel for rel, kind in admin.execute(TABLES_SQL).fetchall()
            if rel != "alembic_version" and admin.execute(
                "SELECT has_table_privilege(%s, %s::regclass, 'SELECT')", (role, f"public.{rel}")).fetchone()[0]]  # type: ignore[index]


@pytest.mark.parametrize("role", [r for r in RUNTIME if r != "ns_backup"])
def test_without_a_tenant_every_readable_table_is_empty_and_with_a_tenant_only_that_tenant(
        db: str, world: World, two_tenants: tuple[uuid.UUID, uuid.UUID], role: str) -> None:
    a, b = two_tenants
    tables = readable_tables(world.admin, role)
    assert tables, role
    with connect(role, db) as c:
        for t in tables:
            if t == "tenant":
                col = "id"
            else:
                col = "tenant_id"
            # no tenant context: nothing, or a clean refusal. Never a row.
            try:
                n = c.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0]  # type: ignore[index]
            except psycopg.Error:
                c.rollback()
                n = 0
            assert n == 0, (role, t, "rows without a tenant")
            c.rollback()
            with c.transaction():
                c.execute("SELECT set_config('app.tenant', %s, true)", (str(a),))
                other = c.execute(f'SELECT count(*) FROM "{t}" WHERE "{col}" <> %s', (a,)).fetchone()[0]  # type: ignore[index]
                assert other == 0, (role, t, "sees another tenant")
            with c.transaction():
                c.execute("SELECT set_config('app.tenant', %s, true)", (str(b),))
                other = c.execute(f'SELECT count(*) FROM "{t}" WHERE "{col}" <> %s', (b,)).fetchone()[0]  # type: ignore[index]
                assert other == 0, (role, t, "sees another tenant")


def test_a_view_cannot_widen_what_a_login_sees(db: str, world: World, two_tenants: tuple[uuid.UUID, uuid.UUID]) -> None:
    a, _ = two_tenants
    with connect("ns_training", db) as c:
        assert c.execute("SELECT count(*) FROM training_eligible").fetchone() == (0,)
        with c.transaction():
            c.execute("SELECT set_config('app.tenant', %s, true)", (str(a),))
            assert c.execute("SELECT count(*) FROM training_eligible WHERE tenant_id <> %s", (a,)).fetchone() == (0,)


def test_a_login_cannot_read_a_table_it_has_no_right_to(db: str, world: World) -> None:
    for role in RUNTIME:
        if role == "ns_backup":
            continue
        with connect(role, db) as c:
            for rel in ("alembic_version",):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    c.execute(f'SELECT 1 FROM "{rel}"')
                c.rollback()


if __name__ == "__main__":  # print the current rights, to review and save as the golden file
    name = "ns_snap_" + uuid.uuid4().hex[:8]
    from alembic import command
    from alembic.config import Config
    root = Path(__file__).resolve().parents[2]
    with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as adm:
        adm.execute(f'CREATE DATABASE "{name}" OWNER ns_owner')
    try:
        pw = (root / "var/secrets/ns_owner").read_text().strip()
        os.environ["NS_DB_URL"] = f"postgresql+psycopg://ns_owner:{pw}@127.0.0.1:54329/{name}"
        command.upgrade(Config(str(root / "alembic.ini")), "head")
        with psycopg.connect(dsn("nsadmin", name), autocommit=True) as a:
            print("\n".join(snapshot(a)))
    finally:
        with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as adm:
            adm.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
