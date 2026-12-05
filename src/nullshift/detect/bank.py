"""Detector bank (ML-02..ML-06). Detectors only score or recommend a hold. None can release."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

import numpy as np
from sklearn.ensemble import IsolationForest  # type: ignore[import-untyped]

from nullshift.detect import plans
from nullshift.detect.features import NAMES, Extractor
from nullshift.twin.feed import ObservedDay
from nullshift.twin.policy import POLICY_VERSION

MODEL_VERSION = "detect-1"
BANK_FEATS = ("n_title", "n_dept", "n_mgr", "n_status", "n_priv", "n_orphan", "n_cycle", "n_unseen",
              "n_cross_mgr", "n_rem", "n_add", "n_rare_dept", "n_rare_title", "n_chg")
MIN_HISTORY = 60  # days of history before the model may score (ML-09)
MIN_CONTEXT = 8  # days per calendar context


def context(iso: str) -> str:
    d = date.fromisoformat(iso)
    return "weekend" if d.weekday() >= 5 else ("mon" if d.weekday() == 0 else "weekday")


def _tail(hist: np.ndarray, x: float) -> float:
    """Conservative empirical tail score: -log of (1 + #hist >= x)/(n+1). Saturates at log(n+1)."""
    return -math.log((1 + float((hist >= x).sum())) / (len(hist) + 1)) + 1e-3 * math.log1p(max(x, 0.0))


@dataclass
class Model:
    ctx: dict[str, dict[str, np.ndarray]] = field(default_factory=dict)  # context -> feature -> history
    all: dict[str, np.ndarray] = field(default_factory=dict)
    forest: IsolationForest | None = None
    n_days: int = 0
    cal: dict[str, np.ndarray] = field(default_factory=dict)  # detector -> calibration scores


def vec(f: dict[str, float]) -> np.ndarray:
    return np.log1p(np.array([f[n] for n in NAMES if n != "headcount"]))


def fit(days: list[tuple[str, dict[str, float]]], seed: int = 0) -> Model:
    """Fit on history rows of (date, features). Pure function of its input."""
    m = Model(n_days=len(days))
    by: dict[str, list[dict[str, float]]] = defaultdict(list)
    for iso, f in days:
        by[context(iso)].append(f)
    m.ctx = {c: {k: np.array([f[k] for f in fs]) for k in BANK_FEATS} for c, fs in by.items()}
    m.all = {k: np.array([f[k] for _, f in days]) for k in BANK_FEATS}
    m.forest = IsolationForest(n_estimators=200, random_state=seed).fit(np.array([vec(f) for _, f in days]))
    return m


def score_raw(m: Model, iso: str, f: dict[str, float]) -> dict[str, float]:
    c = context(iso)
    h = m.ctx.get(c)
    pool = m.all if h is None or len(h["n_chg"]) < MIN_CONTEXT else h  # sparse context pools to all
    med = float(np.median(pool["n_chg"]))
    mad = max(1.4826 * float(np.median(np.abs(pool["n_chg"] - med))), 1.0)
    assert m.forest is not None
    s = {
        "count": f["n_chg"],
        "rate": f["n_chg"] / f["headcount"],
        "seasonal": (f["n_chg"] - med) / mad,
        "designation": f["n_title"] / f["headcount"],
        "bank": float(np.mean(sorted((_tail(pool[k], f[k]) for k in BANK_FEATS), reverse=True)[:2])),  # K5
        "iforest": float(-m.forest.score_samples(vec(f).reshape(1, -1))[0]),
    }
    return s


@dataclass
class Decision:
    day: int
    scores: dict[str, float]
    abstain: bool
    explained: int  # ids removed from scoring because a plan digest matched them
    reasons: list[dict[str, Any]] = field(default_factory=list)
    versions: dict[str, str] = field(default_factory=lambda: {"model": MODEL_VERSION, "policy": POLICY_VERSION})


def reasons(m: Model, f: dict[str, float]) -> list[dict[str, Any]]:
    """Expected versus observed per feature, largest tail first (ML-07). Same scoring as `bank`."""
    out: list[dict[str, Any]] = [{"feature": k, "observed": f[k], "history_p95": float(np.quantile(m.all[k], 0.95)),
            "tail": _tail(m.all[k], f[k])} for k in BANK_FEATS]
    return sorted((o for o in out if o["observed"] > o["history_p95"]), key=lambda o: -float(o["tail"]))[:3]


class Stream:
    """Causal day-by-day scoring. `step` returns raw scores. CUSUM resets after an alarm."""

    CUSUM_K, CUSUM_H = 0.5, 6.0

    def __init__(self, model: Model | None = None) -> None:
        self.ex = Extractor()
        self.model = model
        self.hist: list[tuple[str, dict[str, float]]] = []
        self.cus = 0.0
        self.prev: dict[str, dict[str, Any]] = {}

    def features(self, od: ObservedDay) -> tuple[dict[str, float], int]:
        ids = plans.explained(od, self.prev)
        od2 = replace(od, changes={i: v for i, v in od.changes.items() if i not in ids})
        f = self.ex.step(od2)
        self.prev = od.rows
        return f, len(ids)

    def step(self, od: ObservedDay) -> Decision:
        f, n_expl = self.features(od)
        if self.model is None or self.model.n_days < MIN_HISTORY:
            self.hist.append((od.date, f))
            return Decision(od.day, {}, True, n_expl)  # thin history: abstain, which means hold
        s = score_raw(self.model, od.date, f)
        # CUSUM on log change volume against the frozen history (slow drift, ML-04)
        h = np.log1p(self.model.all["n_chg"])
        z = (math.log1p(f["n_chg"]) - float(h.mean())) / max(float(h.std()), 0.25)
        self.cus = max(0.0, self.cus + z - self.CUSUM_K)
        s["cusum"] = self.cus
        if self.cus > self.CUSUM_H:
            self.cus = 0.0
        return Decision(od.day, s, False, n_expl, reasons(self.model, f))


COMBINED = ("bank", "iforest", "designation", "seasonal")  # K2


def combine(cal: dict[str, np.ndarray], s: dict[str, float]) -> float:
    """Combined rule: max over detectors of the conservative tail score on clean calibration days.
    A rank score, not a probability of corruption (ML-06)."""
    return max(_tail(cal[k], s[k]) for k in COMBINED)
