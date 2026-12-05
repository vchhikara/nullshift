# ruff: noqa: F811  (the lab fixture is imported and used as an argument)
"""E3: a retraining schedule and a drift trigger. Both only start a training run. The run registers a
candidate. It cannot move the pointer, so promotion still needs the gate and a model approver."""
import json
from datetime import timedelta

from rig import Rig
from test_lifecycle import Lab, anchor_digest, lab, spec  # noqa: F401

from conftest import connect
from nullshift.training import schedule

EVERY, MIN = timedelta(days=30), timedelta(days=1)
ALERT = json.dumps({"drift": {"value": 7.1, "days": 9, "alert": True}})
QUIET = json.dumps({"drift": {"value": 0.4, "days": 1, "alert": False}})


def when(lab: Lab, delta: timedelta):  # type: ignore[no-untyped-def]
    row = lab.world.row("SELECT max(created_at) FROM model_artifact WHERE tenant_id=%s", lab.t)
    assert row is not None
    return row[0] + delta


def assess_with(lab: Lab, evidence: str) -> None:
    b, digest = lab.held_batch()
    lab.world.assessment(lab.t, b, digest, evidence=evidence)


def reason(lab: Lab, delta: timedelta) -> str | None:
    with connect("ns_assessment", lab.db) as c:
        return schedule.reason(c, lab.t, lab.d, EVERY, MIN, now=when(lab, delta))


def test_schedule_and_drift_triggers(lab: Lab) -> None:
    lab.bootstrap()
    assess_with(lab, QUIET)
    assert reason(lab, timedelta(hours=1)) is None
    assert reason(lab, timedelta(days=31)) == "schedule"  # old enough, no alert needed
    assert reason(lab, timedelta(days=2)) is None  # no alert, not due
    assess_with(lab, ALERT)
    assert reason(lab, timedelta(days=2)) == "drift"
    assert reason(lab, timedelta(hours=12)) is None  # alert, but the minimum interval has not passed
    for _ in range(schedule.WINDOW):  # the alert leaves the window of recent assessments
        assess_with(lab, QUIET)
    assert reason(lab, timedelta(days=2)) is None


def test_drift_of_another_domain_does_not_trigger(lab: Lab) -> None:
    lab.bootstrap()
    other = lab.world.domain(lab.t)
    b, digest = lab.world.batch(lab.t, other)
    lab.world.assessment(lab.t, b, digest, evidence=ALERT)
    assert reason(lab, timedelta(days=2)) is None


def test_trigger_starts_training_and_only_proposes(lab: Lab) -> None:
    m1 = lab.bootstrap()
    rig = Rig(lab.db, lab.world)
    rig.t, rig.d = lab.t, lab.d
    for d in lab.stream[230:260]:
        rig.mk(day=d.iso, features=d.f)
    assess_with(lab, ALERT)
    base = {k: v for k, v in spec(lab, anchor_digest(lab, m1)).items() if k not in ("tenant", "anchor_digest")}
    with connect("ns_assessment", lab.db) as c:
        quiet = schedule.propose(c, lab.t, lab.d, base, EVERY, MIN, now=when(lab, timedelta(hours=1)))
        assert quiet == {"started": False}
        out = schedule.propose(c, lab.t, lab.d, base, EVERY, MIN, now=when(lab, timedelta(days=2)))
    assert out["started"] and out["reason"] == "drift" and out["new_rows"] + out["new_cal_rows"] == 30
    assert lab.world.row("SELECT state FROM model_artifact WHERE id=%s", out["model"]) == ("candidate",)
    assert lab.champion() == (m1, 1)  # nothing was promoted


def test_a_trigger_with_no_new_days_reports_and_changes_nothing(lab: Lab) -> None:
    m1 = lab.bootstrap()
    base = {k: v for k, v in spec(lab, anchor_digest(lab, m1)).items() if k not in ("tenant", "anchor_digest")}
    with connect("ns_assessment", lab.db) as c:
        out = schedule.propose(c, lab.t, lab.d, base, EVERY, MIN, now=when(lab, timedelta(days=31)))
    assert out == {"started": False, "reason": "schedule", "skipped": "no new eligible days"}
    assert lab.world.row("SELECT count(*) FROM model_artifact WHERE tenant_id=%s", lab.t) == (1,)
