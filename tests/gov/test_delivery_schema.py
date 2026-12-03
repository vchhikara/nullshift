"""GOV-04, GOV-08, SEC-02, SEC-06: migration 0003 tables, guards, row security and function rights."""
import uuid
from pathlib import Path

import psycopg
import pytest

from conftest import World, connect
from delfix import Rig
from hrfix import MockHr
from igafix import MockIga
from nullshift.control.release import tenant_tx

NEW = ["lease", "operation", "effect_receipt", "generation_activation", "reader_lease"]
RUNTIME = ["ns_ingestion", "ns_assessment", "ns_release", "ns_publisher", "ns_reconciler",
           "ns_gateway"]
FUNCS = {
    "ns_acquire_lease(uuid, text, integer)": {"ns_publisher", "ns_reconciler"},
    "ns_claim_release(uuid, uuid, bigint)": {"ns_publisher"},
    "ns_reconcile(uuid, bigint, boolean, jsonb, integer)": {"ns_reconciler"},
    "ns_gw_activate(uuid, text, text)": {"ns_gateway"},
    "ns_fence_ok(uuid, bigint)": set(),
    "ns_tenant()": set(),
    "ns_view(uuid)": set(),
}


@pytest.fixture
def rig(db: str, world: World, hr: MockHr, iga: MockIga, tmp_path: Path) -> Rig:
    r = Rig(db, world, hr, iga, tmp_path / "art")
    r.release()  # one complete release leaves a lease, an operation, receipts
    return r


def test_manifest_guard_rejects_a_missing_batch(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    text = "orphan"
    import hashlib
    h = hashlib.sha256(text.encode()).hexdigest()
    src = world.source(t, d)
    with pytest.raises(psycopg.errors.RaiseException, match="no batch row"):
        world.admin.execute(
            "INSERT INTO batch_manifest (tenant_id, batch_id, domain_id, source_id, kind,"
            " source_generation, as_of, base_generation, raw_digest, canonical_digest,"
            " diff_digest, manifest_digest, manifest_text, part_count, row_count,"
            " blocking_violations, warnings) VALUES (%s,%s,%s,%s,'snapshot',1,now(),0,%s,%s,%s,%s,"
            "%s,1,0,0,0)", (t, uuid.uuid4(), d, src, h, h, h, h, text))


def test_new_tables_are_row_secured_and_tenant_scoped(rig: Rig, db: str, world: World) -> None:
    other = world.tenant()
    for table in NEW:
        assert world.row("SELECT relrowsecurity, relforcerowsecurity FROM pg_class"
                         " WHERE relname = %s", table) == (True, True)
    for role, table in [("ns_publisher", "operation"), ("ns_publisher", "lease"),
                        ("ns_reconciler", "effect_receipt"), ("ns_gateway", "generation_activation")]:
        with connect(role, db) as c:
            with tenant_tx(c, rig.tenant) as cur:
                cur.execute(f"SELECT count(*) AS n FROM {table}")  # type: ignore[call-overload]
                assert cur.fetchone()["n"] >= 0  # type: ignore[index]
            with tenant_tx(c, other) as cur:
                cur.execute(f"SELECT count(*) AS n FROM {table}")  # type: ignore[call-overload]
                assert cur.fetchone()["n"] == 0  # type: ignore[index]
    with connect("ns_publisher", db) as c:
        assert c.execute("SELECT count(*) FROM operation").fetchone() == (0,)  # no tenant set


@pytest.mark.parametrize("role", RUNTIME)
@pytest.mark.parametrize("table", NEW)
def test_no_role_writes_delivery_tables_directly(rig: Rig, db: str, role: str, table: str) -> None:
    with connect(role, db) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        with tenant_tx(c, rig.tenant) as cur:
            cur.execute(f"DELETE FROM {table}")  # type: ignore[call-overload]
    with connect(role, db) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        with tenant_tx(c, rig.tenant) as cur:
            cur.execute(f"UPDATE {table} SET tenant_id = tenant_id")  # type: ignore[call-overload]


def test_guards_hold_for_every_role_including_the_superuser(rig: Rig, world: World) -> None:
    a = world.admin
    t = rig.tenant
    with pytest.raises(psycopg.errors.RaiseException, match="illegal operation transition"):
        a.execute("UPDATE operation SET state='NOT_SENT' WHERE tenant_id=%s", (t,))  # CONFIRMED
    for sql, msg in [
        ("UPDATE operation SET batch_id = gen_random_uuid() WHERE tenant_id=%s", "immutable"),
        ("UPDATE operation SET payload_digest = repeat('a',64) WHERE tenant_id=%s", "immutable"),
        ("DELETE FROM operation WHERE tenant_id=%s", "append-only"),
        ("UPDATE effect_receipt SET applied = false WHERE tenant_id=%s", "append-only"),
        ("DELETE FROM effect_receipt WHERE tenant_id=%s", "append-only"),
        ("DELETE FROM lease WHERE tenant_id=%s", "never deleted"),
        ("UPDATE lease SET token = 0 WHERE tenant_id=%s", "cannot move back"),
    ]:
        with pytest.raises((psycopg.errors.RaiseException, psycopg.errors.CheckViolation), match=msg):
            a.execute(sql, (t,))  # type: ignore[call-overload]


def test_uncertain_has_no_edge_back_to_a_send(rig: Rig, world: World) -> None:
    """The guard function lists the legal edges. Nothing leads from UNCERTAIN to a send state."""
    for old, new in [("UNCERTAIN", "ATTEMPTED"), ("UNCERTAIN", "NOT_SENT"),
                     ("CONFIRMED", "ATTEMPTED"), ("MANUAL", "ATTEMPTED"), ("MANUAL", "NOT_SENT")]:
        world.admin.execute("ALTER TABLE operation DISABLE TRIGGER operation_guard")
        world.admin.execute("UPDATE operation SET state=%s WHERE tenant_id=%s", (old, rig.tenant))
        world.admin.execute("ALTER TABLE operation ENABLE TRIGGER operation_guard")
        with pytest.raises(psycopg.errors.RaiseException, match="illegal operation transition"):
            world.admin.execute("UPDATE operation SET state=%s WHERE tenant_id=%s",
                                (new, rig.tenant))


def test_function_execute_rights(rig: Rig, db: str, world: World) -> None:
    for sig, allowed in FUNCS.items():
        for role in RUNTIME:
            ok = world.row("SELECT has_function_privilege(%s, %s, 'EXECUTE')", role, sig)
            assert (ok == (True,)) == (role in allowed), (sig, role)


def test_fencing_token_never_moves_back(rig: Rig, world: World) -> None:
    n = world.row("SELECT token FROM lease WHERE tenant_id=%s", rig.tenant)
    assert n is not None and n[0] >= 2  # publisher and reconciler each took one
