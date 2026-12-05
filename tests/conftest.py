"""Real PostgreSQL fixtures. Needs the server from `scripts/pg/pg.sh start`."""
import hashlib
import json
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config

os.environ.setdefault("NS_ARTIFACT_ENCRYPT", "0")  # tests use plain files unless they turn encryption on (G5)

pytest_plugins = ["hrfix", "igafix", "opfix"]  # mock HR and mock IGA process fixtures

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
              state: str = "held", blocking: int = 0) -> tuple[uuid.UUID, str]:
        b = uuid.uuid4()
        text = f"fixture manifest {b}"
        digest = hashlib.sha256(text.encode()).hexdigest()
        self.admin.execute(
            "INSERT INTO batch (tenant_id, id, domain_id, base_generation, candidate_digest,"
            " state) VALUES (%s, %s, %s, %s, %s, %s)", (tenant, b, domain, base, digest, state))
        self.manifest(tenant, domain, b, base, text, digest, blocking)
        return b, digest

    def champion(self, tenant: uuid.UUID) -> uuid.UUID:
        """The tenant's champion model, created once (fixture rows, written as the superuser)."""
        row = self.row("SELECT champion_id FROM model_pointer WHERE tenant_id=%s", tenant)
        if row:
            return row[0]  # type: ignore[no-any-return]
        m = self.model(tenant, "champion")
        self.admin.execute("INSERT INTO model_pointer (tenant_id, champion_id, generation)"
                           " VALUES (%s, %s, 1)", (tenant, m))
        self.admin.execute("INSERT INTO model_event (tenant_id, kind, model_id, generation, actor)"
                           " VALUES (%s, 'bootstrap', %s, 1, 'fixture')", (tenant, m))
        return m

    def model(self, tenant: uuid.UUID, state: str = "candidate", proposer: str = "trainer",
              feature: str = "f1") -> uuid.UUID:
        m = uuid.uuid4()
        self.admin.execute(
            "INSERT INTO model_artifact (tenant_id, id, digest, feature_version, policy_version,"
            " proposer, state) VALUES (%s,%s,%s,%s,'p1',%s,%s)",
            (tenant, m, hashlib.sha256(m.bytes).hexdigest(), feature, proposer, state))
        return m

    def assessment(self, tenant: uuid.UUID, batch: uuid.UUID, digest: str, version: int = 0,
                   evidence: str = "{}", recommend: bool = True) -> int:
        m = self.champion(tenant)
        row = self.row(
            "INSERT INTO assessment (tenant_id, batch_id, batch_version, candidate_digest, model_id,"
            " feature_version, policy_version, evidence, evidence_digest)"
            " SELECT %s,%s,%s,%s,id,feature_version,policy_version,%s::jsonb,%s"
            " FROM model_artifact WHERE tenant_id = %s AND id = %s RETURNING id",
            tenant, batch, version, digest, evidence, "0" * 64, tenant, m)
        assert row is not None
        # The decision trigger needs a current recommendation from another reviewer (migration 0009).
        if recommend:
            self.admin.execute(
                "INSERT INTO audit_log (tenant_id, actor, event, detail)"
                " VALUES (%s, %s, 'review_recommend', %s::jsonb)",
                (tenant, "fixture-subject", json.dumps({
                    "batch": str(batch), "version": version, "digest": digest, "assessment": row[0],
                    "verdict": "approve", "by": "fixture-recommender"})))
        return row[0]  # type: ignore[no-any-return]

    def source(self, tenant: uuid.UUID, domain: uuid.UUID, external_id: str = "hr-1") -> uuid.UUID:
        row = self.row("SELECT id FROM source WHERE domain_id=%s AND external_id=%s",
                       domain, external_id)
        if row:
            return row[0]  # type: ignore[no-any-return]
        s = uuid.uuid4()
        self.admin.execute("INSERT INTO source (tenant_id, id, domain_id, external_id)"
                           " VALUES (%s, %s, %s, %s)", (tenant, s, domain, external_id))
        return s

    def manifest(self, tenant: uuid.UUID, domain: uuid.UUID, batch: uuid.UUID, base: int,
                 text: str, digest: str, blocking: int = 0) -> None:
        """Minimal manifest row for batches that tests create directly."""
        src = self.source(tenant, domain)
        gen = self.row("SELECT coalesce(max(source_generation), 0) + 1 FROM batch_manifest"
                       " WHERE domain_id=%s", domain)[0]  # type: ignore[index]
        z = "0" * 64
        self.admin.execute(
            "INSERT INTO batch_manifest (tenant_id, batch_id, domain_id, source_id, kind,"
            " source_generation, as_of, base_generation, raw_digest, canonical_digest,"
            " diff_digest, manifest_digest, manifest_text, part_count, row_count,"
            " blocking_violations, warnings) VALUES (%s,%s,%s,%s,'snapshot',%s,now(),%s,%s,%s,%s,"
            "%s,%s,1,0,%s,0)",
            (tenant, batch, domain, src, gen, base, z, z, z, digest, text, blocking))

    def row(self, sql: str, *args: Any) -> tuple[Any, ...] | None:
        return self.admin.execute(sql, args).fetchone()


@pytest.fixture
def world(db: str) -> Iterator[World]:
    w = World(db)
    yield w
    w.admin.close()
