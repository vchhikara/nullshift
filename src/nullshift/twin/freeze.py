"""Hidden-seed freeze (SIM-03). Fingerprints are committed. The seeds stay in var/hidden/.

The same author makes and evaluates the seeds. The fingerprint proves the seeds and the
generator did not change after outcomes. It does not blind anyone.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from pathlib import Path

import numpy as np

from .config import SPLITS, Config, make

ROOT = Path(__file__).resolve().parents[3]
FP = ROOT / "docs/evidence/freeze/fingerprints.json"
SEEDS = ROOT / "var/hidden/seeds.json"
PLAN = (("A", 1000), ("B", 1000), ("A", 1000), ("B", 1000), ("A", 1000), ("B", 1000),
        ("A", 10000))  # last one: 10k tenant


def generator_hash() -> str:
    h = hashlib.sha256()
    for p in sorted((ROOT / "src/nullshift/twin").glob("*.py")):
        if p.name != "freeze.py":
            h.update(p.name.encode() + p.read_bytes())
    return h.hexdigest()


def freeze() -> list[Config]:
    """Draw the seeds once. Refuse to run again."""
    if FP.exists() or SEEDS.exists():
        raise FileExistsError("hidden seeds are already frozen")
    seeds = [secrets.randbits(64) for _ in PLAN]
    cfgs = [make(s, v, n) for s, (v, n) in zip(seeds, PLAN, strict=True)]
    SEEDS.parent.mkdir(parents=True, exist_ok=True)
    SEEDS.write_text(json.dumps([{"seed": s, "variant": v, "population": n}
                                 for s, (v, n) in zip(seeds, PLAN, strict=True)]))
    SEEDS.chmod(0o600)
    FP.parent.mkdir(parents=True, exist_ok=True)
    FP.write_text(json.dumps({
        "generator_sha256": generator_hash(), "numpy": np.__version__, "splits": SPLITS,
        "variants": sorted({v for v, _ in PLAN}), "tenant_sizes": sorted({n for _, n in PLAN}),
        "held_out_tenant_size": 10000, "configs": sorted(c.digest() for c in cfgs),
        "note": "Same author drew and will evaluate the seeds. Fingerprints prove no change after "
                "outcomes. They do not blind anyone."}, indent=1))
    return cfgs


def hidden_configs() -> list[Config]:
    return [make(d["seed"], d["variant"], d["population"]) for d in json.loads(SEEDS.read_text())]
