"""Verify an audit export (G5). Usage: uv run python scripts/verify_audit_chain.py FILE [--head HASH]
Exit 0 when every hash matches. --head also checks the head hash you stored earlier (catches a cut tail)."""
import argparse
import sys
from pathlib import Path

from nullshift.obs.auditchain import verify


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("file", type=Path)
    ap.add_argument("--head")
    a = ap.parse_args(argv)
    ok, n, info = verify(a.file.read_text().splitlines())
    if ok and a.head and a.head != info:
        ok, info = False, f"head {info} differs from the stored head (lines removed at the end?)"
    print(("ok " if ok else "FAIL ") + f"{n} lines, {info}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
