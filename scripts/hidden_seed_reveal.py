"""F6: reveal. Check the secret against the committed hash, then derive the hidden configs.

`seeds()` is the one function the evaluator calls. Run this file to print the seeds.
Seed i = first 8 bytes (big endian) of SHA-256(secret text + "|nullshift-hidden-3|" + i).
Plan: 7 configs of variant A, then 7 of variant B, 1000 people. Label: process-blinded.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from nullshift.twin.config import Config, make

ROOT = Path(__file__).resolve().parents[1]
SECRET = ROOT / "var/secrets/hidden_seed_s6.secret"
COMMIT = ROOT / "docs/evidence/hidden-seed-commitment.txt"
PLAN = [("A", 1000)] * 7 + [("B", 1000)] * 7


def committed_hash() -> str:
    for line in COMMIT.read_text().splitlines():
        if line.startswith("sha256 "):
            return line.split()[1]
    raise SystemExit("no hash in the commitment file")


def seeds() -> list[dict[str, object]]:
    value = SECRET.read_text().strip()
    if hashlib.sha256(value.encode()).hexdigest() != committed_hash():
        raise SystemExit("secret does not match the committed hash: refused")
    return [{"seed": int.from_bytes(hashlib.sha256(f"{value}|nullshift-hidden-3|{i}".encode()).digest()[:8], "big"),
             "variant": v, "population": n} for i, (v, n) in enumerate(PLAN)]


def configs() -> list[Config]:
    return [make(int(d["seed"]), str(d["variant"]), int(d["population"])) for d in seeds()]  # type: ignore[call-overload]


if __name__ == "__main__":
    for d in seeds():
        print(d)
