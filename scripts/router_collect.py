"""Cache records with per-day features for the family router work (PLAN 2026-12-06).
Usage: NS_SECRETS=<main var/secrets> uv run python scripts/router_collect.py <tuning|fresh> <stream|live> <out.pkl>
stream: bank.Stream features. live: saved-state features (the serving path), the artifact's calibration rows
and its calibration scores. Records only; no thresholds are set here. Never use `hidden`."""
import hashlib
import json
import multiprocessing as mp
import pickle
import sys
from pathlib import Path

sys.path.insert(0, "scripts")
import eval_retune as E

from nullshift.detect import bank
from nullshift.training import artifact
from nullshift.twin.config import make

_orig_features = bank.Stream.features
_orig_step = bank.Stream.step
_orig_route = artifact.Loaded.route
LIVE: dict = {"f": {}, "ld": None}


def _features(self, od):
    f, n = _orig_features(self, od)
    self.last_f = f
    return f, n


def _step(self, od):
    d = _orig_step(self, od)
    if d.scores:
        d.scores["_f"] = dict(self.last_f)  # per-day features, read by the router analysis
    return d


def _route(self, iso, f, rule=False):
    LIVE["f"].setdefault(iso, dict(f))  # hold() also calls route: one entry per day, in day order
    LIVE["ld"] = self
    return _orig_route(self, iso, f, rule)


bank.Stream.features = _features
bank.Stream.step = _step
artifact.Loaded.route = _route


def job(a):
    n, c, live = a
    LIVE["f"], LIVE["ld"] = {}, None
    try:
        recs = E.run(n, c, {"stream", "live"} if live else {"stream"})
    except KeyError as e:  # generator defect (Amendment 1): reported as blocked, never replaced
        return {"blocked": {"config_index": n, "digest": c.digest(), "error": repr(e)}}
    if not live:
        return recs
    ld = LIVE["ld"]
    ev = [r for r in recs if "live" in r]
    assert len(ev) == len(LIVE["f"])
    for r, f in zip(ev, LIVE["f"].values(), strict=True):
        r["live"]["f"] = f
    return {"recs": recs, "cal": [(iso, f, ld.score(iso, f)) for iso, f in ld.cal_rows]}


if __name__ == "__main__":
    which, mode, out = sys.argv[1], sys.argv[2], sys.argv[3]
    if which == "tuning":
        cfgs = E.TUNING
    elif which in ("fresh", "fresh2"):
        from freeze_detector import OUT, detector_hash
        if json.loads(OUT.read_text())["detector_hash"] != detector_hash():
            sys.exit("refused: detector is not frozen")
        name, com = (("f11f15-seeds.json", "f11-f15-fresh-commitment.txt") if which == "fresh"
                     else ("router-fresh2-seeds.json", "router-fresh2-commitment.txt"))
        text = (E.ROOT / "var/hidden" / name).read_text()
        want = Path(E.ROOT / "docs/evidence" / com).read_text().split()[1]
        if hashlib.sha256(text.encode()).hexdigest() != want:
            sys.exit("seed list does not match the committed hash: refused")
        cfgs = [make(d["seed"], d["variant"], d["population"]) for d in json.loads(text)]
    else:
        sys.exit("only tuning or fresh")
    E.allow(cfgs)
    with mp.get_context("fork").Pool(12) as p:
        by = p.map(job, [(i, c, mode == "live") for i, c in enumerate(cfgs)])
    blocked = [b["blocked"] for b in by if isinstance(b, dict) and "blocked" in b]
    by = [b for b in by if not (isinstance(b, dict) and "blocked" in b)]
    with open(out, "wb") as fh:
        pickle.dump(by, fh)
    print("configs", len(by), "blocked", blocked)
