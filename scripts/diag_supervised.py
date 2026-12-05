"""DIAGNOSTIC ONLY (reviewer 2026-12-06). Never ship. A supervised classifier on the stream feature vector,
trained on the twin labels, tested on held-out seeds. It shows whether the features carry the signal.
Tuning seeds only. Usage: uv run python scripts/diag_supervised.py <out.json> [n_configs]"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from eval_retune import FIRST_EVAL, TUNING, allow, cls_of
from sklearn.ensemble import HistGradientBoostingClassifier

from nullshift.detect import bank
from nullshift.twin.config import SPLITS
from nullshift.twin.scenario import simulate

FEATS = list(bank.BANK_FEATS)


def collect(cfg):  # type: ignore[no-untyped-def]
    st = bank.Stream()
    rows = []
    labs = []
    for od, ls in simulate(cfg):
        f, _ = st.features(od)
        rows.append((od.day, od.date, [f[k] for k in FEATS]))
        labs += ls
    fam = [set() for _ in rows]
    legit = [None] * len(rows)
    rep = [False] * len(rows)
    for lb in labs:
        for x in range(lb.day, lb.day + (lb.extra.get("days", 1) if lb.kind == "gradual" else 1)):
            if x >= len(rows):
                continue
            if lb.cls == "fault":
                fam[x].add(lb.kind)
            elif lb.cls == "legit":
                legit[x] = "ev" if lb.evidence else "noev"
            else:
                rep[x] = True
    out = []
    for i, (d, date, f) in enumerate(rows):
        r = {"day": d, "fam": fam[i], "legit": legit[i], "repair": rep[i], "n_ids": 0, "ep": {}}
        out.append((r, f, import_wd(date)))
    return out


def import_wd(date: str) -> int:
    import datetime
    return datetime.date.fromisoformat(date).weekday()


def main() -> None:
    n = int(sys.argv[2]) if len(sys.argv) > 2 else len(TUNING)
    cfgs = TUNING[:n]
    allow(cfgs)
    data = []
    for c in cfgs:
        try:
            data.append(collect(c))
            print("config ok", c.digest()[:8], flush=True)
        except Exception as e:  # noqa: BLE001
            print("config failed", c.digest()[:8], e, flush=True)
    folds = 4
    res = {"folds": [], "families": {}}
    fam_hit: dict[str, list[int]] = {}
    nh = nn = oh = fair_fp = fair_n = 0
    for k in range(folds):
        test = [d for i, d in enumerate(data) if i % folds == k]
        train = [d for i, d in enumerate(data) if i % folds != k]

        def xy(ds, lo, hi):  # type: ignore[no-untyped-def]
            X, y, meta = [], [], []
            for d in ds:
                for r, f, wd in d:
                    if lo <= r["day"] <= hi:
                        X.append(f + [wd])
                        c = cls_of(r)
                        y.append(1 if c == "fault" else 0)
                        meta.append((c, r))
            return np.array(X), np.array(y), meta

        Xa, ya, ma = xy(train, 60, SPLITS["calibration"][0] - 1)
        Xb, yb, mb = xy(train, SPLITS["calibration"][0], 10_000)
        Xt = np.vstack([Xa, Xb]) if len(Xb) else Xa
        yt = np.concatenate([ya, yb]) if len(Xb) else ya
        keep = np.array([m[0] in ("normal", "fault") for m in (ma + mb)])  # legit and repair are not labelled here
        clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, class_weight="balanced", random_state=0)
        clf.fit(Xt[keep], yt[keep])
        Xe, _ye, me = xy(test, FIRST_EVAL, 10_000)
        s = clf.predict_proba(Xe)[:, 1]
        normal = np.array([m[0] == "normal" for m in me])
        thr_oracle = float(np.quantile(s[normal], 0.99))  # oracle: the evaluation days themselves
        Xc, _yc, mc = xy(test, SPLITS["calibration"][0], FIRST_EVAL - 1)  # fair: the calibration days
        sc_c = clf.predict_proba(Xc)[:, 1]
        thr = float(np.quantile(sc_c[np.array([m[0] == "normal" for m in mc])], 0.99))
        fair_fp += int((s[normal] > thr).sum())
        fair_n += int(normal.sum())
        for (c, r), sc in zip(me, s, strict=True):
            if c == "fault":
                nn += 1
                hit = sc > thr
                nh += int(hit)
                oh += int(sc > thr_oracle)
                for fm in r["fam"]:
                    fam_hit.setdefault(fm, [0, 0, 0])
                    fam_hit[fm][0] += int(hit)
                    fam_hit[fm][1] += 1
                    fam_hit[fm][2] += int(sc > thr_oracle)
        res["folds"].append({"fold": k, "thr": thr, "n_test_days": len(me)})
    res["fault_days_hit_fair_threshold"] = [nh, nn]
    res["fault_days_hit_oracle_threshold"] = [oh, nn]
    res["normal_false_holds_fair_threshold"] = [fair_fp, fair_n]
    res["families"] = {k: v for k, v in fam_hit.items()}
    Path(sys.argv[1]).write_text(json.dumps(res, indent=1))
    print(res["fault_days_hit_fair_threshold"], res["fault_days_hit_oracle_threshold"], res["normal_false_holds_fair_threshold"], json.dumps(res["families"]))


if __name__ == "__main__":
    main()
