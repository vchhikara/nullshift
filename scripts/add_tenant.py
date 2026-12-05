"""Add a tenant with one identity domain and one HR source (operator task, see runbooks/add-a-tenant.md).

Usage: uv run python scripts/add_tenant.py --name "Acme" --source-id hr-acme [--db nullshift_dev] [--dry-run]

It writes with the database owner login `nsadmin` (the same way the migrations are applied). It never
touches an existing tenant: when a tenant with the same name exists it prints that tenant and stops.
It prints one JSON line with the ids. Use them for the Keycloak user attributes `tenant` and `domains`
and for NS_WORKER_TENANTS. A new tenant has no champion model, so batches cannot be assessed until
one is made (fail closed). Make it with `python -m nullshift.training.first_model` (runbooks/add-a-tenant.md).
"""
import argparse
import json
import os
import sys
import uuid
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
SECRETS = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
PORT = int(os.environ.get("NS_PG_PORT", "54329"))


def add_tenant(conn: psycopg.Connection[tuple[object, ...]], name: str, source_id: str,
               dry_run: bool = False) -> dict[str, str]:
    row = conn.execute("SELECT id FROM tenant WHERE name = %s", (name,)).fetchone()
    if row:
        d = conn.execute("SELECT id FROM identity_domain WHERE tenant_id = %s ORDER BY id", (row[0],)).fetchall()
        return {"tenant": str(row[0]), "domains": json.dumps([str(x[0]) for x in d]), "created": "no"}
    tenant, domain, source = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    out = {"tenant": str(tenant), "domain": str(domain), "source": str(source),
           "created": "dry-run" if dry_run else "yes"}
    if dry_run:
        return out
    with conn.transaction():
        conn.execute("INSERT INTO tenant (id, name) VALUES (%s, %s)", (tenant, name))
        conn.execute("INSERT INTO identity_domain (tenant_id, id) VALUES (%s, %s)", (tenant, domain))
        conn.execute("INSERT INTO source (tenant_id, id, domain_id, external_id) VALUES (%s, %s, %s, %s)",
                     (tenant, source, domain, source_id))
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--name", required=True)
    ap.add_argument("--source-id", required=True, help="the external id the HR source uses for itself")
    ap.add_argument("--db", default=os.environ.get("NS_REVIEW_DB", "nullshift_dev"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if not a.name.strip() or len(a.name) > 200 or not a.source_id.strip() or len(a.source_id) > 200:
        print("refuse: name and source id must be 1 to 200 characters", file=sys.stderr)
        return 2
    pw = (SECRETS / "nsadmin").read_text().strip()
    with psycopg.connect(f"host=127.0.0.1 port={PORT} dbname={a.db} user=nsadmin password={pw}",
                         autocommit=True) as c:
        print(json.dumps(add_tenant(c, a.name.strip(), a.source_id.strip(), a.dry_run)))
    return 0


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("refuse: do not run as root")
    sys.exit(main(sys.argv[1:]))
