# ruff: noqa: F811  (the lab fixture is imported and used as an argument)
"""E11: a clean label withdrawn after the champion was built marks the champion as needing a refit or a
rollback. A record in `champion_flag`, an alert-ready value (`needs_action`) and a function
(`flag_champion`). A new promotion or a rollback closes the flag by moving the pointer generation."""
from rig import Rig
from test_lifecycle import Lab, lab  # noqa: F401

from conftest import connect
from nullshift.auth import models as amodels
from nullshift.training import relabel


def label(lab: Lab, b, status: str, when: str) -> None:  # type: ignore[no-untyped-def]
    lab.world.admin.execute(
        "INSERT INTO training_label (tenant_id, batch_id, status, method, verifier, verified_at)"
        " VALUES (%s,%s,%s,'human_check','vera', now() + %s::interval)", (lab.t, b, status, when))


def flags(lab: Lab) -> list[dict]:  # type: ignore[type-arg]
    with connect("ns_assessment", lab.db) as c:
        return relabel.flag_champion(c, lab.store, lab.t, lab.d)


def test_withdrawn_clean_label_flags_the_champion_until_the_pointer_moves(lab: Lab) -> None:
    m1 = lab.bootstrap()  # trained on stream[:150], calibrated on the clean days of stream[150:230]
    rig = Rig(lab.db, lab.world)
    rig.t, rig.d = lab.t, lab.d
    s = lab.stream
    mk = lambda i: rig.mk(day=s[i].iso, features=s[i].f, label=None)  # noqa: E731
    hit, before, outside, fault_then_clean, kept = mk(10), mk(20), mk(400), mk(30), mk(40)
    label(lab, hit, "verified_clean", "-2 hours")
    label(lab, hit, "verified_fault", "1 second")  # withdrawn after the model: flag
    label(lab, before, "verified_clean", "-3 hours")
    label(lab, before, "verified_fault", "-2 hours")  # withdrawn before the model was built: no flag
    label(lab, outside, "verified_clean", "-2 hours")
    label(lab, outside, "unverified", "1 second")  # day 400 is not in the champion's rows: no flag
    label(lab, fault_then_clean, "verified_fault", "-2 hours")
    label(lab, fault_then_clean, "verified_clean", "1 second")  # fault became clean: nothing was poisoned
    label(lab, kept, "verified_clean", "-2 hours")  # unchanged: no flag
    assert relabel.needs_action([]) is False

    got = flags(lab)
    assert [(f["batch_id"], f["day"], f["new_status"], f["action"]) for f in got] == [
        (hit, s[10].iso, "verified_fault", "refit_or_rollback")]
    assert relabel.needs_action(got) and got[0]["champion_id"] == m1 and got[0]["generation"] == 1
    assert len(flags(lab)) == 1  # the same call again adds no second record
    assert lab.world.row("SELECT count(*) FROM champion_flag WHERE tenant_id=%s", lab.t) == (1,)

    m2 = lab.candidate(seed=1, proposer="pat")
    lab.gate(m2)
    assert lab.promote(m2) == 2
    with connect("ns_assessment", lab.db) as c:
        assert relabel.open_flags(c, lab.t, lab.d) == []  # the pointer moved: the flag is closed
    assert flags(lab) == []  # m2 is newer than the label change

    with connect("ns_release", lab.db) as c:
        assert amodels.rollback(c, lab.who("mia", "model_approver"), m1, 2) == 3
    again = flags(lab)  # back on m1, which still holds the withdrawn day
    assert [f["batch_id"] for f in again] == [hit] and again[0]["generation"] == 3
