"""Margin and union false holds for the family router (PLAN 2026-12-06 margin entry).
Usage: uv run python scripts/router_analyze.py <records.pkl> <out.json> [fixed|fixed-stream] [v1|v2]
Records come from scripts/router_collect.py (stream or live). `fixed` applies artifact.ROUTER_V1 as it is.

Signal p-value of a day: (1 + count of the config's calibration normals with signal >= x) / (n + 1).
A check with rate alpha fires when p <= alpha. Rates are normal-day exceedance rates, not raw scores.
Margin: leave one config out. For each family and signal, alpha_all(S) = largest fault p over the
configs in S. The shortfall of fold h = max(0, alpha(h) - alpha(others)). Margin = largest shortfall.
Final alpha = alpha_all(all configs) + margin."""
import json
import math
import pickle
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, "scripts")
import eval_retune as E
import numpy as np
from eval_detect import cls_of

from nullshift.detect import bank
from nullshift.detect.features import NAMES

FAMILIES = ("bulk_designation", "correlated_org", "privileged_exposure", "mass_status", "mapping_change")
SIGNALS = ("score", *NAMES)


def load(path, stream=False):
    """Return the evaluation days (each with r['sig']) and CAL[(config, signal)] = sorted calibration normals."""
    with open(path, "rb") as fh:
        by = pickle.load(fh)
    cal: dict = {}
    if isinstance(by[0], dict) and stream:  # stream scores from a live pickle (same days, same configs)
        by = [b["recs"] for b in by]
    if isinstance(by[0], dict):  # live: the artifact's own calibration rows and the saved-state features
        recs = [r for b in by for r in b["recs"]]
        for b in by:
            n = b["recs"][0]["seed"]
            for s in SIGNALS:
                cal[(n, s)] = np.sort([sc if s == "score" else f[s] for _, f, sc in b["cal"]])
        for r in recs:
            if "live" in r:
                r["sig"] = {"score": r["live"]["score"], **r["live"]["f"]}
    else:  # stream: calibration normals of the split, scores combined over the pooled calibration normals
        recs = [r for b in by for r in b]
        pool = [r for r in recs if r["split"] == "calibration" and cls_of(r) == "normal" and not r["abstain"]]
        calh = {k: np.array([r["scores"][k] for r in pool]) for k in bank.COMBINED}
        for r in recs:
            if not r["abstain"]:
                r["sig"] = {"score": bank.combine(calh, r["scores"]), **r["scores"]["_f"]}
        for n in {r["seed"] for r in recs}:
            for s in SIGNALS:
                cal[(n, s)] = np.sort([r["sig"][s] for r in pool if r["seed"] == n])
    ev = [r for r in recs if r["day"] >= E.FIRST_EVAL and "sig" in r]
    return ev, cal


def pvals(ev, cal, sig):
    out = {}
    for r in ev:
        c = cal[(r["seed"], sig)]
        out[id(r)] = (1 + len(c) - np.searchsorted(c, r["sig"][sig], side="left")) / (len(c) + 1)
    return out


def margin(fault_p_by_cfg):
    """fault_p_by_cfg: config -> list of fault p. Returns alpha_all, margin."""
    top = {c: max(v) for c, v in fault_p_by_cfg.items() if v}
    short = [max(0.0, top[h] - max(v for c, v in top.items() if c != h)) for h in top]
    return max(top.values()), max(short)


def main(path, out):
    ev, cal = load(path)
    normal = [r for r in ev if cls_of(r) == "normal"]
    res = {"n_normal": len(normal), "families": {}}
    P = {s: pvals(ev, cal, s) for s in SIGNALS}
    for fam in (*FAMILIES, "graph_corruption"):
        days = [r for r in ev if cls_of(r) == "fault" and fam in r["fam"]]
        rec = {"fault_days": len(days), "signals": {}}
        if fam == "graph_corruption":
            rec["rule"] = {"caught": sum(r["rule"] for r in days), "of": len(days),
                           "normal_false_holds": sum(r["rule"] for r in normal) / len(normal)}
        for s in SIGNALS:
            byc = defaultdict(list)
            for r in days:
                byc[r["seed"]].append(P[s][id(r)])
            a, m = margin(byc)
            al = min(1.0, a + m)
            rec["signals"][s] = {"alpha_all": a, "margin": m, "alpha": al,
                                 "fh_no_margin": float(np.mean([P[s][id(r)] <= a for r in normal])),
                                 "fh": float(np.mean([P[s][id(r)] <= al for r in normal]))}
        res["families"][fam] = rec
    # Router: per family the signal with the lowest false holds at its margin rate; graph corruption uses the rule.
    checks = {f: min(res["families"][f]["signals"].items(), key=lambda kv: kv[1]["fh"]) for f in FAMILIES}
    fired = lambda r: [f for f, (s, v) in checks.items() if P[s][id(r)] <= v["alpha"]] + (["graph_corruption"] if r["rule"] else [])
    fo = {id(r): fired(r) for r in ev}
    res["router"] = {"checks": {f: {"signal": s, "alpha": v["alpha"], "margin": v["margin"]}
                                for f, (s, v) in checks.items()},
                     "union_false_holds": sum(bool(fo[id(r)]) for r in normal) / len(normal),
                     "false_holds_by_check": {c: sum(c in fo[id(r)] for r in normal) / len(normal)
                                              for c in (*FAMILIES, "graph_corruption")},
                     "fault_days_caught": {f: [sum(bool(fo[id(r)]) for r in ev if cls_of(r) == "fault" and f in r["fam"]),
                                               sum(cls_of(r) == "fault" and f in r["fam"] for r in ev)]
                                           for f in (*FAMILIES, "graph_corruption")}}
    sa = max(res["families"][f]["signals"]["score"]["alpha"] for f in FAMILIES)  # one shared score, same margins
    res["shared_score_floor"] = {"alpha": sa, "false_holds": float(np.mean([P["score"][id(r)] <= sa for r in normal])),
                                 "with_rule": float(np.mean([P["score"][id(r)] <= sa or r["rule"] for r in normal]))}
    Path(out).write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("router", "shared_score_floor")}, indent=1))
    for fam, rec in res["families"].items():
        print(f"{fam:20s} days {rec['fault_days']:4d} rule {rec.get('rule')}")
        for s, v in sorted(rec["signals"].items(), key=lambda kv: kv[1]["fh"])[:4]:
            print(f"    {s:12s} alpha_all {v['alpha_all']:.4f} margin {v['margin']:.4f} FH {v['fh_no_margin']:.4f} -> {v['fh']:.4f}")


def fixed(path, out, stream=False, version="v2"):
    """Apply a router as it is (no tuning). Used for the one check on a fresh draw."""
    from nullshift.training.artifact import ROUTER_V1, ROUTER_V2
    router = ROUTER_V2 if version == "v2" else ROUTER_V1
    checks = {k: {**c, "family": c.get("family", k)} for k, c in router["checks"].items()}
    ev, cal = load(path, stream)
    P = {s: pvals(ev, cal, s) for s in {c["signal"] for c in checks.values()}}

    def fired(r):  # same rounding as artifact._cuts
        n = len(cal[(r["seed"], "score")])
        res = []
        for f, c in checks.items():
            m = max(0, math.ceil(c["alpha"] * (n + 1) - 1e-9) - 1)
            if P[c["signal"]][id(r)] <= (m + 1) / (n + 1) + 1e-12:
                res.append(f)
        return res + (["graph_corruption"] if r["rule"] else [])
    fo = {id(r): fired(r) for r in ev}
    normal = [r for r in ev if cls_of(r) == "normal"]
    fams = (*dict.fromkeys(c["family"] for c in checks.values()), "graph_corruption", "gradual")
    res = {"router_version": router["version"], "mode": "stream" if stream else "live", "n_normal": len(normal),
           "union_false_holds": sum(bool(fo[id(r)]) for r in normal) / len(normal),
           "false_holds_by_check": {c: sum(c in fo[id(r)] for r in normal) / len(normal)
                                    for c in (*checks, "graph_corruption")},
           "fault_days_caught": {f: [sum(bool(fo[id(r)]) for r in ev if cls_of(r) == "fault" and f in r["fam"]),
                                     sum(cls_of(r) == "fault" and f in r["fam"] for r in ev)] for f in fams},
           "missed": [[r["seed"], r["day"], sorted(r["fam"])] for r in ev
                      if cls_of(r) == "fault" and not fo[id(r)] and (r["fam"] - {"gradual"}) & set(fams)]}
    Path(out).write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    mode = sys.argv[3] if len(sys.argv) > 3 else ""
    if mode.startswith("fixed"):
        fixed(sys.argv[1], sys.argv[2], mode == "fixed-stream", sys.argv[4] if len(sys.argv) > 4 else "v2")
    else:
        main(sys.argv[1], sys.argv[2])
