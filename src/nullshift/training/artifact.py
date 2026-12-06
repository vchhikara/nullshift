"""Model artifact (OPSML-01, OPSML-04, closes M3 correction 1).

An artifact is canonical JSON. It is never a pickle, so loading it cannot run code. It pins every
fit input: training rows, forest seed and tree count, calibration rows and scores, per-budget
thresholds, library versions, the detector hash, the feature schema and a score fingerprint.
`load` checks the digest, refits, and refuses when anything differs.
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import sklearn  # type: ignore[import-untyped]

from nullshift.detect import bank
from nullshift.detect.calendar import CALENDAR_VERSION
from nullshift.detect.features import NAMES
from nullshift.twin.policy import POLICY_VERSION

SCHEMA = "art-1"
BUDGETS = (0.005, 0.01, 0.02, 0.05)
FREEZE = Path(__file__).resolve().parents[3] / "docs" / "evidence" / "detect" / "freeze.json"
TOL = 1e-9  # numeric tolerance for the refit comparison
Rows = list[tuple[str, dict[str, float]]]
KEYS = {"schema", "feature_version", "policy_version", "model_version", "detector_hash", "libs",
        "params", "train", "cal", "cal_scores", "thresholds", "anchor_n", "anchor_cal_n", "anchor_digest",
        "fingerprint"}


ROUTER_FAMILIES = ("bulk_designation", "correlated_org", "privileged_exposure", "mass_status", "mapping_change")
# Family router v1 (PLAN 2026-12-06). A check fires when the day's p-value against the calibration normals is
# <= alpha, p = (1 + count(cal >= x)) / (n + 1). Rates come from scripts/router_analyze.py (13 tuning configs,
# leave-one-config-out margin, live-path features). Graph corruption has no check here: it is the integrity rule (`rule` argument).
ROUTER_V1: dict[str, Any] = {"version": 1, "checks": {
    "bulk_designation": {"signal": "n_title", "alpha": 4 / 151},
    "correlated_org": {"signal": "n_dept", "alpha": 8 / 151},
    "privileged_exposure": {"signal": "score", "alpha": 1 / 151},
    "mass_status": {"signal": "n_status", "alpha": 3 / 151},
    "mapping_change": {"signal": "n_unseen", "alpha": 1 / 151}}}
# Version 2 (owner order 2026-12-06, PLAN decisions): each check names its family, and privileged_exposure gets a
# second, independent check on n_priv. On the tuning days the shared score of that family sits at the lowest
# possible p (1/151), so its margin is censored. n_priv has a measured spread: rate 12/151 = loosest tuning
# fault p (10/151) plus the leave-one-config-out margin (2/151).
ROUTER_V2: dict[str, Any] = {"version": 2, "checks": {
    **{k: {**c, "family": k} for k, c in ROUTER_V1["checks"].items()},
    "privileged_exposure_n_priv": {"signal": "n_priv", "alpha": 12 / 151, "family": "privileged_exposure"}}}


class ArtifactRejected(Exception):
    """The artifact is tampered, unknown, stale or not reproducible. It must not score."""


def feature_version() -> str:
    text = "|".join(NAMES) + "#" + "|".join(bank.BANK_FEATS) + "#" + "|".join(bank.COMBINED) + "#" + CALENDAR_VERSION
    return "f-" + hashlib.sha256(text.encode()).hexdigest()[:16]


def detector_hash() -> str:
    return str(json.loads(FREEZE.read_text())["detector_hash"])


def libs() -> dict[str, str]:
    return {"numpy": np.__version__, "sklearn": sklearn.__version__,
            "python": platform.python_version()}


def _enc(rows: Rows) -> list[list[Any]]:
    return [[iso, [float(f[n]) for n in NAMES]] for iso, f in rows]


def _dec(enc: list[list[Any]]) -> Rows:
    return [(str(iso), dict(zip(NAMES, map(float, v), strict=True))) for iso, v in enc]


def _anchor_digest(train: Rows, cal: Rows, a: int, ac: int) -> str:
    """Digest of the protected anchor: the first `a` training rows and first `ac` calibration rows."""
    return hashlib.sha256(json.dumps([_enc(train[:a]), _enc(cal[:ac])]).encode()).hexdigest()


def _fingerprint(m: bank.Model, train: Rows) -> list[float]:
    assert m.forest is not None
    x = np.array([bank.vec(f) for _, f in train[:25]])
    return [float(v) for v in -m.forest.score_samples(x)]


def _calibrate(m: bank.Model, cal: Rows) -> tuple[dict[str, list[float]], dict[str, float]]:
    raw = [bank.score_raw(m, iso, f) for iso, f in cal]
    calh = {k: np.array([s[k] for s in raw]) for k in bank.COMBINED}
    comb = [bank.combine(calh, s) for s in raw]
    th = {str(b): float(np.quantile(comb, 1 - b, method="higher")) for b in BUDGETS}
    return {k: [float(v) for v in calh[k]] for k in bank.COMBINED}, th


def _combined(cal_scores: dict[str, list[float]]) -> list[float]:
    calh = {k: np.array(v) for k, v in cal_scores.items()}
    return [bank.combine(calh, {k: float(calh[k][i]) for k in bank.COMBINED}) for i in range(len(calh["bank"]))]


def _cuts(router: dict[str, Any], cal: Rows, cal_scores: dict[str, list[float]]) -> dict[str, float]:
    """Fire when signal > cut. cut is the m-th largest calibration value, m = ceil(alpha (n+1)) - 1, at least 0.
    Rounding goes toward more holds: a check never gets stricter than its rate, and with few calibration
    days the smallest rate the data allows (above every calibration normal) applies."""
    n, comb, cuts = len(cal), _combined(cal_scores), {}
    for name, c in router["checks"].items():
        vals = comb if c["signal"] == "score" else [f[c["signal"]] for _, f in cal]
        m = max(0, math.ceil(c["alpha"] * (n + 1) - 1e-9) - 1)
        cuts[name] = min(vals) - 1.0 if m >= n else float(sorted(vals, reverse=True)[m])
    return cuts


def _check_router(r: Any) -> None:
    ok = (isinstance(r, dict) and set(r) >= {"version", "checks", "cuts"} and r["version"] in (1, 2)
          and all(c["signal"] in ("score", *NAMES) and 0 < c["alpha"] <= 1 for c in r["checks"].values())
          and (set(r["checks"]) <= set(ROUTER_FAMILIES) if r["version"] == 1
               else all(c.get("family") in ROUTER_FAMILIES for c in r["checks"].values())))
    if not ok:
        raise ArtifactRejected("unknown router")


def build(train: Rows, cal: Rows, seed: int = 0, anchor_n: int | None = None,
          anchor_cal_n: int | None = None, shape: str = "offline",
          router: dict[str, Any] | None = ROUTER_V2) -> bytes:
    """Fit once and return canonical JSON bytes. The leading `anchor_n` train rows and
    `anchor_cal_n` calibration rows are the protected anchor (default: all rows)."""
    m = bank.fit(train, seed)
    assert m.forest is not None
    cal_scores, th = _calibrate(m, cal)
    a = len(train) if anchor_n is None else anchor_n
    ac = len(cal) if anchor_cal_n is None else anchor_cal_n
    params: dict[str, Any] = {"seed": seed, "n_estimators": int(m.forest.n_estimators),
                              "budgets": list(BUDGETS), "min_history": bank.MIN_HISTORY,
                              "feature_shape": shape}  # "live": features came from the saved-state path
    if router is not None:  # no key: the old budget rule
        params["router"] = {**router, "cuts": _cuts(router, cal, cal_scores)}
    doc = {"schema": SCHEMA, "feature_version": feature_version(), "policy_version": POLICY_VERSION,
           "model_version": bank.MODEL_VERSION, "detector_hash": detector_hash(), "libs": libs(),
           "params": params,
           "train": _enc(train), "cal": _enc(cal), "cal_scores": cal_scores, "thresholds": th,
           "anchor_n": a, "anchor_cal_n": ac, "anchor_digest": _anchor_digest(train, cal, a, ac),
           "fingerprint": _fingerprint(m, train)}
    return json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()


def header(data: bytes) -> dict[str, Any]:
    """Versions only, without a refit. For registration. Not a trust decision."""
    doc = json.loads(data)
    return {k: doc[k] for k in ("feature_version", "policy_version", "model_version")}


@dataclass(frozen=True)
class Loaded:
    model: bank.Model
    cal: dict[str, np.ndarray]
    thresholds: dict[str, float]
    train: Rows
    cal_rows: Rows
    anchor_n: int
    anchor_cal_n: int
    meta: dict[str, Any]
    router: dict[str, Any] | None = None

    def score(self, iso: str, f: dict[str, float]) -> float:
        return bank.combine(self.cal, bank.score_raw(self.model, iso, f))

    def route(self, iso: str, f: dict[str, float], rule: bool = False) -> list[str]:
        """Every family check runs. Return the names that fired (for the trainer-only audit log).
        `rule`: the integrity rule fired (graph corruption)."""
        if self.router is None:
            return []
        fired = []
        for name, c in self.router["checks"].items():
            cut = self.router["cuts"][name]
            x = self.score(iso, f) if c["signal"] == "score" else f[c["signal"]]
            if x > cut:
                fired.append(name)
        return fired + (["graph_corruption"] if rule else [])

    def hold(self, iso: str, f: dict[str, float], budget: float = 0.01, rule: bool = False) -> bool:
        """Serving rule. Thin history holds (ML-09). Any fired family check holds (router), and with no router
        the budget threshold decides. A detector never releases."""
        if self.model.n_days < bank.MIN_HISTORY:
            return True
        if self.router is not None:
            return bool(self.route(iso, f, rule))
        return self.score(iso, f) > self.thresholds[str(budget)]


def load(data: bytes, digest: str) -> Loaded:
    if hashlib.sha256(data).hexdigest() != digest:
        raise ArtifactRejected("digest mismatch")
    try:
        d = json.loads(data)
        if set(d) != KEYS or d["schema"] != SCHEMA:
            raise ArtifactRejected("unknown fields or schema")
        for k, now in (("feature_version", feature_version()), ("policy_version", POLICY_VERSION),
                       ("model_version", bank.MODEL_VERSION), ("detector_hash", detector_hash()),
                       ("libs", libs())):
            if d[k] != now:
                raise ArtifactRejected(f"{k} differs from the running code")
        train, cal = _dec(d["train"]), _dec(d["cal"])
        if _anchor_digest(train, cal, d["anchor_n"], d["anchor_cal_n"]) != d["anchor_digest"]:
            raise ArtifactRejected("anchor rows changed")
        m = bank.fit(train, int(d["params"]["seed"]))
        m.n_days = len({iso for iso, _ in train})  # F13: the 60-day minimum counts distinct days, not rows
        assert m.forest is not None
        if m.forest.n_estimators != d["params"]["n_estimators"]:
            raise ArtifactRejected("tree count differs")
        cal_scores, th = _calibrate(m, cal)
        rt = d["params"].get("router")
        if rt is not None:
            _check_router(rt)
            cuts = _cuts(rt, cal, cal_scores)
            if list(cuts) != list(rt["cuts"]) or any(abs(cuts[k] - rt["cuts"][k]) > TOL for k in cuts):
                raise ArtifactRejected("refit does not reproduce the router cuts")
        same = (np.allclose(_fingerprint(m, train), d["fingerprint"], atol=TOL, rtol=0)
                and all(np.allclose(cal_scores[k], d["cal_scores"][k], atol=TOL, rtol=0)
                        for k in bank.COMBINED)
                and all(abs(th[k] - d["thresholds"][k]) <= TOL for k in th))
        if not same or list(th) != list(d["thresholds"]):
            raise ArtifactRejected("refit does not reproduce the pinned scores or thresholds")
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise ArtifactRejected(f"malformed artifact: {type(e).__name__}") from e
    return Loaded(m, {k: np.array(v) for k, v in d["cal_scores"].items()}, th, train, cal,
                  int(d["anchor_n"]), int(d["anchor_cal_n"]), {"params": d["params"], "digest": digest},
                  d["params"].get("router"))
