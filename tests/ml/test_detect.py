"""Detector tests (ML-01, ML-03, ML-06, ML-09). Fixtures are small hand-made days."""
from __future__ import annotations

import ast
import pathlib
from typing import Any

import numpy as np

from nullshift.detect import bank, plans
from nullshift.detect.features import Extractor, digest
from nullshift.twin.feed import ObservedDay

ROOT = pathlib.Path(__file__).resolve().parents[2] / "src/nullshift"


def row(i: str, dept: str = "D1", title: str = "Engineer L2", mgr: str | None = "M", **kw: Any) -> dict[str, Any]:
    return {"id": i, "status": "active", "manager_id": mgr, "department": dept, "title": title,
            "privileged": False, **kw}


def day(n: int, rows: dict[str, Any], changes: dict[str, Any], plans_: list[Any] | None = None,
        split: str = "train") -> ObservedDay:
    return ObservedDay(n, f"2024-01-{n + 1:02d}", split, rows, changes, plans_ or [])


def base() -> dict[str, Any]:
    r = {"M": row("M", mgr=None, title="Engineer L4")}
    r.update({f"E{k}": row(f"E{k}") for k in range(10)})
    return r


def test_detect_modules_never_import_truth_or_scenario() -> None:
    for pkg in ("detect", "impact"):
        for f in (ROOT / pkg).rglob("*.py"):
            for n in ast.walk(ast.parse(f.read_text())):
                mods = [n.module or ""] if isinstance(n, ast.ImportFrom) else (
                    [a.name for a in n.names] if isinstance(n, ast.Import) else [])
                assert not any(m.endswith(("truth", "scenario")) for m in mods), f


def test_features_golden_counts_and_exposure() -> None:
    ex = Extractor()
    r0 = base()
    ex.step(day(0, r0, {}))
    r1 = {k: dict(v) for k, v in r0.items()}
    for k in ("E1", "E2"):
        r1[k]["title"] = "Engineer L3"
    r1["E3"]["department"] = "D2"
    f = ex.step(day(1, r1, {k: r1[k] for k in ("E1", "E2", "E3")}))
    assert (f["n_chg"], f["n_title"], f["n_dept"], f["headcount"]) == (3, 2, 1, 11)
    assert f["conc_title"] == 2 / 3


def test_features_are_causal_a_future_day_cannot_change_today() -> None:
    r0 = base()
    r1 = {k: dict(v) for k, v in r0.items()}
    r1["E1"]["title"] = "Engineer L3"
    a = Extractor()
    a.step(day(0, r0, {}))
    fa = a.step(day(1, r1, {"E1": r1["E1"]}))
    b = Extractor()
    b.step(day(0, r0, {}))
    fb = b.step(day(1, r1, {"E1": r1["E1"]}))
    b.step(day(2, {}, {}))  # a later day exists in b only
    assert fa == fb


def test_unseen_category_and_orphan_delta() -> None:
    ex = Extractor()
    r0 = base()
    ex.step(day(0, r0, {}))
    r1 = {k: dict(v) for k, v in r0.items()}
    r1["E1"]["title"] = "Engineer L2-rev9"
    r1["E2"]["manager_id"] = "GHOST"
    f = ex.step(day(1, r1, {k: r1[k] for k in ("E1", "E2")}))
    assert f["n_unseen"] == 1 and f["n_orphan"] == 1
    f2 = ex.step(day(2, r1, {}))  # stuck state is not scored again
    assert f2["n_orphan"] == 0 and f2["n_chg"] == 0


def test_plan_match_removes_only_matched_ids() -> None:
    r0 = base()
    r1 = {k: dict(v) for k, v in r0.items()}
    for k in ("E1", "E2"):
        r1[k]["department"] = "D2"
    r1["E5"]["title"] = "Engineer L3"
    ch = {k: r1[k] for k in ("E1", "E2", "E5")}
    plan = [{"plan_id": "P1", "scope_digest": digest(["E1", "E2"]), "size": 2}]
    ids = plans.explained(day(1, r1, ch, plan), r0)
    assert ids == {"E1", "E2"}  # E5 stays scored
    bad = [{"plan_id": "P2", "scope_digest": digest(["E1", "E9"]), "size": 2}]
    assert plans.explained(day(1, r1, ch, bad), r0) == set()


def _hist(n: int, rng: np.random.Generator) -> list[tuple[str, dict[str, float]]]:
    from nullshift.detect.features import NAMES
    out = []
    for k in range(n):
        f = dict.fromkeys(NAMES, 0.0)
        f["headcount"] = 1000.0
        f["n_chg"] = float(rng.poisson(3))
        f["n_title"] = float(rng.poisson(1))
        out.append((f"2024-01-{k % 28 + 1:02d}", f))
    return out


def test_rank_saturation_and_zero_mad_do_not_crash() -> None:
    rng = np.random.default_rng(0)
    h = _hist(100, rng)
    for _, f in h:
        f["n_chg"] = 0.0  # zero MAD
    m = bank.fit(h)
    s1 = bank.score_raw(m, "2024-01-05", {**h[0][1], "n_chg": 50.0, "n_title": 50.0})
    s2 = bank.score_raw(m, "2024-01-05", {**h[0][1], "n_chg": 500.0, "n_title": 500.0})
    assert abs(s1["bank"] - s2["bank"]) < 0.02  # both saturate at log(n+1), tie-break only
    assert s1["bank"] > 4.0  # log(101)


def test_thin_history_abstains_and_abstain_means_hold() -> None:
    st = bank.Stream()
    r0 = base()
    d = st.step(day(0, r0, {}))
    assert d.abstain and d.scores == {}  # no fabricated score, caller holds


def test_cusum_resets_after_alarm_and_detects_slow_drift() -> None:
    rng = np.random.default_rng(1)
    m = bank.fit(_hist(150, rng))
    st = bank.Stream(m)
    r0 = base()
    st.step(day(0, r0, {}))
    peaks = []
    for k in range(1, 15):  # small but persistent excess volume
        r = {kk: dict(v) for kk, v in r0.items()}
        ch = {}
        for j in range(8):
            r[f"E{j}"]["title"] = f"Engineer L{3 + k % 2}"
            ch[f"E{j}"] = r[f"E{j}"]
        d = st.step(day(k, r, ch, split="development"))
        peaks.append(d.scores["cusum"])
        r0 = r
    assert max(peaks) > bank.Stream.CUSUM_H and st.cus < max(peaks)


def test_detector_files_match_the_freeze_when_frozen() -> None:
    import json
    import sys
    sys.path.insert(0, str(ROOT.parents[1] / "scripts"))
    from freeze_detector import OUT, detector_hash
    if OUT.exists():
        assert json.loads(OUT.read_text())["detector_hash"] == detector_hash(), \
            "detector changed after freeze: add a dated decision and re-freeze with --again"


def test_explanation_names_the_injected_feature_and_versions() -> None:
    rng = np.random.default_rng(2)
    m = bank.fit(_hist(150, rng))
    st = bank.Stream(m)
    r0 = base()
    st.step(day(0, r0, {}))
    r1 = {k: dict(v) for k, v in r0.items()}
    for j in range(10):
        r1[f"E{j}"]["title"] = "Engineer L3"
    d = st.step(day(1, r1, {k: r1[k] for k in r1 if k != "M"}, split="development"))
    assert d.reasons and d.reasons[0]["feature"] in ("n_title", "n_chg")
    assert d.reasons[0]["observed"] == 10 and d.versions["model"] == bank.MODEL_VERSION
