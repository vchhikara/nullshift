"""Evidence record for one held batch (SRE-04, ML-07, ML-08). Stored in `assessment.evidence`.
The detector only recommends. This record shows a person what was observed and what was expected."""
from __future__ import annotations

from typing import Any

import numpy as np

from nullshift.detect import bank
from nullshift.detect.calendar import context
from nullshift.review import labels
from nullshift.training.artifact import Loaded

NO_REASON = labels.NO_REASON


def pool(m: bank.Model, iso: str) -> dict[str, np.ndarray]:
    """History of the same weekday context as the score. Sparse context pools to all days (like score_raw)."""
    h = m.ctx.get(context(iso))
    return m.all if h is None or len(h["n_chg"]) < bank.MIN_CONTEXT else h


def reasons(m: bank.Model, iso: str, f: dict[str, float]) -> list[dict[str, Any]]:
    """Features above the p95 of the score's own weekday context, largest tail first. Max 3."""
    p = pool(m, iso)
    out: list[dict[str, Any]] = [{"feature": k, "observed": f[k], "history_p95": float(np.quantile(p[k], 0.95)),
            "tail": bank._tail(p[k], f[k]), "context": context(iso)} for k in bank.BANK_FEATS]
    return sorted((o for o in out if o["observed"] > o["history_p95"]), key=lambda o: -float(o["tail"]))[:3]


def build(m: Loaded, iso: str, f: dict[str, float], *, changes: list[dict[str, Any]],
          impact: dict[str, Any], plans: list[dict[str, Any]], budget: float = 0.01) -> dict[str, Any]:
    hist = pool(m.model, iso)
    reasons_ = reasons(m.model, iso, f)
    return {
        "date": iso, "features": {k: float(v) for k, v in f.items()},
        "expected": {k: {"median": float(np.median(hist[k])),
                         "p95": float(np.quantile(hist[k], 0.95))} for k in bank.BANK_FEATS},
        "reasons": reasons_, "reasons_note": "" if reasons_ else NO_REASON,
        "score": m.score(iso, f), "threshold": m.thresholds[str(budget)], "budget": budget,
        "hold": m.hold(iso, f, budget),
        "uncertainty": {"history_days": m.model.n_days, "calibration_days": len(m.cal_rows),
                        "abstain": m.model.n_days < bank.MIN_HISTORY,
                        "note": "rank score from calibration days, not a probability"},
        "impact": impact, "authorization": {"plans": plans},
        "changes": changes, "model": m.meta["digest"],
    }
