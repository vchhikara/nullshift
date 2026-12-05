"""F9: per-tenant calibration next to pooled calibration.

Usage: uv run python scripts/eval_calibration.py [--md out.md] [seed ...]   (default: the 5 dev seeds)
`eval_detect.py` pools the calibration days of every configuration. Live serving calibrates for one tenant.
This script scores every config twice with the `policy` detector, using the same days, labels and rule:
pooled (all configs' clean calibration days) and per tenant (the config's own). It changes no detector file.
Each config stands for one tenant. Read-only: it writes only the file named by --md.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_detect as E

from nullshift.detect import bank
from nullshift.twin.config import DEV_SEEDS, make

BUDGETS = (0.01, 0.05)


def policy_scores(recs: list[dict[str, Any]], cal_recs: list[dict[str, Any]]) -> list[float]:
    """`policy` score of each record with calibration from `cal_recs` (clean normal calibration days)."""
    cal = [r for r in cal_recs if r["split"] == "calibration" and E.cls_of(r) == "normal" and not r["abstain"]]
    calh = {k: np.array([r["scores"][k] for r in cal]) for k in bank.COMBINED}
    return [float("inf") if r["abstain"] else
            bank.combine(calh, r["scores"]) + (1000.0 if r["rule"] else 0.0) for r in recs]


def threshold(recs: list[dict[str, Any]], s: list[float], b: float) -> float:
    """Hold threshold at budget `b` from every calibration day of `recs` (same rule as eval_detect.py)."""
    return float(np.quantile([x for r, x in zip(recs, s, strict=True) if r["split"] == "calibration"], 1 - b,
                             method="higher"))


def rates(recs: list[dict[str, Any]], s: list[float], thr: float) -> dict[str, tuple[int, int]]:
    out: dict[str, list[int]] = {}
    for r, x in zip(recs, s, strict=True):
        if r["split"] == "test":
            c = E.cls_of(r)
            k = out.setdefault(c, [0, 0])
            k[0] += x > thr
            k[1] += 1
    return {c: (k[0], k[1]) for c, k in out.items()}


def main(seeds: list[int]) -> str:
    per = [E.run(n, make(sd)) for n, sd in enumerate(seeds)]
    allr = [r for rs in per for r in rs]
    lines = [("Per-tenant calibration (own clean calibration days) against pooled calibration (all configs). "
              "Detector `policy`, test split. Each seed is one tenant."), ""]
    tot: dict[str, dict[str, list[int]]] = {}
    for b in BUDGETS:
        lines += [f"Budget {b * 100:g}%", "",
                  ("| tenant | calibration | normal (false holds) | repair held | fault recall |"), "|---|---|---|---|---|"]
        for name, tenant_cal in (("pooled", None), ("own", True)):
            pooled_s = policy_scores(allr, allr) if tenant_cal is None else None
            pooled_t = threshold(allr, pooled_s, b) if pooled_s is not None else 0.0
            off = 0
            for n, rs in enumerate(per):
                s = pooled_s[off:off + len(rs)] if pooled_s is not None else policy_scores(rs, rs)
                off += len(rs)
                r = rates(rs, s, pooled_t if pooled_s is not None else threshold(rs, s, b))
                for c, (k, m) in r.items():
                    t = tot.setdefault(f"{b}|{name}", {}).setdefault(c, [0, 0])
                    t[0] += k
                    t[1] += m
                cell = [f"{r[c][0]}/{r[c][1]}" if c in r else "none" for c in ("normal", "repair", "fault")]
                lines.append(f"| seed {seeds[n]} | {name} | " + " | ".join(cell) + " |")
        for name in ("pooled", "own"):
            t = tot[f"{b}|{name}"]
            lines.append(f"| all | {name} | {t['normal'][0]}/{t['normal'][1]} | {t['repair'][0]}/{t['repair'][1]} "
                         f"| {t['fault'][0]}/{t['fault'][1]} |")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    a = sys.argv[1:]
    md = a[a.index("--md") + 1] if "--md" in a else None
    seeds = [int(x) for x in a if x.isdigit()] or list(DEV_SEEDS)
    txt = main(seeds)
    if md:
        Path(md).write_text(txt + "\n")
    print(txt)
