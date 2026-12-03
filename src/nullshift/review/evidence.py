"""Evidence record for one held batch (SRE-04, ML-07, ML-08). Stored in `assessment.evidence`.
The detector only recommends. This record shows a person what was observed and what was expected."""
from __future__ import annotations

from typing import Any

import numpy as np

from nullshift.detect import bank
from nullshift.training.artifact import Loaded


def build(m: Loaded, iso: str, f: dict[str, float], *, changes: list[dict[str, Any]],
          impact: dict[str, Any], plans: list[dict[str, Any]], budget: float = 0.01) -> dict[str, Any]:
    hist = m.model.all
    return {
        "date": iso, "features": {k: float(v) for k, v in f.items()},
        "expected": {k: {"median": float(np.median(hist[k])),
                         "p95": float(np.quantile(hist[k], 0.95))} for k in bank.BANK_FEATS},
        "reasons": bank.reasons(m.model, f),
        "score": m.score(iso, f), "threshold": m.thresholds[str(budget)], "budget": budget,
        "hold": m.hold(iso, f, budget),
        "uncertainty": {"history_days": m.model.n_days, "calibration_days": len(m.cal_rows),
                        "abstain": m.model.n_days < bank.MIN_HISTORY,
                        "note": "rank score from calibration days, not a probability"},
        "impact": impact, "authorization": {"plans": plans},
        "changes": changes, "model": m.meta["digest"],
    }
