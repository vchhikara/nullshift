"""Start the audit store. Settings come from the environment. Binds 127.0.0.1 only.
NS_AUDIT_PORT (default 8450), NS_AUDIT_DB (default nullshift_audit), NS_PG_PORT, NS_SECRETS.
Secrets read: `ns_audit` (database login password) and `audit_store_token` (bearer token for callers).
First setup: `uv run python services/audit_store/main.py --init` (needs the `nsadmin` login)."""
import os
import secrets as sec
import sys
from pathlib import Path

import psycopg
import uvicorn

sys.path.insert(0, str(Path(__file__).parent))
from app import create_app, init_db

ROOT = Path(__file__).resolve().parents[2]
SEC = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
PG = int(os.environ.get("NS_PG_PORT", "54329"))
DB = os.environ.get("NS_AUDIT_DB", "nullshift_audit")


def secret(name: str) -> str:
    return (SEC / name).read_text().strip()


def new_secret(name: str) -> str:
    p = SEC / name
    if not p.exists():
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(sec.token_hex(24))
    return secret(name)


if __name__ == "__main__":
    if "--init" in sys.argv:
        SEC.mkdir(parents=True, exist_ok=True, mode=0o700)
        init_db(f"host=127.0.0.1 port={PG} dbname=postgres user=nsadmin password={secret('nsadmin')}",
                DB, new_secret("ns_audit"))
        new_secret("audit_store_token")
        print(f"audit store ready: database {DB}")
        sys.exit(0)
    dsn = f"host=127.0.0.1 port={PG} dbname={DB} user=ns_audit password={secret('ns_audit')}"
    uvicorn.run(create_app(lambda: psycopg.connect(dsn), secret("audit_store_token")),
                host="127.0.0.1", port=int(os.environ.get("NS_AUDIT_PORT", "8450")), log_level="warning")
