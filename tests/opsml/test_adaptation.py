"""OPSML-02, OPSML-03: legitimate drift, persistent corruption and label contamination, end to end
through the eligibility view, bounded adaptation, the shadow gate and rollback.

Data: development seed 1001, days 0-574 (train 0-299, calibration 300-399, adaptation 400-514,
protected evaluation 515-574). No test split and no hidden config. The evaluation window is also
the protected severe-case set, so this proves the mechanism on a fixture, not a generalization."""
import hashlib

import pytest
from rig import Rig

from conftest import World, connect
from nullshift.training import artifact, eligibility
from nullshift.training.artifact import Loaded, Rows
from nullshift.training.shadow import Day as SDay
from nullshift.training.shadow import compare
from opfix import Day

VOL = ("n_chg", "n_add", "n_rem", "n_status", "n_title", "n_dept", "n_mgr", "n_priv",
       "n_rare_dept", "n_rare_title", "n_cross_mgr")
GROWTH = 2.5  # a legitimate headcount-driven rise in change volume after day 400


def grown(d: Day, drift: bool) -> dict[str, float]:
    f = dict(d.f)
    if drift and d.day >= 400:
        for k in VOL:
            f[k] *= GROWTH
    return f


def build(train: Rows, cal: Rows, an: int, ac: int) -> Loaded:
    data = artifact.build(train, cal, 0, an, ac)
    return artifact.load(data, hashlib.sha256(data).hexdigest())


class Scenario:
    def __init__(self, stream: list[Day], drift: bool) -> None:
        self.stream, self.drift = stream, drift
        self.anchor: Rows = [(d.iso, grown(d, drift)) for d in stream[:300]]
        self.cal: Rows = [(d.iso, grown(d, drift)) for d in stream[300:400] if d.clean]
        self.champion = build(self.anchor, self.cal, len(self.anchor), len(self.cal))
        self.shadow = [SDay(d.iso, grown(d, drift), d.fault) for d in stream[515:575]
                       if d.fault or d.clean]

    def challenger(self, eligible: Rows) -> Loaded:
        tr, cl = eligibility.adapt(self.anchor, self.cal, eligible, 0.4)
        return build(tr, cl, len(self.anchor), len(self.cal))

    def seed_db(self, rig: Rig, fault_label: str | None) -> None:
        """One approved batch per day 400-574. Clean days get an independent clean label. Fault
        days slipped through approval and get `fault_label` (None means never verified)."""
        for d in self.stream[400:575]:
            if not (d.fault or d.clean):
                continue  # legitimate and repair days are not labelled in this fixture
            rig.mk(day=d.iso, features=grown(d, self.drift),
                   label="verified_clean" if d.clean else fault_label)


def eligible_from_db(rig: Rig) -> Rows:
    with connect("ns_training", rig.db) as c:
        return eligibility.eligible_rows(c, rig.t)


def before_shadow(rows: Rows, sc: Scenario) -> Rows:
    """Eligible days that came before the protected evaluation window (no peeking)."""
    return [r for r in rows if r[0] < sc.stream[515].iso]


@pytest.fixture(scope="module")
def drifted(stream: list[Day]) -> Scenario:
    return Scenario(stream, drift=True)


@pytest.fixture(scope="module")
def steady(stream: list[Day]) -> Scenario:
    return Scenario(stream, drift=False)


def test_legitimate_drift_challenger_lowers_false_holds_and_keeps_severe_cases(
        drifted: Scenario, db: str, world: World) -> None:
    rig = Rig(db, world)
    drifted.seed_db(rig, fault_label=None)
    elig = before_shadow(eligible_from_db(rig), drifted)
    assert 100 < len(elig) <= 120
    r = compare(drifted.champion, drifted.challenger(elig), drifted.shadow)
    assert r["passed"], r
    assert r["challenger"]["false_holds"] < r["champion"]["false_holds"], r
    assert r["challenger"]["fault_held"] == r["champion"]["fault_held"] == r["champion"]["fault_days"]


def test_adaptation_is_bounded_by_the_anchor(drifted: Scenario) -> None:
    many: Rows = [(d.iso, d.f) for d in drifted.stream[400:575]]
    tr, cl = eligibility.adapt(drifted.anchor, drifted.cal, many, 0.1)
    assert tr[:len(drifted.anchor)] == drifted.anchor and cl[:len(drifted.cal)] == drifted.cal
    assert (len(tr) - len(drifted.anchor)) + (len(cl) - len(drifted.cal)) == 30


def test_persistent_corruption_never_becomes_eligible_when_labelled_or_unverified(
        steady: Scenario, db: str, world: World) -> None:
    n_fault = sum(d.fault for d in steady.stream[400:575])
    assert n_fault >= 15
    for fault_label in ("verified_fault", None):
        rig = Rig(db, world)
        steady.seed_db(rig, fault_label)
        elig = eligible_from_db(rig)
        fault_days = {d.iso for d in steady.stream if d.fault}
        assert not fault_days & {iso for iso, _ in elig}
        # Fixture limit: every fault day lies in the evaluation window (days 515-574), so the
        # exclusion above is the real check. This only shows the pre-window challenger keeps severe cases.
        r = compare(steady.champion, steady.challenger(before_shadow(elig, steady)), steady.shadow)
        assert r["passed"] and r["challenger"]["fault_held"] == r["challenger"]["fault_days"], r


def test_label_contamination_is_caught_by_the_shadow_gate(steady: Scenario, db: str,
                                                          world: World) -> None:
    """A verifier marks fault days clean. The view lets them in. The gate refuses the model."""
    rig = Rig(db, world)
    steady.seed_db(rig, fault_label="verified_clean")
    elig = eligible_from_db(rig)
    assert {d.iso for d in steady.stream if d.fault} <= {iso for iso, _ in elig}
    r = compare(steady.champion, steady.challenger(elig), steady.shadow)  # poison inside the window
    assert not r["passed"], r
    assert "challenger lost protected severe cases" in r["reasons"]
    assert r["challenger"]["fault_held"] < r["champion"]["fault_held"]


def test_gate_needs_enough_normal_days(steady: Scenario) -> None:
    r = compare(steady.champion, steady.champion, steady.shadow[:10])
    assert not r["passed"] and "too few normal days in the shadow window" in r["reasons"]


def test_gate_refuses_a_challenger_that_adds_false_holds(steady: Scenario) -> None:
    """A challenger that holds every day keeps all severe cases but adds false holds."""
    import dataclasses
    holder = dataclasses.replace(steady.champion, thresholds={k: -1e9 for k in steady.champion.thresholds},
                                 router=None)  # the budget rule is under test here, not the router
    r = compare(steady.champion, holder, steady.shadow)
    assert not r["passed"] and r["reasons"] == ["challenger adds false holds"], r
