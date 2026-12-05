import json
import multiprocessing as mp
import sys
from pathlib import Path

sys.path.insert(0, "scripts")
import eval_retune as E
import numpy as np
from eval_detect import ML_FAMILIES, cls_of

from nullshift.detect import bank


def job(a):
    n, c = a
    return E.run(n, c, {"stream"})

if __name__ == "__main__":
    E.allow(E.TUNING)
    with mp.get_context("fork").Pool(12) as p:
        by = p.map(job, list(enumerate(E.TUNING)))
    recs = [r for b in by for r in b]
    cal = [r for r in recs if r["split"] == "calibration" and cls_of(r) == "normal" and not r["abstain"]]
    calh = {k: np.array([r["scores"][k] for r in cal]) for k in bank.COMBINED}
    for r in recs:
        if not r["abstain"]:
            r["scores"]["combined"] = bank.combine(calh, r["scores"])
            r["scores"]["policy"] = r["scores"]["combined"] + (1000.0 if r["rule"] else 0.0)
    ev = [r for r in recs if r["day"] >= E.FIRST_EVAL and not r["abstain"]]
    normal = [r for r in ev if cls_of(r) == "normal"]
    faults = [r for r in ev if cls_of(r) == "fault"]
    out = {"n_normal": len(normal), "n_fault": len(faults)}
    for k in ("combined", "policy"):
        ns = np.array([r["scores"][k] for r in normal])
        def fh(t, ns=ns): return float((ns >= t).mean())
        fs = np.array([r["scores"][k] for r in faults])
        d = {}
        for rc in (0.9, 0.95, 0.97, 0.99, 0.995, 1.0):
            t = np.sort(fs)[::-1][int(np.ceil(rc * len(fs))) - 1]
            d[f"day {rc}"] = fh(t)
        eps = {}
        for r in faults:
            for ep, (kind, d0, _n) in r["ep"].items():
                if kind in ML_FAMILIES:
                    key = (r["seed"], ep)
                    eps.setdefault(key, [kind, -1e18])[1] = max(eps.get(key, [kind, -1e18])[1], r["scores"][k])
        ev_s = np.array([v[1] for v in eps.values()])
        for rc in (0.95, 0.99, 1.0):
            t = np.sort(ev_s)[::-1][int(np.ceil(rc * len(ev_s))) - 1]
            d[f"episode {rc}"] = fh(t)
        fam = {}
        for f in ML_FAMILIES:
            x = np.array([r["scores"][k] for r in faults if f in r["fam"]])
            if len(x):
                fam[f] = {"days": len(x), "fh_at_100pct": fh(x.min()), "fh_at_95pct": fh(np.sort(x)[::-1][int(np.ceil(.95*len(x)))-1])}
        d["family"] = fam
        out[k] = d
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
