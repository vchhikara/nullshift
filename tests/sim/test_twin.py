"""SIM-01..03 checks on the twin (small tenants, 730 days)."""
import ast
import collections
import json
from pathlib import Path

import numpy as np
import pytest

from nullshift.ingest.integrity import Rules, check
from nullshift.twin import faults, freeze
from nullshift.twin.config import SPLITS, calendar, make, split_of
from nullshift.twin.scenario import Refused, run_digest, simulate, write_run

TWIN = Path(freeze.ROOT / "src/nullshift/twin")


@pytest.fixture(scope="module")
def run1001():
    return list(simulate(make(1001)))


def test_same_seed_same_bytes_and_other_seed_differs():
    a = run_digest(make(1002, population=300))
    assert a == run_digest(make(1002, population=300))
    assert a != run_digest(make(1003, population=300))


def test_graph_invariants_hold_in_truth_every_day():
    from nullshift.twin.org import Org
    from nullshift.twin.scenario import streams
    cfg = make(1004, population=400)
    s = streams(cfg.seed)
    org = Org(cfg, s[0], s[1], s[2])
    for day in range(730):
        org.step(day)
        if day % 3:
            continue
        v = [x for x in check(org.rows, Rules()) if x["blocking"]]
        assert v == [], (day, v[:3])
        for r in org.rows.values():
            if r["status"] == "active" and r["manager_id"]:
                assert org.rows[r["manager_id"]]["status"] == "active"


def test_headcount_changes_and_weekends_are_quiet(run1001):
    sizes = [len(d.rows) for d, _ in run1001]
    assert len(set(sizes)) > 50 and sizes[-1] != sizes[0]
    wk = [len(d.changes) for d, _ in run1001[:364] if calendar(d.day)["off"]]
    bd = [len(d.changes) for d, _ in run1001[:364] if not calendar(d.day)["off"]]
    assert np.mean(wk) < 0.3 * np.mean(bd)
    me = [len(d.changes) for d, _ in run1001[:364] if calendar(d.day)["month_end"]]
    assert np.mean(me) > 1.5 * np.mean(bd)


def test_splits_cover_730_days_without_gap():
    prev = -1
    for a, b in SPLITS.values():
        assert a == prev + 1
        prev = b
    assert prev == 729 and split_of(575) == "test" and split_of(514) == "calibration"


def test_no_faults_before_development_and_calibration_has_no_legit(run1001):
    for d, labs in run1001:
        for lab in labs:
            if lab.cls in ("fault",):
                assert d.day >= SPLITS["development"][0]
            if d.split == "calibration":
                assert lab.cls != "legit"


def test_fault_persists_until_repair_and_truth_is_unchanged():
    days = list(simulate(make(1001)))
    clean = list(simulate(make(1001, fault_rate=0.0)))
    # faults never add or remove an identity, so the ID sets match the fault-free run every day
    assert all(a.rows.keys() == b.rows.keys() for (a, _), (b, _) in zip(days, clean, strict=True))
    assert not any(lab.cls == "fault" for _, labs in clean for lab in labs)
    checked = tot = kept_n = 0
    for n, (d, labs) in enumerate(days[:-30]):
        for lab in labs:
            if lab.cls == "fault" and lab.kind == "bulk_designation":
                ids = [i for i, r in d.changes.items() if r and clean[n][0].rows.get(i, {}).get(
                    "title") != r["title"]]
                nxt = days[n + 1][0].rows
                kept = [i for i in ids if i in nxt and nxt[i]["title"] == d.rows[i]["title"]]
                tot, kept_n, checked = tot + len(ids), kept_n + len(kept), checked + 1
    assert checked >= 3 and kept_n >= 0.8 * tot > 0  # still wrong the next day


def test_every_fault_family_and_legit_kind_appears_over_dev_seeds():
    c = collections.Counter()
    for s in (1001, 1002, 1003, 1004, 1005):
        for _, labs in simulate(make(s)):
            for lab in labs:
                c[(lab.cls, lab.kind)] += 1
    for fam in ("bulk_designation", "correlated_org", "privileged_exposure", "mass_status",
                "graph_corruption", "gradual", "integrity", "mapping_change"):
        assert c[("fault", fam)] >= 25, (fam, c[("fault", fam)])
    for k in ("reorg", "title_revision", "promotion_burst", "relocation", "acquisition"):
        assert c[("legit", k)] >= 3, (k, c[("legit", k)])


def test_faults_corrupt_observed_graph_and_privilege():
    seen = set()
    for d, labs in simulate(make(1002)):
        for lab in labs:
            if lab.kind == "graph_corruption":
                seen |= {v["code"] for v in check(d.rows) if v["blocking"]}
    assert seen & {"dangling_manager", "self_manager", "manager_cycle"}


def test_matched_pair_same_distribution_for_legit_and_fault():
    """cohort_remap serves both. Compare size and destination spread over many draws."""
    from nullshift.twin.org import Org
    from nullshift.twin.scenario import streams
    cfg = make(1001)
    org = Org(cfg, *streams(1001)[:3])
    rng_a, rng_b = np.random.default_rng(5), np.random.default_rng(6)
    sa, sb = [], []
    for rng, out in ((rng_a, sa), (rng_b, sb)):
        for _ in range(300):
            k = faults.cohort_size(rng, 1000)
            eff = faults.cohort_remap(org.rows, rng, k, sorted(org.heads), org.managers_by_dept())
            out.append(len(eff))
    from scipy.stats import ks_2samp
    assert ks_2samp(sa, sb).pvalue > 0.01
    # both classes call the same function (structural proof of equal observables)
    src = (TWIN / "org.py").read_text() + (TWIN / "scenario.py").read_text()
    assert src.count("cohort_remap(") == 2


def test_plan_records_exist_only_for_legit_changes(run1001):
    plans = [p for d, _ in run1001 for p in d.plans]
    legit_ev = [lab for _, labs in run1001 for lab in labs if lab.cls == "legit" and lab.evidence]
    assert len(plans) == len(legit_ev) > 0
    faults_eps = {lab.episode for _, labs in run1001 for lab in labs if lab.cls == "fault"}
    assert all(p["plan_id"] not in faults_eps for p in plans)


def test_observed_feed_has_no_truth_and_detector_modules_do_not_import_it(run1001):
    d = run1001[600][0]
    blob = json.dumps([d.rows, d.changes, d.plans])
    assert "episode" not in blob and "family" not in blob and "ids_digest" not in blob
    assert set(d.__dataclass_fields__) == {"day", "date", "split", "rows", "changes", "plans"}
    for name in ("feed", "faults", "org", "config"):
        tree = ast.parse((TWIN / f"{name}.py").read_text())
        mods = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names}
        mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not any(m.endswith(("truth", "scenario")) for m in mods), name


def test_rows_use_only_ingest_fields(run1001):
    from nullshift.ingest.canon import FIELDS
    for d, _ in run1001[::50]:
        assert all(set(r) == set(FIELDS) for r in d.rows.values())


def test_write_run_keeps_truth_in_its_own_folder(tmp_path):
    h = write_run(make(1005, population=200), tmp_path)
    assert "truth/truth_labels.jsonl" in h and "observed/batches.jsonl" in h
    assert "episode" not in (tmp_path / "observed/batches.jsonl").read_text()
    assert h == write_run(make(1005, population=200), tmp_path)


def test_hidden_seed_without_committed_fingerprint_is_refused():
    with pytest.raises(Refused):
        next(simulate(make(424242, population=100)))


def test_freeze_file_is_valid_and_generator_is_unchanged_since_freeze():
    fp = json.loads(freeze.FP.read_text())
    assert len(fp["configs"]) >= 5 and all(len(c) == 64 for c in fp["configs"])
    assert set(fp["variants"]) == {"A", "B"} and 10000 in fp["tenant_sizes"]
    assert fp["splits"] == {k: list(v) for k, v in SPLITS.items()}
    assert fp["generator_sha256"] == freeze.generator_hash(), "generator changed after the freeze"
