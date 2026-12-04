"""Create the local demo database `nullshift_dev` with a demo tenant and held batches.

Usage: uv run python scripts/dev_seed.py            (idempotent: it stops if the tenant exists)
       uv run python scripts/dev_seed.py --add N    (add N more held batches to the existing demo tenant;
                                                     the Rust UI tests use this to get batches they may decide)
       uv run python scripts/dev_seed.py --rebuild  (drop the database nullshift_dev and seed it again, for example
                                                     to get the placeholder names. No other database is touched.
                                                     Start the review app again afterwards: scripts/dev.sh start)
Prints one JSON line: {"tenant": ..., "domain": ...}. Needs the database from scripts/pg/pg.sh.
Writes fixture rows with the superuser, the way the test fixtures do. It is a demo, not a release path:
every batch still needs a recommendation and an approval through the review app.
"""
import hashlib
import json
import os
import sys
import uuid
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parent.parent
SECRETS = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
PORT = int(os.environ.get("NS_PG_PORT", "54329"))
DB = "nullshift_dev"
TENANT = uuid.uuid5(uuid.NAMESPACE_DNS, "nullshift-dev-tenant")
DOMAIN = uuid.uuid5(uuid.NAMESPACE_DNS, "nullshift-dev-domain")
DEPTS = ["Finance", "Sales", "Support", "Legal", "Platform"]


def dsn(role: str, db: str) -> str:
    pw = (SECRETS / role).read_text().strip()
    return f"host=127.0.0.1 port={PORT} dbname={db} user={role} password={pw}"


def demo_name(ident: str) -> str:
    """A clearly fake placeholder name. One id always gives one name. Demo data only: a real HR feed has no names."""
    return f"Sample Person {int(hashlib.sha256(ident.encode()).hexdigest()[:8], 16) % 10000:04d}"


def evidence(n: int, k: int) -> dict[str, object]:
    ids = [f"HR{k:03d}-{i:05d}" for i in range(n)]
    big = n > 40
    return {
        "date": "2026-12-03", "model": "0" * 64,
        "features": {"n_changes": float(n), "n_dept_moves": float(n // 2)},
        "expected": {"n_changes": {"median": 12.0, "p95": 30.0},
                     "n_dept_moves": {"median": 4.0, "p95": 11.0}},
        "reasons": ([{"feature": "n_changes", "observed": float(n), "history_p95": 30.0}] if big else []),
        "score": 0.97 if big else 0.62, "threshold": 0.9, "budget": 0.01, "hold": big,
        "uncertainty": {"history_days": 540, "calibration_days": 150, "abstain": False,
                        "note": "rank score from calibration days, not a probability"},
        "impact": {"effects": [[i, "update"] for i in ids], "privileged_grants": ids[:2] if big else [],
                   "role_changes": ids[:3]},
        "authorization": {"plans": [{"plan_id": f"reorg-{k}", "size": n}] if k % 3 == 0 else []},
        "changes": [{"id": i, "name": demo_name(i), "fields": ["department", "manager_id"] if j % 2 else ["title"]}
                    for j, i in enumerate(ids)]}


def add_batch(c: psycopg.Connection[tuple[object, ...]], src: uuid.UUID, m: uuid.UUID, k: int, n: int,
              generation: int, base: int = 0) -> uuid.UUID:
    """One held batch with a manifest and an assessment, written as the test fixtures write it."""
    z = "0" * 64
    b, text = uuid.uuid4(), f"demo manifest {k} {uuid.uuid4().hex[:8]}"
    digest = hashlib.sha256(text.encode()).hexdigest()
    c.execute("INSERT INTO batch (tenant_id, id, domain_id, base_generation, candidate_digest, state)"
              " VALUES (%s,%s,%s,%s,%s,'held')", (TENANT, b, DOMAIN, base, digest))
    c.execute("INSERT INTO batch_manifest (tenant_id, batch_id, domain_id, source_id, kind,"
              " source_generation, as_of, base_generation, raw_digest, canonical_digest, diff_digest,"
              " manifest_digest, manifest_text, part_count, row_count, blocking_violations, warnings)"
              " VALUES (%s,%s,%s,%s,'snapshot',%s,now(),%s,%s,%s,%s,%s,%s,1,%s,0,0)",
              (TENANT, b, DOMAIN, src, generation, base, z, z, z, digest, text, 500 + k * 40))
    c.execute("INSERT INTO assessment (tenant_id, batch_id, batch_version, candidate_digest, model_id,"
              " feature_version, policy_version, evidence, evidence_digest)"
              " VALUES (%s,%s,0,%s,%s,'f1','p1',%s::jsonb,%s)",
              (TENANT, b, digest, m, json.dumps(evidence(n, k)), z))
    return b


def add_more(c: psycopg.Connection[tuple[object, ...]], count: int) -> None:
    src = c.execute("SELECT id FROM source WHERE tenant_id=%s", (TENANT,)).fetchone()
    m = c.execute("SELECT champion_id FROM model_pointer WHERE tenant_id=%s", (TENANT,)).fetchone()
    top = c.execute("SELECT coalesce(max(source_generation), 0) FROM batch_manifest WHERE tenant_id=%s",
                    (TENANT,)).fetchone()
    dom = c.execute("SELECT approved_generation FROM identity_domain WHERE id=%s", (DOMAIN,)).fetchone()
    assert src and m and top and dom
    base = int(dom[0])  # type: ignore[arg-type]
    # The demo runs no delivery. This marks the last approved batch as delivered, so the next
    # approval is possible. Older held batches then start from an old generation and are refused as stale.
    c.execute("UPDATE identity_domain SET reconciled_generation = approved_generation WHERE id=%s", (DOMAIN,))
    for j in range(count):
        add_batch(c, src[0], m[0], 100 + j, 5 + j, int(top[0]) + 1 + j, base)  # type: ignore[arg-type]


def rebuild() -> None:
    """Drop the demo database. The name is fixed here, so no other database can be dropped."""
    with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as adm:
        adm.execute(f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)')  # type: ignore[call-overload]


def main(add: int = 0) -> dict[str, str]:
    with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as adm:
        if not adm.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB,)).fetchone():
            adm.execute(f'CREATE DATABASE "{DB}" OWNER ns_owner')  # type: ignore[call-overload]
    pw = (SECRETS / "ns_owner").read_text().strip()
    os.environ["NS_DB_URL"] = f"postgresql+psycopg://ns_owner:{pw}@127.0.0.1:{PORT}/{DB}"
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    with psycopg.connect(dsn("nsadmin", DB), autocommit=True) as c:
        if c.execute("SELECT 1 FROM tenant WHERE id=%s", (TENANT,)).fetchone():
            if add:
                add_more(c, add)
            return {"tenant": str(TENANT), "domain": str(DOMAIN), "seeded": "already"}
        c.execute("INSERT INTO tenant (id, name) VALUES (%s, 'Demo tenant')", (TENANT,))
        c.execute("INSERT INTO identity_domain (tenant_id, id, approved_generation,"
                  " reconciled_generation) VALUES (%s, %s, 0, 0)", (TENANT, DOMAIN))
        src = uuid.uuid4()
        c.execute("INSERT INTO source (tenant_id, id, domain_id, external_id) VALUES (%s,%s,%s,'hr-demo')",
                  (TENANT, src, DOMAIN))
        m = uuid.uuid4()
        c.execute("INSERT INTO model_artifact (tenant_id, id, digest, feature_version, policy_version,"
                  " proposer, state) VALUES (%s,%s,%s,'f1','p1','demo','champion')",
                  (TENANT, m, hashlib.sha256(m.bytes).hexdigest()))
        c.execute("INSERT INTO model_pointer (tenant_id, champion_id, generation) VALUES (%s,%s,1)", (TENANT, m))
        c.execute("INSERT INTO model_event (tenant_id, kind, model_id, generation, actor)"
                  " VALUES (%s,'bootstrap',%s,1,'demo')", (TENANT, m))
        for k in range(1, 31):
            add_batch(c, src, m, k, 96 if k == 1 else 3 + (k * 7) % 31, k)
    return {"tenant": str(TENANT), "domain": str(DOMAIN), "seeded": "yes"}


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("refuse: do not run as root")
    if "--rebuild" in sys.argv:
        rebuild()
    print(json.dumps(main(int(sys.argv[sys.argv.index("--add") + 1]) if "--add" in sys.argv else 0)))
