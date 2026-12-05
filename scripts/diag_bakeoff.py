"""DIAGNOSTIC ONLY (reviewer 2026-12-06). Never ship. Normal-only detectors on the stream feature vector.
Per config: fit on the config's own clean days before calibration, threshold = 99th percentile of its clean
calibration-day scores (1% budget), evaluate on days 515+. Tuning seeds only.
Usage: uv run --with pyod python scripts/diag_bakeoff.py <out.json>   (pyod is installed in a throwaway env)"""
from __future__ import annotations

import json
import pickle
import sys
import warnings
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from diag_supervised import collect
from eval_retune import FIRST_EVAL, TUNING, allow, cls_of
from sklearn.covariance import MinCovDet
from sklearn.ensemble import IsolationForest
from sklearn.mixture import GaussianMixture
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler
from sklearn.svm import OneClassSVM

from nullshift.detect import bank
from nullshift.twin.config import SPLITS

warnings.filterwarnings("ignore")
CACHE = Path("var/diag_feats.pkl")
BANK_CACHE = Path("var/diag_bank.pkl")  # per config: current detector raw scores per day (eval_retune.run, stream mode)
ORACLE = len(sys.argv) > 2 and sys.argv[2] == "oracle"  # score quality at equal false holds, not deployable


def data() -> list[Any]:
    if CACHE.exists():
        return pickle.loads(CACHE.read_bytes())
    allow(TUNING)
    d = [collect(c) for c in TUNING]
    CACHE.write_bytes(pickle.dumps(d))
    return d


def bank_scores() -> list[Any]:
    if BANK_CACHE.exists():
        return pickle.loads(BANK_CACHE.read_bytes())
    from eval_retune import run
    allow(TUNING)
    d = [[(r["day"], r["abstain"], r["scores"]) for r in run(i, c, {"stream"})] for i, c in enumerate(TUNING)]
    BANK_CACHE.write_bytes(pickle.dumps(d))
    return d


def tail(hist: np.ndarray, x: np.ndarray) -> np.ndarray:  # bank._tail, vectorised over x
    return np.array([bank._tail(hist, float(v)) for v in x])


def detectors() -> dict[str, Any]:
    from pyod.models.copod import COPOD
    from pyod.models.ecod import ECOD

    def fit_score(make, x_tr, x_te):  # type: ignore[no-untyped-def]
        m = make().fit(x_tr)
        return -m.score_samples(x_te) if hasattr(m, "score_samples") else m.decision_function(x_te)

    return {
        "iforest": lambda a, b: -IsolationForest(n_estimators=300, random_state=0).fit(a).score_samples(b),
        "lof20": lambda a, b: -LocalOutlierFactor(n_neighbors=20, novelty=True).fit(a).score_samples(b),
        "ocsvm": lambda a, b: -OneClassSVM(gamma="scale", nu=0.05).fit(a).score_samples(b),
        "mcd": lambda a, b: MinCovDet(random_state=0, support_fraction=0.9).fit(a).mahalanobis(b),
        "gmm3": lambda a, b: -GaussianMixture(3, covariance_type="diag", random_state=0).fit(a).score_samples(b),
        "ecod": lambda a, b: ECOD().fit(a).decision_function(b),
        "copod": lambda a, b: COPOD().fit(a).decision_function(b),
    }


def main() -> None:
    cal_lo = SPLITS["calibration"][0]
    dets = detectors()
    names = [*dets, "rank_mean(iforest,mcd,ecod)", "rank_max(iforest,mcd,ecod)", "union(mcd,gmm3)",
             "union(ocsvm,gmm3)", "union(mcd,ocsvm,gmm3)",
             "BASE current bank", "A bank+gmm3 member", "A' bank+mcd member",
             "B gmm3 .5% + mcd .5%", "B2 bank .5% + gmm3 .5%"]
    hits = {n: {"all": [0, 0], "fam": {}, "fp": [0, 0]} for n in names}
    for cfg_days, bsc in zip(data(), bank_scores(), strict=True):
        rows = [(r, f + [wd]) for r, f, wd in cfg_days]
        tr = np.array([f for r, f in rows if 60 <= r["day"] < cal_lo and cls_of(r) == "normal"])
        cal = [(r, f) for r, f in rows if cal_lo <= r["day"] < FIRST_EVAL and cls_of(r) == "normal"]
        ev = [(r, f) for r, f in rows if r["day"] >= FIRST_EVAL]
        if len(tr) < 60 or not cal:
            continue
        sc = RobustScaler().fit(tr)
        xt, xc, xe = sc.transform(tr), sc.transform(np.array([f for _, f in cal])), sc.transform(np.array([f for _, f in ev]))
        raw: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for n, fn in dets.items():
            both = fn(xt, np.vstack([xc, xe]))
            raw[n] = (both[: len(xc)], both[len(xc):])

        def rk(n: str, raw: dict[str, tuple[np.ndarray, np.ndarray]] = raw) -> tuple[np.ndarray, np.ndarray]:  # rank against the calibration scores
            c, e = raw[n]
            s = np.sort(c)
            return np.searchsorted(s, c) / len(s), np.searchsorted(s, e) / len(s)

        parts = [rk(n) for n in ("iforest", "mcd", "ecod")]
        raw["rank_mean(iforest,mcd,ecod)"] = (np.mean([p[0] for p in parts], 0), np.mean([p[1] for p in parts], 0))
        raw["rank_max(iforest,mcd,ecod)"] = (np.max([p[0] for p in parts], 0), np.max([p[1] for p in parts], 0))

        def unit(n: str, raw: dict[str, tuple[np.ndarray, np.ndarray]] = raw) -> tuple[np.ndarray, np.ndarray]:  # score over its own calibration 99th percentile
            c, e = raw[n]
            m, q = float(np.median(c)), float(np.quantile(c, 0.99))
            return (c - m) / max(q - m, 1e-9), (e - m) / max(q - m, 1e-9)

        for combo in (("mcd", "gmm3"), ("ocsvm", "gmm3"), ("mcd", "ocsvm", "gmm3")):
            u = [unit(n) for n in combo]
            raw["union(" + ",".join(combo) + ")"] = (np.max([x[0] for x in u], 0), np.max([x[1] for x in u], 0))
        # current detector: calibration scores are the clean calibration days of the config, as in eval_retune.summarize
        assert [d for d, _, _ in bsc] == [r["day"] for r, _ in rows]
        calh = {k: np.array([s_[k] for d_, ab, s_ in bsc
                             if cal_lo <= d_ < FIRST_EVAL and not ab and cls_of(rows[d_][0]) == "normal"])
                for k in bank.COMBINED}
        comb = {d_: bank.combine(calh, s_) for d_, ab, s_ in bsc if not ab}
        bc = np.array([comb[r["day"]] for r, _ in cal])
        be = np.array([comb[r["day"]] for r, _ in ev])
        raw["BASE current bank"] = (bc, be)
        gc, ge = raw["gmm3"]
        mc, me = raw["mcd"]
        raw["A bank+gmm3 member"] = (np.maximum(bc, tail(gc, gc)), np.maximum(be, tail(gc, ge)))
        raw["A' bank+mcd member"] = (np.maximum(bc, tail(mc, mc)), np.maximum(be, tail(mc, me)))
        split_hold: dict[str, np.ndarray] = {}
        for nm, parts_ in (("B gmm3 .5% + mcd .5%", ((gc, ge, 0.005), (mc, me, 0.005))),
                           ("B2 bank .5% + gmm3 .5%", ((bc, be, 0.005), (gc, ge, 0.005)))):
            split_hold[nm] = np.any([e_ > np.quantile(c_, 1 - b_) for c_, e_, b_ in parts_], 0)
            raw[nm] = (np.zeros_like(bc), split_hold[nm].astype(float))
        for n in names:
            c, e = raw[n]
            if n in split_hold:
                thr = 0.5
            else:
                thr = float(np.quantile(c, 0.99)) if not ORACLE else float(np.quantile(
                    e[[cls_of(r) == "normal" for r, _ in ev]], 0.99))  # oracle: equal false holds for every detector
            for (r, _), s in zip(ev, e, strict=True):
                k = cls_of(r)
                if k == "normal":
                    hits[n]["fp"][0] += int(s > thr)
                    hits[n]["fp"][1] += 1
                elif k == "fault":
                    h = int(s > thr)
                    hits[n]["all"][0] += h
                    hits[n]["all"][1] += 1
                    for fm in r["fam"]:
                        a = hits[n]["fam"].setdefault(fm, [0, 0])
                        a[0] += h
                        a[1] += 1
    Path(sys.argv[1]).write_text(json.dumps(hits, indent=1))
    for n in names:
        h = hits[n]
        fam = " ".join(f"{k[:5]}={100 * v[0] // v[1]}" for k, v in sorted(h["fam"].items()))
        print(f"{n:30s} faults {h['all'][0]}/{h['all'][1]} ({100 * h['all'][0] // h['all'][1]}%) fp {h['fp'][0]}/{h['fp'][1]} | {fam}")


def levers() -> None:
    """Two diagnostic levers (Audit request 2026-12-06). (a) threshold methods for the CURRENT detector.
    (b) a strict separate threshold for the mixture: it fires only above its own highest clean calibration score."""
    cal_lo = SPLITS["calibration"][0]
    cfgs = []
    for cfg_days, bsc in zip(data(), bank_scores(), strict=True):
        rows = [(r, f + [wd]) for r, f, wd in cfg_days]
        tr = np.array([f for r, f in rows if 60 <= r["day"] < cal_lo and cls_of(r) == "normal"])
        cal = [(r, f) for r, f in rows if cal_lo <= r["day"] < FIRST_EVAL and cls_of(r) == "normal"]
        ev = [(r, f) for r, f in rows if r["day"] >= FIRST_EVAL]
        if len(tr) < 60 or not cal:
            continue
        sc = RobustScaler().fit(tr)
        xc, xe = sc.transform(np.array([f for _, f in cal])), sc.transform(np.array([f for _, f in ev]))
        m = GaussianMixture(3, covariance_type="diag", random_state=0).fit(sc.transform(tr))
        calh = {k: np.array([s_[k] for d_, ab, s_ in bsc if cal_lo <= d_ < FIRST_EVAL and not ab
                             and cls_of(rows[d_][0]) == "normal"]) for k in bank.COMBINED}
        comb = {d_: bank.combine(calh, s_) for d_, ab, s_ in bsc if not ab}
        cfgs.append({"bc": np.array([comb[r["day"]] for r, _ in cal]), "be": np.array([comb[r["day"]] for r, _ in ev]),
                     "gc": -m.score_samples(xc), "ge": -m.score_samples(xe), "ev": [r for r, _ in ev]})
    pooled = np.concatenate([c["bc"] for c in cfgs])
    out: dict[str, Any] = {}

    def tally(name: str, hold: Any) -> None:  # hold(cfg) -> boolean array over the config's evaluation days
        a = {"fault": [0, 0], "fp": [0, 0], "fam": {}}
        for c in cfgs:
            h = hold(c)
            for r, x in zip(c["ev"], h, strict=True):
                k = cls_of(r)
                if k == "normal":
                    a["fp"][0] += int(x)
                    a["fp"][1] += 1
                elif k == "fault":
                    a["fault"][0] += int(x)
                    a["fault"][1] += 1
                    for fm in r["fam"]:
                        t = a["fam"].setdefault(fm, [0, 0])
                        t[0] += int(x)
                        t[1] += 1
        out[name] = a
        fam = " ".join(f"{k[:5]}={100 * v[0] // v[1]}" for k, v in sorted(a["fam"].items()))
        print(f"{name:44s} faults {a['fault'][0]}/{a['fault'][1]} ({100 * a['fault'][0] // a['fault'][1]}%) "
              f"fp {a['fp'][0]}/{a['fp'][1]} | {fam}", flush=True)

    q99 = lambda x: float(np.quantile(x, 0.99))
    print("(a) threshold method, current detector")
    tally("per-config 99th percentile (baseline)", lambda c: c["be"] > q99(c["bc"]))
    tally("(i) conformal: per-config highest cal score", lambda c: c["be"] > c["bc"].max())
    tally("pooled 99th percentile", lambda c: c["be"] > q99(pooled))
    tally("pooled highest", lambda c: c["be"] > pooled.max())
    for w in (0.5, 0.25):
        tally(f"(ii) shrink w={w} cfg 99th + pooled 99th", lambda c, w=w: c["be"] > w * q99(c["bc"]) + (1 - w) * q99(pooled))
        tally(f"(ii) shrink w={w} cfg highest + pooled highest", lambda c, w=w: c["be"] > w * c["bc"].max() + (1 - w) * pooled.max())
    print("(b) mixture with its own strict threshold")
    g = [(c["ge"][i] > c["gc"].max()) for c in cfgs for i, r in enumerate(c["ev"]) if "graph_corruption" in r["fam"]]
    share = sum(g) / len(g)
    print(f"graph corruption days above the config's highest clean calibration mixture score: {sum(g)}/{len(g)} ({100 * share:.1f}%)")
    out["graph_share"] = [int(sum(g)), len(g)]
    tally("mixture alone above its calibration max", lambda c: c["ge"] > c["gc"].max())
    tally("(b) bank per-config 99th OR mixture max", lambda c: (c["be"] > q99(c["bc"])) | (c["ge"] > c["gc"].max()))
    tally("(b) bank conformal OR mixture max", lambda c: (c["be"] > c["bc"].max()) | (c["ge"] > c["gc"].max()))
    tally("(b) bank pooled 99th OR mixture max", lambda c: (c["be"] > q99(pooled)) | (c["ge"] > c["gc"].max()))
    tally("(b) bank shrink .5 (cfg99+pooled99) OR mixture max",
          lambda c: (c["be"] > 0.5 * q99(c["bc"]) + 0.5 * q99(pooled)) | (c["ge"] > c["gc"].max()))
    def unit(c: dict[str, Any], k: str) -> np.ndarray:  # mixture score over its own calibration range: 1.0 is the calibration maximum
        med, mx = float(np.median(c["gc"])), float(c["gc"].max())
        return (c[k] - med) / max(mx - med, 1e-9)

    print("(b) sweep: mixture fires above t x its calibration range, bank at its pooled highest (10 false holds alone)")
    for t in (1.0, 1.1, 1.25, 1.5, 2.0, 3.0, 4.0, 6.0, 10.0):
        tally(f"(b) bank pooled highest OR mixture unit>{t}", lambda c, t=t: (c["be"] > pooled.max()) | (unit(c, "ge") > t))
    for t in (1.1, 1.25, 1.5):
        tally(f"(b) bank per-config 99th OR mixture unit>{t}", lambda c, t=t: (c["be"] > q99(c["bc"])) | (unit(c, "ge") > t))
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    levers() if sys.argv[1] == "levers" else main()
