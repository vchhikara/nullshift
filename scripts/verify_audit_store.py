"""Verify the independent audit store (G5). Usage: uv run python scripts/verify_audit_store.py [--head HASH]
Exit 0 when every hash and line number is right. --head also checks the head you stored earlier (catches a cut tail)."""
import argparse
import os
import sys
from pathlib import Path

from nullshift.obs.auditstore import Store, check

SECRETS = Path(os.environ.get("NS_SECRETS", Path(__file__).resolve().parent.parent / "var" / "secrets"))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--head")
    a = ap.parse_args(argv)
    store = Store(os.environ.get("NS_AUDIT_URL", "http://127.0.0.1:8450"), (SECRETS / "audit_store_token").read_text().strip())
    ok, n, info = check(store, a.head)
    print(("ok " if ok else "FAIL ") + f"{n} lines, {info}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
