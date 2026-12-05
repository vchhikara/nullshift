"""Retune evaluation (docs/evidence/detector-retune-protocol.md). Two modes in one simulation pass.

stream: `bank.Stream` features, thresholds pooled over the configs (as scripts/eval_detect.py).
live:   features from `review/state.py` (saved state, 7 days of label delay after day 514), a model from
        `training/artifact.build(shape="live")`, thresholds per config, hold by `Loaded.hold`.

Usage: uv run python scripts/eval_retune.py tuning <out.json> [stream|stream,live]
       uv run python scripts/eval_retune.py fresh <out.json> [stream,live]   (F11 and F15 draw, var/hidden/f11f15-seeds.json)
       uv run python scripts/eval_retune.py hidden <out.json> [stream,live]   (needs the committed secret
       and a frozen detector). Needs no database.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from eval_detect import BUDGETS, ML_FAMILIES, RECALLS, cls_of, cp

from nullshift.detect import bank
from nullshift.ingest import integrity
from nullshift.review import state as sv
from nullshift.training import artifact
from nullshift.twin import scenario
from nullshift.twin.config import SPLITS, Config, make
from nullshift.twin.scenario import simulate

ROOT = Path(__file__).resolve().parents[1]
LAG = 7  # days between a day and the moment its checked state becomes visible to scoring
FIRST_EVAL = SPLITS["development"][0]
TUNING = [make(s) for s in (1001, 1002, 1003, 1004, 1005)] + [
    make(3000 + i, "A" if i % 2 else "B") for i in (1, 2, 3, 5, 6, 7, 8, 9)]  # 3004 crashes the twin (Amendment 1)


def allow(cfgs: list[Config]) -> None:
    """The twin refuses configs without a committed fingerprint. Use a temporary copy that adds these digests."""
    fp = json.loads(scenario.FIXTURE.read_text())
    fp["configs"] = sorted(set(fp["configs"]) | {c.digest() for c in cfgs})
    tmp = ROOT / "var/eval_fixture.json"
    tmp.write_text(json.dumps(fp))
    scenario.FIXTURE = tmp


def run(n: int, cfg: Config, modes: set[str]) -> list[dict[str, Any]]:
    st = bank.Stream()
    recs: list[dict[str, Any]] = []
    taint: set[int] = set()
    seen_v: set[tuple[str, str]] = set()
    chain: dict[int, sv.State] = {}  # state after each day, from days that were clean
    cur: sv.State | None = None
    base: dict[str, Any] = {}
    train: artifact.Rows = []
    cal: artifact.Rows = []
    ld: artifact.Loaded | None = None
    labs = []
    for od, ls in simulate(cfg):
        for lb in ls:
            taint.update(range(lb.day, lb.day + (lb.extra.get("days", 1) if lb.kind == "gradual" else 1)))
        if od.day == SPLITS["calibration"][0]:
            st.model = bank.fit(st.hist, 0)
        d = st.step(od)
        now = {(v["code"], v["id"]) for v in integrity.check(od.rows) if v["blocking"]}
        rule = bool(now - seen_v)
        seen_v = now
        labs += ls
        rec: dict[str, Any] = {"seed": n, "day": od.day, "split": od.split, "scores": d.scores,
                               "abstain": d.abstain, "rule": rule, "fam": set(), "legit": None,
                               "repair": False, "n_ids": 0, "ep": {}}
        if "live" in modes:
            if od.day == FIRST_EVAL:
                data = artifact.build(train, cal, shape="live")
                ld = artifact.load(data, hashlib.sha256(data).hexdigest())
            warm = od.day < FIRST_EVAL  # warm-up replay: every day advances the state, no lag
            vis = cur if warm else chain[od.day - LAG]
            f, _ids, ex = sv.features(vis, base, od.rows, od.plans, od.date)
            if 0 < od.day < FIRST_EVAL:
                if od.day < SPLITS["calibration"][0]:
                    train.append((od.date, f))
                elif od.day not in taint:
                    cal.append((od.date, f))
            if not warm and od.day not in taint:
                ex = sv.features(cur, base, od.rows, od.plans, od.date)[2]  # the newest state, not the lagged one
            if warm or od.day not in taint:
                cur = sv.State(ex.trans, ex.seen, ex.prev_orphans, ex.prev_cycles)
            chain[od.day] = cur  # type: ignore[assignment]
            if ld is not None:
                rec["live"] = {"score": ld.score(od.date, f),
                               "hold": {str(b): ld.hold(od.date, f, b) for b in BUDGETS},
                               "router": ld.route(od.date, f, rec["rule"]),
                               "router_hold": ld.hold(od.date, f, 0.01, rec["rule"])}
            base = od.rows
        recs.append(rec)
    # Warm-up replay versus stream: the stream `seen` set starts with the few categories of the day 0
    # changes, the replay with all categories of day 0. Count the days that differ (reported).
    recs[0]["warm_diff"] = {"days": sum(a != b for a, b in zip(train, st.hist[1:], strict=False)),
                            "of": len(train)}
    for lb in labs:
        for x in range(lb.day, lb.day + (lb.extra.get("days", 1) if lb.kind == "gradual" else 1)):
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
    for i, r in enumerate(recs):  # quiet normal: this day and the three before carry no label
        r["quiet"] = all(cls_of(recs[j]) == "normal" for j in range(max(0, i - 3), i + 1))
    return recs


def metrics(ev: list[dict[str, Any]], holds: dict[str, Any]) -> dict[str, Any]:
    """holds: budget -> function(record) -> bool."""
    normal = [r for r in ev if cls_of(r) == "normal"]
    quiet = [r for r in normal if r["quiet"]]
    faults = [r for r in ev if cls_of(r) == "fault"]
    out: dict[str, Any] = {"classes": {c: sum(cls_of(r) == c for r in ev) for c in
                                       ("normal", "fault", "legit_ev", "legit_noev", "repair", "integrity")},
                           "quiet_normal_days": len(quiet), "budgets": {}}
    for b, h in holds.items():
        e: dict[str, Any] = {}
        k = sum(h(r) for r in normal)
        e["normal_false_holds"] = [k, len(normal), cp(k, len(normal))]
        kq = sum(h(r) for r in quiet)
        e["quiet_false_holds"] = [kq, len(quiet), cp(kq, len(quiet))]
        kf = sum(h(r) for r in faults)
        e["fault_days"] = [kf, len(faults), cp(kf, len(faults))]
        fam: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        sev: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        eps: dict[tuple[int, int], list[Any]] = {}
        for r in faults:
            x = h(r)
            for f in r["fam"] & set(ML_FAMILIES):
                fam[f][0] += x
                fam[f][1] += 1
            sb = "<10" if r["n_ids"] < 10 else ("10-49" if r["n_ids"] < 50 else ">=50")
            sev[sb][0] += x
            sev[sb][1] += 1
            for ep, (kind, d0, _n) in r["ep"].items():
                if kind in ML_FAMILIES:
                    c = eps.setdefault((r["seed"], ep), [kind, None])
                    if x and c[1] is None:
                        c[1] = r["day"] - d0
        e["day_recall"] = {f: [a, m, cp(a, m)] for f, (a, m) in sorted(fam.items())}
        e["severity_recall"] = {f: [a, m] for f, (a, m) in sorted(sev.items())}
        ek: dict[str, list[Any]] = defaultdict(list)
        for kind, dl in eps.values():
            ek[kind].append(dl)
        e["episode_recall"] = {kk: {"caught": sum(x is not None for x in v), "n": len(v),
                                    "median_delay_days": (float(np.median([x for x in v if x is not None]))
                                                          if any(x is not None for x in v) else None)}
                               for kk, v in sorted(ek.items())}
        for c in ("legit_ev", "legit_noev", "repair"):
            g = [r for r in ev if cls_of(r) == c]
            e[c] = [sum(h(r) for r in g), len(g)]
        out["budgets"][b] = e
    return out


def summarize(recs: list[dict[str, Any]], modes: set[str], split_from: int,
              only: set[int] | None = None) -> dict[str, Any]:
    res: dict[str, Any] = {}
    ev = [r for r in recs if r["day"] >= split_from and (only is None or r["seed"] in only)]
    if "stream" in modes:
        cal = [r for r in recs if r["split"] == "calibration" and cls_of(r) == "normal" and not r["abstain"]]
        calh = {k: np.array([r["scores"][k] for r in cal]) for k in bank.COMBINED}
        for r in recs:
            if not r["abstain"]:
                r["scores"]["combined"] = bank.combine(calh, r["scores"])
                r["scores"]["policy"] = r["scores"]["combined"] + (1000.0 if r["rule"] else 0.0)
        allcal = [r for r in recs if r["split"] == "calibration"]
        th = {k: {str(b): float(np.quantile([r["scores"][k] for r in allcal], 1 - b, method="higher"))
                  for b in BUDGETS} for k in ("combined", "policy")}
        res["stream"] = {k: metrics(ev, {b: (lambda r, k=k, b=b: bool(r["scores"][k] > th[k][b])) for b in th[k]})
                         for k in ("combined", "policy")}
        need: dict[str, Any] = {}
        ns = sorted((r["scores"]["policy"] for r in ev if cls_of(r) == "normal"), reverse=True)
        fs = sorted((r["scores"]["policy"] for r in ev if cls_of(r) == "fault"), reverse=True)
        for rc in RECALLS:
            t = fs[min(len(fs) - 1, int(np.ceil(rc * len(fs))) - 1)]
            need[str(rc)] = sum(x >= t for x in ns) / max(1, len(ns))
        res["stream"]["normal_hold_rate_at_recall_policy"] = need
    if "live" in modes:
        lv = [r for r in ev if "live" in r]
        res["live"] = {
            "served": metrics(lv, {str(b): (lambda r, b=b: bool(r["live"]["hold"][str(b)])) for b in BUDGETS}),
            "policy": metrics(lv, {str(b): (lambda r, b=b: bool(r["live"]["hold"][str(b)] or r["rule"]))
                                   for b in BUDGETS}),
            "router": metrics(lv, {"router": lambda r: bool(r["live"]["router_hold"])})}
    return res


def line(label: str, m: dict[str, Any], b: str = "0.01") -> str:
    e = m["budgets"][b]
    g = e["episode_recall"].get("gradual", {})
    return (f"{label:16s} fault {e['fault_days'][0]}/{e['fault_days'][1]} "
            f"normal FH {e['normal_false_holds'][0]}/{e['normal_false_holds'][1]} "
            f"quiet FH {e['quiet_false_holds'][0]}/{e['quiet_false_holds'][1]} "
            f"gradual {e['day_recall'].get('gradual', ['-', '-'])[:2]} ep {g.get('caught')}/{g.get('n')} "
            f"mass {e['day_recall'].get('mass_status', ['-', '-'])[:2]} legit {e['legit_ev']}/{e['legit_noev']} "
            f"repair {e['repair']}")


def main(which: str, out: str, modes: set[str]) -> None:
    if which == "fresh":  # F11 and F15 draw: seeds checked against the committed hash (docs/evidence/f11-f15-fresh-commitment.txt)
        from freeze_detector import OUT, detector_hash
        if json.loads(OUT.read_text())["detector_hash"] != detector_hash():
            sys.exit("refused: detector is not frozen")
        text = (ROOT / "var/hidden/f11f15-seeds.json").read_text()
        want = (ROOT / "docs/evidence/f11-f15-fresh-commitment.txt").read_text().split()[1]
        if hashlib.sha256(text.encode()).hexdigest() != want:
            sys.exit("seed list does not match the committed hash: refused")
        cfgs = [make(d["seed"], d["variant"], d["population"]) for d in json.loads(text)]
    elif which == "hidden":
        from freeze_detector import OUT, detector_hash
        from hidden_seed_reveal import configs
        if json.loads(OUT.read_text())["detector_hash"] != detector_hash():
            sys.exit("refused: detector is not frozen")
        cfgs = configs()  # checks the secret against the committed hash
    else:
        cfgs = TUNING
    allow(cfgs)
    recs: list[dict[str, Any]] = []
    by_cfg: list[list[dict[str, Any]]] = []
    blocked: list[dict[str, str]] = []
    for n, c in enumerate(cfgs):
        try:
            by_cfg.append(run(n, c, modes))
        except KeyError as e:  # generator defect (Amendment 1): the config is reported as blocked, not replaced
            blocked.append({"config_index": str(n), "digest": c.digest(), "error": repr(e)})
            continue
        recs += by_cfg[-1]
    res = summarize(recs, modes, FIRST_EVAL)
    only = {int(x) for x in os.environ.get("RETUNE_ONLY", "").split(",") if x}  # config indices to report apart
    if only:  # pooled thresholds stay those of all configs
        res["subset"] = summarize(recs, modes, FIRST_EVAL, only)
    res["meta"] = {"warmup_feature_days_different_from_stream": [r[0].get("warm_diff") for r in by_cfg],
                   "blocked_configs": blocked, "which": which, "n_configs": len(cfgs), "eval_days": f"{FIRST_EVAL}-729",
                   "config_digests": [c.digest() for c in cfgs],
                   "detector_hash": __import__("freeze_detector").detector_hash()}
    Path(out).write_text(json.dumps(res, indent=1, default=list))
    for part, top in (("", {k: v for k, v in res.items() if k != "subset"}), ("subset ", res.get("subset", {}))):
        for mode, d in top.items():
            if mode == "meta":
                continue
            for k, m in d.items():
                if isinstance(m, dict) and "budgets" in m:
                    print(line(f"{part}{mode}/{k}", m, "router" if "router" in m["budgets"] else "0.01"))
    print(res["meta"]["detector_hash"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], set((sys.argv[3] if len(sys.argv) > 3 else "stream").split(",")))
