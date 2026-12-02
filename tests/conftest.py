"""Real PostgreSQL fixtures. Needs the server from `scripts/pg/pg.sh start`."""
import hashlib
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parent.parent
SECRETS = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
PORT = int(os.environ.get("NS_PG_PORT", "54329"))


def dsn(role: str, db: str) -> str:
    pw = (SECRETS / role).read_text().strip()
    return f"host=127.0.0.1 port={PORT} dbname={db} user={role} password={pw}"


def connect(role: str, db: str) -> psycopg.Connection[Any]:
    return psycopg.connect(dsn(role, db))


@pytest.fixture(scope="session")
def db() -> Iterator[str]:
    name = "ns_t_" + uuid.uuid4().hex[:10]
    try:
        admin = psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True)
    except psycopg.OperationalError as e:
        pytest.exit(f"PostgreSQL is not running. Run scripts/pg/pg.sh start. ({e})", 2)
    admin.execute(f'CREATE DATABASE "{name}" OWNER ns_owner')
    pw = (SECRETS / "ns_owner").read_text().strip()
    os.environ["NS_DB_URL"] = f"postgresql+psycopg://ns_owner:{pw}@127.0.0.1:{PORT}/{name}"
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    if sql := os.environ.get("NS_MUTATION_SQL"):  # set only by scripts/mutation_check.py
        psycopg.connect(dsn("nsadmin", name), autocommit=True).execute(sql)  # type: ignore[call-overload]
    yield name
    admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
    admin.close()


class World:
    """Seed rows through the superuser (setup only). Tests act through runtime roles."""

    def __init__(self, db: str) -> None:
        self.db = db
        self.admin = psycopg.connect(dsn("nsadmin", db), autocommit=True)

    def tenant(self) -> uuid.UUID:
        t = uuid.uuid4()
        self.admin.execute("INSERT INTO tenant (id, name) VALUES (%s, 'x')", (t,))
        return t

    def domain(self, tenant: uuid.UUID, approved: int = 0, reconciled: int = 0) -> uuid.UUID:
        d = uuid.uuid4()
        self.admin.execute(
            "INSERT INTO identity_domain (tenant_id, id, approved_generation,"
            " reconciled_generation) VALUES (%s, %s, %s, %s)", (tenant, d, approved, reconciled))
        return d

    def batch(self, tenant: uuid.UUID, domain: uuid.UUID, base: int = 0,
              state: str = "held") -> tuple[uuid.UUID, str]:
        b = uuid.uuid4()
        digest = hashlib.sha256(b.bytes).hexdigest()
        self.admin.execute(
            "INSERT INTO batch (tenant_id, id, domain_id, base_generation, candidate_digest,"
            " state) VALUES (%s, %s, %s, %s, %s, %s)", (tenant, b, domain, base, digest, state))
        return b, digest

    def row(self, sql: str, *args: Any) -> tuple[Any, ...] | None:
        return self.admin.execute(sql, args).fetchone()


@pytest.fixture
def world(db: str) -> Iterator[World]:
    w = World(db)
    yield w
    w.admin.close()
