"""F6: commit to a secret before any evaluation run (commit-reveal).

Makes a 256-bit secret, stores it in var/secrets/hidden_seed_s6.secret (mode 0600) and writes only
its SHA-256 and a UTC time to docs/evidence/hidden-seed-commitment.txt. Refuses to run twice.
Commit the text file, then run evaluations. Label of the result: process-blinded.
"""
from __future__ import annotations

import hashlib
import os
import secrets
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET = ROOT / "var/secrets/hidden_seed_s6.secret"
OUT = ROOT / "docs/evidence/hidden-seed-commitment.txt"


def main() -> None:
    if SECRET.exists() or OUT.exists():
        raise SystemExit("already committed: never commit twice")
    value = secrets.token_hex(32)
    fd = os.open(SECRET, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(value)
    OUT.write_text(f"sha256 {hashlib.sha256(value.encode()).hexdigest()}\n"
                   f"time_utc {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}\n"
                   "scheme sha256 of the secret text (64 hex characters)\n"
                   "label process-blinded\n")
    print(OUT)


if __name__ == "__main__":
    main()
