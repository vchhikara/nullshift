"""Draw a new fresh seed list and commit to it before any run (commit-reveal, same-operator draw).

Writes the list to var/hidden/router-fresh2-seeds.json (mode 0600, refuses to overwrite) and only its
SHA-256 and a UTC time to docs/evidence/router-fresh2-commitment.txt. Prints no seed.
Usage: uv run python scripts/router_draw.py <seed-file-path>
"""
import hashlib
import json
import os
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs/evidence/router-fresh2-commitment.txt"


def main(path: str) -> None:
    if OUT.exists():
        sys.exit("already committed: never commit twice")
    seeds: list[int] = []
    while len(seeds) < 14:
        s = 100000 + secrets.randbelow(900000)
        if s not in seeds:
            seeds.append(s)
    text = json.dumps([{"seed": s, "variant": "A" if i < 7 else "B", "population": 1000}
                       for i, s in enumerate(seeds)])
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    OUT.write_text(
        f"sha256 {hashlib.sha256(text.encode()).hexdigest()}\n"
        f"time_utc {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}\n"
        "scheme sha256 of the seed list JSON text (var/hidden/router-fresh2-seeds.json). "
        "14 configs: 7 variant A then 7 variant B, 1000 people\n"
        "label same-operator draw (not independently blinded). Drawn after the first fresh draw was spent. "
        "Seeds are never used for any choice.\n")
    print(OUT)


if __name__ == "__main__":
    main(sys.argv[1])
