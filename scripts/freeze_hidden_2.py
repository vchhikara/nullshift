"""Second hidden draw (PLAN.md decision 2026-12-03 'M3 corrections').

`draw`  : draw 14 seeds once, write var/hidden/seeds-2.json (0600) and append their digests to
          docs/evidence/freeze/fingerprints2 section of fingerprints.json (the guard reads that file).
`count` : count labels on the test split (no detector score) and write docs/evidence/detect/hidden2-counts.json.
"""
from __future__ import annotations

import json
import secrets
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from eval_detect import cls_of

from nullshift.twin.config import make
from nullshift.twin.freeze import FP, SEEDS, generator_hash
from nullshift.twin.scenario import simulate

SEEDS2 = SEEDS.with_name("seeds-2.json")
PLAN2 = [("A", 1000)] * 7 + [("B", 1000)] * 7
COUNTS = FP.parents[1] / "detect/hidden2-counts.json"


def configs() -> list:
    return [make(d["seed"], d["variant"], d["population"]) for d in json.loads(SEEDS2.read_text())]


def draw() -> None:
    fp = json.loads(FP.read_text())
    if SEEDS2.exists() or "second_draw" in fp:
        sys.exit("second draw already exists")
    if fp["generator_sha256"] != generator_hash():
        sys.exit("generator changed since the first freeze")
    seeds = [{"seed": secrets.randbits(64), "variant": v, "population": n} for v, n in PLAN2]
    SEEDS2.write_text(json.dumps(seeds))
    SEEDS2.chmod(0o600)
    digs = sorted(make(d["seed"], d["variant"], d["population"]).digest() for d in seeds)
    fp["configs"] = sorted(set(fp["configs"]) | set(digs))
    fp["second_draw"] = {"date": "2026-12-03", "digests": digs, "variants": ["A", "B"], "population": 1000,
                         "note": "Drawn after the PLAN.md decision. Same author draws and evaluates."}
    FP.write_text(json.dumps(fp, indent=1))
    print(len(digs), "digests added")


def count() -> None:
    tot: Counter[str] = Counter()
    eps: dict[str, set[str]] = {}
    for c in configs():
        recs = []
        for od, ls in simulate(c):
            recs.append({"day": od.day, "split": od.split, "fam": set(), "legit": None, "repair": False, "labs": ls})
        by_day = {r["day"]: r for r in recs}
        for r in recs:
            for lb in r["labs"]:
                for x in range(lb.day, lb.day + (lb.extra.get("days", 1) if lb.kind == "gradual" else 1)):
                    t = by_day.get(x)
                    if t is None:
                        continue
                    if lb.cls == "fault":
                        t["fam"].add(lb.kind)
                    elif lb.cls == "legit":
                        t["legit"] = "ev" if lb.evidence else "noev"
                    else:
                        t["repair"] = True
                if lb.cls == "fault" and lb.day in by_day and by_day[lb.day]["split"] == "test":
                    eps.setdefault(lb.kind, set()).add(f"{id(c)}:{lb.episode}")
        for r in recs:
            if r["split"] == "test":
                tot[cls_of(r)] += 1
    out = {"test_days_by_class": dict(tot), "fault_episodes_by_family": {k: len(v) for k, v in sorted(eps.items())}}
    COUNTS.write_text(json.dumps(out, indent=1))
    print(out)


if __name__ == "__main__":
    {"draw": draw, "count": count}[sys.argv[1]]()
