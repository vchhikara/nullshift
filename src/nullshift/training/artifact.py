"""Model artifact (OPSML-01, OPSML-04, closes M3 correction 1).

An artifact is canonical JSON. It is never a pickle, so loading it cannot run code. It pins every
fit input: training rows, forest seed and tree count, calibration rows and scores, per-budget
thresholds, library versions, the detector hash, the feature schema and a score fingerprint.
`load` checks the digest, refits, and refuses when anything differs.
"""
from __future__ import annotations

import hashlib
import json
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


def build(train: Rows, cal: Rows, seed: int = 0, anchor_n: int | None = None,
          anchor_cal_n: int | None = None, shape: str = "offline") -> bytes:
    """Fit once and return canonical JSON bytes. The leading `anchor_n` train rows and
    `anchor_cal_n` calibration rows are the protected anchor (default: all rows)."""
    m = bank.fit(train, seed)
    assert m.forest is not None
    cal_scores, th = _calibrate(m, cal)
    a = len(train) if anchor_n is None else anchor_n
    ac = len(cal) if anchor_cal_n is None else anchor_cal_n
    doc = {"schema": SCHEMA, "feature_version": feature_version(), "policy_version": POLICY_VERSION,
           "model_version": bank.MODEL_VERSION, "detector_hash": detector_hash(), "libs": libs(),
           "params": {"seed": seed, "n_estimators": int(m.forest.n_estimators),
                      "budgets": list(BUDGETS), "min_history": bank.MIN_HISTORY,
                      "feature_shape": shape},  # "live": features came from the saved-state path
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

    def score(self, iso: str, f: dict[str, float]) -> float:
        return bank.combine(self.cal, bank.score_raw(self.model, iso, f))

    def hold(self, iso: str, f: dict[str, float], budget: float = 0.01) -> bool:
        """Serving rule. Thin history holds (ML-09). A detector never releases."""
        if self.model.n_days < bank.MIN_HISTORY:
            return True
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
        same = (np.allclose(_fingerprint(m, train), d["fingerprint"], atol=TOL, rtol=0)
                and all(np.allclose(cal_scores[k], d["cal_scores"][k], atol=TOL, rtol=0)
                        for k in bank.COMBINED)
                and all(abs(th[k] - d["thresholds"][k]) <= TOL for k in th))
        if not same or list(th) != list(d["thresholds"]):
            raise ArtifactRejected("refit does not reproduce the pinned scores or thresholds")
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise ArtifactRejected(f"malformed artifact: {type(e).__name__}") from e
    return Loaded(m, {k: np.array(v) for k, v in d["cal_scores"].items()}, th, train, cal,
                  int(d["anchor_n"]), int(d["anchor_cal_n"]), {"params": d["params"], "digest": digest})
