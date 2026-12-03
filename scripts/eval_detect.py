"""Evaluate detectors on the twin at matched hold budgets (plan-detail section 9).

Usage: uv run python scripts/eval_detect.py <split> <out.json> [seeds...]
Splits other than `development` need a frozen detector digest (see scripts/freeze_detector.py).
The evaluator reads truth labels. Detector code under src/nullshift/detect never does.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
from collections import defaultdict
from typing import Any

import numpy as np
from scipy.stats import beta
from sklearn.metrics import average_precision_score  # type: ignore[import-untyped]

from nullshift.detect import bank
from nullshift.ingest import integrity
from nullshift.twin.config import DEV_SEEDS, SPLITS, Config, make
from nullshift.twin.scenario import simulate

BUDGETS = (0.005, 0.01, 0.02, 0.05)
RECALLS = (0.8, 0.9, 0.95)
DETS = ("count", "rate", "seasonal", "designation", "bank", "iforest", "cusum", "combined", "policy")
ML_FAMILIES = ("bulk_designation", "correlated_org", "privileged_exposure", "mass_status",
               "graph_corruption", "gradual", "mapping_change")


def cp(k: int, n: int, a: float = 0.05) -> tuple[float, float]:
    lo = 0.0 if k == 0 else float(beta.ppf(a / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - a / 2, k + 1, n - k))
    return lo, hi


def block_boot(ev: list[dict[str, Any]], hold: Any, block: int = 7, n: int = 500) -> dict[str, Any]:
    """Blocked bootstrap of the false-hold rate on normal days (days are dependent)."""
    rng = np.random.default_rng(0)
    series = [[(cls_of(r) == "normal", bool(hold(r))) for r in ev if r["seed"] == s]
              for s in sorted({r["seed"] for r in ev})]
    rates = []
    for _ in range(n):
        nn = hh = 0
        for ser in series:
            for st in rng.integers(0, max(1, len(ser) - block + 1), size=max(1, len(ser) // block)):
                for is_n, h in ser[st:st + block]:
                    nn += is_n
                    hh += is_n and h
        rates.append(hh / nn if nn else 0.0)
    m, v = float(np.mean(rates)), float(np.var(rates))
    return {"mean": m, "ci95": [float(np.quantile(rates, .025)), float(np.quantile(rates, .975))],
            "effective_n": (m * (1 - m) / v) if v > 0 else None}


def run(name: int, cfg: Config) -> list[dict[str, Any]]:
    st = bank.Stream()
    recs: list[dict[str, Any]] = []
    labs = []
    seen_v: set[tuple[str, str]] = set()
    for od, ls in simulate(cfg):
        if od.day == SPLITS["calibration"][0]:
            st.model = bank.fit(st.hist, 0)
        d = st.step(od)
        now = {(v["code"], v["id"]) for v in integrity.check(od.rows) if v["blocking"]}
        rule = bool(now - seen_v)  # a new blocking violation today (delta, not stuck state)
        seen_v = now
        labs += ls
        recs.append({"seed": name, "day": od.day, "split": od.split, "scores": d.scores,
                     "abstain": d.abstain, "rule": rule, "n_expl": d.explained, "fam": set(), "legit": None,
                     "repair": False, "n_ids": 0, "ep": {}})
    for lb in labs:
        span = range(lb.day, lb.day + (lb.extra.get("days", 1) if lb.kind == "gradual" else 1))
        for x in span:
            if x >= len(recs):
                continue
            r = recs[x]
            if lb.cls == "fault":
                r["fam"].add(lb.kind)
                r["n_ids"] = max(r["n_ids"], lb.n_ids)
                r["ep"][lb.episode] = (lb.kind, lb.day, lb.n_ids)
            elif lb.cls == "legit":
                r["legit"] = "ev" if lb.evidence else "noev"
            else:
                r["repair"] = True
    return recs


def cls_of(r: dict[str, Any]) -> str:
    ml = r["fam"] & set(ML_FAMILIES)
    if ml:
        return "fault"
    if r["fam"]:
        return "integrity"
    if r["legit"]:
        return "legit_" + r["legit"]
    return "repair" if r["repair"] else "normal"


def main(split: str, out: str, cfgs: list[Config]) -> None:
    if split != "development":
        from freeze_detector import OUT, detector_hash
        if not OUT.exists() or json.loads(OUT.read_text())["detector_hash"] != detector_hash():
            sys.exit(f"refused: detector is not frozen for split {split}")
    recs: list[dict[str, Any]] = []
    for n, c in enumerate(cfgs):
        recs += run(n, c)
    cal = [r for r in recs if r["split"] == "calibration" and cls_of(r) == "normal" and not r["abstain"]]
    calh = {k: np.array([r["scores"][k] for r in cal]) for k in bank.COMBINED}
    for r in recs:
        if not r["abstain"]:
            r["scores"]["combined"] = bank.combine(calh, r["scores"])
            r["scores"]["policy"] = r["scores"]["combined"] + (1000.0 if r["rule"] else 0.0)
    if (dump := os.environ.get("EVAL_DUMP")):
        with open(dump, "wb") as fh:
            pickle.dump([{**r, "cls": cls_of(r)} for r in recs], fh)
    cal = [r for r in recs if r["split"] == "calibration"]
    ev = [r for r in recs if r["split"] == split]
    res: dict[str, Any] = {"split": split, "n_configs": len(cfgs), "n_cal_days": len(cal),
                           "classes": {}, "dets": {}}
    for r in ev:
        c = cls_of(r)
        res["classes"][c] = res["classes"].get(c, 0) + 1
    normal = [r for r in ev if cls_of(r) == "normal"]
    faults = [r for r in ev if cls_of(r) == "fault"]
    for det in DETS:
        def sc(r: dict[str, Any], d: str = det) -> float:
            return float(r["scores"][d])

        th = {b: float(np.quantile([sc(r) for r in cal], 1 - b, method="higher")) for b in BUDGETS}
        out_d: dict[str, Any] = {"budgets": {}}
        y = [1] * len(faults) + [0] * len(normal)
        out_d["pr_auc"] = float(average_precision_score(y, [sc(r) for r in faults + normal]))
        for b, t in th.items():
            def hold(r: dict[str, Any], t: float = t, sc: Any = sc) -> bool:
                return bool(sc(r) > t)

            e: dict[str, Any] = {"threshold": t}
            k = sum(hold(r) for r in normal)
            e["false_holds"] = [k, len(normal), cp(k, len(normal))]
            e["blocked_bootstrap"] = block_boot(ev, hold)
            e["rate_on_normal"] = k / max(1, len(normal))
            fam: dict[str, list[int]] = defaultdict(lambda: [0, 0])
            sev: dict[str, list[int]] = defaultdict(lambda: [0, 0])
            eps: dict[str, list[Any]] = {}
            for r in faults:
                h = hold(r)
                for f in r["fam"] & set(ML_FAMILIES):
                    fam[f][0] += h
                    fam[f][1] += 1
                bin_ = "<10" if r["n_ids"] < 10 else ("10-49" if r["n_ids"] < 50 else ">=50")
                sev[bin_][0] += h
                sev[bin_][1] += 1
                for ep, (kind, d0, _n) in r["ep"].items():
                    if kind in ML_FAMILIES:
                        cur = eps.setdefault((r["seed"], ep), [kind, d0, None, r["seed"]])
                        if h and cur[2] is None:
                            cur[2] = r["day"] - d0
            e["day_recall"] = {f: [a, n, cp(a, n)] for f, (a, n) in fam.items()}
            e["severity_recall"] = {f: [a, n, cp(a, n)] for f, (a, n) in sev.items()}
            ek: dict[str, list[Any]] = defaultdict(list)
            for kind, _d0, dl, _s in eps.values():
                ek[kind].append(dl)
            e["episode_recall"] = {kk: [sum(x is not None for x in v), len(v),
                                        [x for x in v if x is not None]] for kk, v in ek.items()}
            e["all_fault_days"] = [sum(hold(r) for r in faults), len(faults),
                                   cp(sum(hold(r) for r in faults), len(faults))]
            for c in ("legit_ev", "legit_noev", "repair"):
                g = [r for r in ev if cls_of(r) == c]
                e[c] = [sum(hold(r) for r in g), len(g)]
            e["abstained"] = sum(r["abstain"] for r in ev)
            out_d["budgets"][str(b)] = e
        # hold rate on normal days needed to reach a recall level (tuning view, same split)
        ns = sorted((sc(r) for r in normal), reverse=True)
        fs = sorted((sc(r) for r in faults), reverse=True)
        need: dict[str, Any] = {}
        for rc in RECALLS:
            if not fs:
                break
            t = fs[min(len(fs) - 1, int(np.ceil(rc * len(fs))) - 1)]
            need[str(rc)] = sum(x >= t for x in ns) / max(1, len(ns))
        out_d["normal_hold_rate_at_recall"] = need
        res["dets"][det] = out_d
    with open(out, "w") as fh:
        json.dump(res, fh, indent=1, default=list)
    print(json.dumps(res["classes"]))
    for det in DETS:
        d = res["dets"][det]
        row = " ".join(f"{b}:{d['budgets'][b]['all_fault_days'][0]}/{len(faults)}"
                       f"(fh {d['budgets'][b]['false_holds'][0]})" for b in d["budgets"])
        print(f"{det:12s} prauc {d['pr_auc']:.3f} {row} need {d['normal_hold_rate_at_recall']}")


if __name__ == "__main__":
    sp, o = sys.argv[1], sys.argv[2]
    if len(sys.argv) > 3 and sys.argv[3] == "hidden2:all":  # second draw, one run over all 14 configs
        from freeze_hidden_2 import configs
        main(sp, o, configs())
    elif len(sys.argv) > 3 and sys.argv[3].startswith("hidden:"):  # hidden:A, hidden:B, hidden:10k
        from nullshift.twin.freeze import hidden_configs
        want = sys.argv[3][7:]
        sel = [c for c in hidden_configs() if (f"{c.variant}" if c.population == 1000 else "10k") == want]
        main(sp, o, sel)  # seeds stay out of the report
    else:
        main(sp, o, [make(int(x)) for x in sys.argv[3:]] or [make(x) for x in DEV_SEEDS])
