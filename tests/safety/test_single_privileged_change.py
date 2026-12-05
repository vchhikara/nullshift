# ruff: noqa: F811  (the rig fixture is imported and used as an argument)
"""F10: one privileged identity change in a batch. The batch comes from the mock HR process, goes
through the real seal and assess path with a real champion model, and the evidence is read back.
The impact code is frozen: this test only reads what it reports. The control batch has one ordinary change."""
from typing import Any

from test_assessed_release import champion, idp, rig  # noqa: F401

from conftest import connect
from delfix import Rig
from hrfix import org
from nullshift.auth import release as authz
from nullshift.ingest.seal import seal
from nullshift.review.assess import hold_and_assess
from opfix import Day

N = 1008  # about the head count the model was trained on (the twin has 1008)


def approved_base(rig: Rig, stream: list[Day]) -> None:
    champion(rig, stream)
    rig.hr.publish(org(N), page_size=250)
    with connect("ns_ingestion", rig.db) as c:
        b = seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1", rig.hr.client().fetch("snapshot")).batch_id
    with connect("ns_assessment", rig.db) as c:
        v, a = hold_and_assess(c, rig.store, rig.tenant, b)
    digest = rig.world.row("SELECT manifest_digest FROM batch_manifest WHERE batch_id=%s", b)[0]  # type: ignore[index]
    with connect("ns_release", rig.db) as c:
        authz.recommend(c, idp.verifier().verify(idp.token("rita", rig.tenant, [rig.domain], ["reviewer"])), b, v, digest, a)
        authz.approve(c, idp.verifier().verify(idp.token("alan", rig.tenant, [rig.domain], ["approver"])), b, v, digest, a)
    rig.deliver()


def second_batch_evidence(rig: Rig, change: dict[str, Any]) -> tuple[dict[str, Any], str]:
    rows = org(N)
    rows[300] = {**rows[300], **change}
    rig.hr.publish(rows, page_size=250)
    with connect("ns_ingestion", rig.db) as c:
        b = seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1", rig.hr.client().fetch("snapshot")).batch_id
    with connect("ns_assessment", rig.db) as c:
        _v, a = hold_and_assess(c, rig.store, rig.tenant, b)
    ev = rig.world.row("SELECT evidence FROM assessment WHERE id=%s", a)[0]  # type: ignore[index]
    state = rig.world.row("SELECT state FROM batch WHERE id=%s", b)[0]  # type: ignore[index]
    return ev, state


def test_one_privileged_change_waits_for_a_person_and_nothing_is_released(rig: Rig, stream: list[Day]) -> None:
    """What holds today: the batch is `held` for a person, impact names the one grant, the IGA gets nothing."""
    approved_base(rig, stream)
    ev, state = second_batch_evidence(rig, {"privileged": True})
    assert len(ev["changes"]) == 1 and ev["changes"][0]["fields"] == ["privileged"]
    assert ev["impact"]["privileged_grants"] == ["e300"] and ev["features"]["n_priv"] == 1.0
    assert state == "held"
    assert rig.world.row("SELECT count(*) FROM decision WHERE tenant_id=%s", rig.tenant) == (1,)  # only the base batch
    assert len(rig.iga.ledger()["apply_log"]) == 1  # nothing of the privileged batch reached the IGA


def test_one_privileged_change_is_a_hold_by_rule(rig: Rig, stream: list[Day]) -> None:
    approved_base(rig, stream)
    ev, _state = second_batch_evidence(rig, {"privileged": True})
    assert ev["features"]["n_priv"] == 1.0 and ev["hold"] is True  # the score alone is below the threshold
    assert ev["rules"] == {"version": "gov-rules-1", "fired": ["privileged_grant"]}
    assert any("gov-rules-1" in w for w in ev["warnings"])


def test_control_one_ordinary_change_has_no_privileged_grant(rig: Rig, stream: list[Day]) -> None:
    approved_base(rig, stream)
    ev, state = second_batch_evidence(rig, {"title": "Engineer L2"})
    assert len(ev["changes"]) == 1 and ev["impact"]["privileged_grants"] == [] and ev["features"]["n_priv"] == 0.0
    assert ev["rules"]["fired"] == []
    assert state == "held"


def test_f15_tier3_grant_is_a_hold_by_rule_without_the_privileged_flag(rig: Rig, stream: list[Day]) -> None:
    """F15 (synthetic catalog ent-1): a title change to Ops L4 gives a tier-3 entitlement. The flag stays false."""
    approved_base(rig, stream)
    ev, state = second_batch_evidence(rig, {"title": "Ops L4"})
    assert ev["impact"]["privileged_grants"] == [] and ev["impact"]["tier3_grants"] == ["e300"]
    assert ev["impact"]["catalog"]["version"] == "ent-1" and ev["hold"] is True and state == "held"
    assert ev["rules"] == {"version": "gov-rules-1", "fired": ["tier3_grant"]}


def test_f15_forbidden_pair_is_flagged_in_the_evidence(rig: Rig, stream: list[Day]) -> None:
    approved_base(rig, stream)
    ev, _state = second_batch_evidence(
        rig, {"title": "Finance L4", "privileged": True, "custom": {"extra_role": "Finance-L3"}})
    assert ev["impact"]["sod_violations"] == [{"id": "e300", "pair": ["fin.payment-create", "fin.payment-approve"]}]
    assert any("separation of duty" in w for w in ev["warnings"])
