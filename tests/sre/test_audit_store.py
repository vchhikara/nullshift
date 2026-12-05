"""G5: the independent audit store. Its own process, own database, own login (`ns_audit`).

Real PostgreSQL. The service runs as a separate process. The login can only insert and select, and the chain
check finds a removed line, a changed line and a cut tail."""
import os
import secrets
import socket
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest

from conftest import PORT, ROOT, World, connect, dsn
from nullshift.obs.auditchain import GENESIS
from nullshift.obs.auditstore import Store, check, ship

sys.path.insert(0, str(ROOT / "services" / "audit_store"))
from app import init_db


@dataclass
class Audit:
    name: str
    store: Store
    password: str

    def login(self) -> psycopg.Connection[Any]:
        return psycopg.connect(host="127.0.0.1", port=PORT, dbname=self.name, user="ns_audit", password=self.password)

    def admin(self) -> psycopg.Connection[Any]:
        return psycopg.connect(dsn("nsadmin", self.name), autocommit=True)


@pytest.fixture
def audit(tmp_path: Path) -> Iterator[Audit]:
    name, pw, token = "ns_au_" + uuid.uuid4().hex[:10], secrets.token_hex(16), secrets.token_hex(16)
    init_db(dsn("nsadmin", "postgres"), name, pw)
    sec = tmp_path / "sec"
    sec.mkdir(mode=0o700)
    for f, v in (("ns_audit", pw), ("audit_store_token", token)):
        (sec / f).write_text(v)
        (sec / f).chmod(0o600)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "NS_SECRETS": str(sec), "NS_AUDIT_DB": name, "NS_AUDIT_PORT": str(port), "NS_PG_PORT": str(PORT)}
    proc = subprocess.Popen([sys.executable, "-I", str(ROOT / "services/audit_store/main.py")], env=env, cwd=ROOT)
    try:
        for _ in range(100):
            try:
                httpx.get(f"http://127.0.0.1:{port}/head", timeout=1)
                break
            except httpx.HTTPError:
                time.sleep(0.1)
        else:
            raise RuntimeError("audit store did not start")
        yield Audit(name, Store(f"http://127.0.0.1:{port}", token), pw)
    finally:
        proc.terminate()
        proc.wait(5)
        with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as a:
            a.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


def _events(world: World, t: uuid.UUID, n: int, tag: str) -> None:
    for i in range(n):
        world.admin.execute("INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s, 'x', %s, '{}')",
                            (t, f"{tag}-{i}"))


def _ship(db: str, audit: Audit) -> int:
    with connect("ns_backup", db) as c:
        return ship(c, audit.store, lag_s=0)


def test_ship_is_incremental_and_the_chain_verifies(db: str, world: World, audit: Audit) -> None:
    t = world.tenant()
    assert check(audit.store) == (True, 0, GENESIS)
    _events(world, t, 3, "a")
    n1 = _ship(db, audit)
    assert n1 >= 3
    assert _ship(db, audit) == 0  # nothing new: no second copy
    _events(world, t, 2, "b")
    assert _ship(db, audit) == 2
    ok, n, head = check(audit.store)
    assert ok and n == n1 + 2 and head == audit.store.head()["head"]
    assert check(audit.store, head)[0] and not check(audit.store, "f" * 64)[0]


def test_compare_and_append_refuses_a_stale_head(db: str, world: World, audit: Audit) -> None:
    body = {"table": "audit_log", "id": 1, "event": "e1"}
    r = audit.store.append(GENESIS, [body])
    assert r.status_code == 200
    stale = audit.store.append(GENESIS, [{"table": "audit_log", "id": 2, "event": "e2"}])
    assert stale.status_code == 409 and stale.json()["detail"]["head"] == r.json()["head"]
    again = audit.store.append(r.json()["head"], [body])  # the same source row twice
    assert again.status_code >= 400
    assert audit.store.http.get("/head", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_the_audit_login_can_only_insert_and_select(audit: Audit) -> None:
    assert audit.store.append(GENESIS, [{"table": "audit_log", "id": 1}]).status_code == 200
    with audit.login() as c:
        assert c.execute("SELECT count(*) FROM audit_line").fetchone()[0] == 1  # type: ignore[index]
    for sql in ("UPDATE audit_line SET body = '{}'", "DELETE FROM audit_line", "TRUNCATE audit_line",
                "ALTER TABLE audit_line DISABLE TRIGGER USER", "DROP TRIGGER audit_line_no_change ON audit_line",
                "DROP TABLE audit_line"):
        with audit.login() as c, pytest.raises(psycopg.Error):
            c.execute(sql)  # type: ignore[call-overload]
    with audit.admin() as a:  # the triggers also stop the superuser, who has to drop them first
        for sql in ("UPDATE audit_line SET src_key = 'x'", "DELETE FROM audit_line", "TRUNCATE audit_line"):
            with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
                a.execute(sql)  # type: ignore[call-overload]
    assert audit.store.head()["lines"] == 1


def test_a_cut_in_the_chain_is_found(db: str, world: World, audit: Audit) -> None:
    t = world.tenant()
    _events(world, t, 5, "c")
    _ship(db, audit)
    ok, n, head = check(audit.store)
    assert ok and n >= 5
    with audit.admin() as a:  # a person with the superuser login removes the triggers first. That is the limit.
        a.execute("ALTER TABLE audit_line DISABLE TRIGGER USER")
        mid, last = n // 2, n
        a.execute("DELETE FROM audit_line WHERE seq = %s", (last,))  # cut the tail
        ok_tail, _, why = check(audit.store, head)
        assert not ok_tail and "head" in why  # the chain is fine alone: the stored head finds the cut
        assert check(audit.store)[0]
        a.execute("DELETE FROM audit_line WHERE seq = %s", (mid,))  # cut inside
        ok_mid, _, why = check(audit.store)
        assert not ok_mid and "gap" in why
        a.execute("ALTER TABLE audit_line ENABLE TRIGGER USER")


def test_a_changed_line_is_found(db: str, world: World, audit: Audit) -> None:
    _events(world, world.tenant(), 3, "d")
    _ship(db, audit)
    assert check(audit.store)[0]
    with audit.admin() as a:
        a.execute("ALTER TABLE audit_line DISABLE TRIGGER USER")
        a.execute("UPDATE audit_line SET body = jsonb_set(body, '{event}', '\"edited\"') WHERE seq = 2")
    ok, _, why = check(audit.store)
    assert not ok and "hash mismatch" in why
