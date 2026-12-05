"""Check every artifact the database refers to after a restore (G4). Run it AFTER the database is restored.

Usage: uv run python scripts/verify_restore.py --db NAME --artifacts DIR [--port 54329] [--role ns_backup] [--tenant UUID]
Exit 0: every referenced artifact exists and matches its digest. Exit 1: it lists the missing and corrupt ones.
The database is the truth. Files that no row names are not an error (see nullshift.artifacts.cleanup)."""
import argparse
import json
import os
import sys
from pathlib import Path
from uuid import UUID

import psycopg

from nullshift.artifacts import FileArtifactStore
from nullshift.ops import verify_artifacts

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--artifacts", type=Path, required=True)
    ap.add_argument("--port", type=int, default=int(os.environ.get("NS_PG_PORT", "54329")))
    ap.add_argument("--role", default="ns_backup")
    ap.add_argument("--tenant", type=UUID, help="check one tenant only (default: all)")
    a = ap.parse_args(argv)
    secrets = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
    pw = (secrets / a.role).read_text().strip()
    with psycopg.connect(host="127.0.0.1", port=a.port, dbname=a.db, user=a.role, password=pw) as conn:
        res = verify_artifacts(conn, FileArtifactStore(a.artifacts), a.tenant)
    print(json.dumps({"checked": res.checked, "missing": res.missing, "corrupt": res.corrupt}))
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
