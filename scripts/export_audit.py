"""Export audit_log, decision and model_event as a hash chain (NDJSON). G5.

Usage: uv run python scripts/export_audit.py OUT.ndjson [--db nullshift_dev]
Uses the `ns_backup` login (sees all tenants). Prints the head hash. Keep that hash outside the database host."""
import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from nullshift.obs.auditchain import TABLES, chain

ROOT = Path(__file__).resolve().parent.parent
SECRETS = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
PORT = int(os.environ.get("NS_PG_PORT", "54329"))


def rows(conn: psycopg.Connection[Any]):  # type: ignore[no-untyped-def]
    for table, sql in TABLES:
        for r in conn.execute(sql).fetchall():  # type: ignore[call-overload]
            yield {"table": table, **{k: (v if isinstance(v, int | dict | list | type(None)) else str(v))
                                       for k, v in r.items()}}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--db", default=os.environ.get("NS_REVIEW_DB", "nullshift_dev"))
    a = ap.parse_args(argv)
    pw = (SECRETS / "ns_backup").read_text().strip()
    head, n = "0" * 64, 0
    fd = os.open(a.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with psycopg.connect(host="127.0.0.1", port=PORT, dbname=a.db, user="ns_backup", password=pw,
                         row_factory=dict_row) as conn, os.fdopen(fd, "w") as f:
        for line in chain(rows(conn)):
            f.write(json.dumps(line, sort_keys=True) + "\n")
            head, n = line["hash"], n + 1
    print(json.dumps({"lines": n, "head": head, "file": str(a.out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
