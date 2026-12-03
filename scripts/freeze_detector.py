"""Freeze the detector and policy before the first test-split run (plan decision 2026-12-03).
Writes docs/evidence/detect/freeze.json. Any later edit to the frozen files fails a test."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/evidence/detect/freeze.json"
FILES = [*sorted((ROOT / "src/nullshift/detect").glob("*.py")),
         *sorted((ROOT / "src/nullshift/impact").glob("*.py")), ROOT / "src/nullshift/twin/policy.py"]


def detector_hash() -> str:
    h = hashlib.sha256()
    for f in FILES:
        h.update(f.relative_to(ROOT).as_posix().encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


if __name__ == "__main__":
    if OUT.exists() and "--again" not in sys.argv:
        sys.exit("already frozen: add a dated decision to PLAN.md, then pass --again")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    OUT.write_text(json.dumps({"detector_hash": detector_hash(), "git_head_before": head,
                               "files": [f.relative_to(ROOT).as_posix() for f in FILES],
                               "note": "frozen before any test-split or hidden run"}, indent=1) + "\n")
    print(OUT)
