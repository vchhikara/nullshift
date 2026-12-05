"""Send new audit rows to the independent audit store (G5). Usage: uv run python scripts/ship_audit.py [--db nullshift_dev]
Reads with the `ns_backup` login (sees all tenants). Needs the store running (services/audit_store/main.py).
NS_AUDIT_URL (default http://127.0.0.1:8450), token in var/secrets/audit_store_token. Prints the head hash:
keep it where the database operator cannot write."""
import argparse
import json
import os
import sys
from pathlib import Path

import psycopg

from nullshift.obs.auditstore import Store, ship

ROOT = Path(__file__).resolve().parent.parent
SECRETS = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
PORT = int(os.environ.get("NS_PG_PORT", "54329"))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=os.environ.get("NS_REVIEW_DB", "nullshift_dev"))
    ap.add_argument("--lag", type=float, default=5.0, help="seconds a row must age before it is shipped")
    a = ap.parse_args(argv)
    store = Store(os.environ.get("NS_AUDIT_URL", "http://127.0.0.1:8450"), (SECRETS / "audit_store_token").read_text().strip())
    with psycopg.connect(host="127.0.0.1", port=PORT, dbname=a.db, user="ns_backup",
                         password=(SECRETS / "ns_backup").read_text().strip()) as conn:
        n = ship(conn, store, a.lag)
    print(json.dumps({"shipped": n, "head": store.head()["head"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
