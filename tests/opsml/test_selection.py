# ruff: noqa: F811  (the lab fixture is imported and used as an argument)
"""Fault family tag and the per-family selection report. The report is advice: it never promotes."""
import uuid
from typing import Any

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_lifecycle import Lab, idp, lab  # noqa: F401
from test_shadow_cases import DAYS, Stub

from conftest import connect
from nullshift.auth import models as amodels
from nullshift.auth.release import Forbidden
from nullshift.control import release as kernel
from nullshift.review.lifecycle import make_router
from nullshift.training import selection
from nullshift.training.shadow import compare


def report(champion: set[str], challenger: set[str]) -> dict[str, Any]:
    return compare(Stub(champion), Stub(challenger), DAYS)  # type: ignore[arg-type]


def test_the_report_picks_per_family_states_its_source_and_counts() -> None:
    r = report({"2025-02-01", "2025-02-03"}, {"2025-02-01", "2025-02-02", "2025-02-03"})
    s = selection.build(r, DAYS, "synthetic")
    assert s["evidence_source"] == "synthetic" and s["normal_days"] == 30 and s["fault_days"] == 4
    assert s["families"]["bulk"] == {"fault_days": 2, "champion_held": 1, "challenger_held": 2, "choice": "challenger"}
    assert s["families"]["privileged"]["choice"] == "champion"  # a tie keeps the champion
    assert "still needs" in s["note"]
    with pytest.raises(ValueError):
        selection.build(r, DAYS, "guess")


def test_only_the_model_approver_writes_or_reads_the_report(lab: Lab) -> None:
    s = selection.build(report({"2025-02-01"}, {"2025-02-01"}), DAYS, "live")
    with connect("ns_release", lab.db) as c:
        for role in ("reviewer", "approver", "verifier"):
            with pytest.raises(Forbidden):
                selection.record(c, lab.who("rita", role), s)
            with pytest.raises(Forbidden):
                selection.latest(c, lab.who("rita", role))
        assert selection.latest(c, lab.who("mia", "model_approver")) is None
        selection.record(c, lab.who("mia", "model_approver"), s)
        got = selection.latest(c, lab.who("mia", "model_approver"))
    assert got is not None and got["evidence_source"] == "live" and got["by"] == "mia"
    row = lab.world.admin.execute("SELECT actor, event FROM audit_log WHERE tenant_id = %s AND event = 'selection_report'",
                                  (lab.t,)).fetchall()
    assert row == [("mia", "selection_report")]  # one audit event, written by the verified subject
    t2 = lab.world.tenant()  # another tenant never sees it
    p2 = idp.verifier().verify(idp.token("mia", t2, [lab.world.domain(t2)], ["model_approver"]))
    with connect("ns_release", lab.db) as c:
        assert selection.latest(c, p2) is None


def test_a_choice_never_replaces_the_approval_to_promote(lab: Lab) -> None:
    m1 = lab.bootstrap()
    m2 = lab.candidate(seed=1, proposer="pat")
    lab.gate(m2)
    s = selection.build(report({"2025-02-01"}, {"2025-02-01", "2025-02-02"}), DAYS, "synthetic")
    assert s["families"]["bulk"]["choice"] == "challenger"
    with connect("ns_release", lab.db) as c:
        selection.record(c, lab.who("mia", "model_approver"), s)
        for role in ("reviewer", "approver", "verifier"):
            with pytest.raises(Forbidden):
                amodels.promote(c, lab.who("rita", role), m2, 1)
    assert lab.champion() == (m1, 1)  # recording the choice changed nothing
    assert lab.promote(m2) == 2  # the model_approver still has to act


class Api:
    def __init__(self, lab: Lab) -> None:
        self.lab = lab
        app = FastAPI()
        app.include_router(make_router(idp.verifier(), lambda: connect("ns_release", lab.db)))
        self.http = TestClient(app, raise_server_exceptions=False)

    def call(self, method: str, path: str, roles: list[str] | None, body: object = None) -> Any:
        h = {"Authorization": "Bearer " + idp.token("mia", self.lab.t, [self.lab.d], roles)} if roles is not None else {}
        return self.http.request(method, path, headers=h, json=body)


def test_the_selection_route_answers_only_the_model_approver(lab: Lab) -> None:
    api = Api(lab)
    assert api.call("GET", "/api/models/selection", None).status_code == 401
    for role in ("reviewer", "approver", "verifier"):
        assert api.call("GET", "/api/models/selection", [role]).status_code == 403
    assert api.call("GET", "/api/models/selection", ["model_approver"]).json() == {"ok": True, "report": None}
    s = selection.build(report({"2025-02-01"}, {"2025-02-01"}), DAYS, "synthetic")
    with connect("ns_release", lab.db) as c:
        selection.record(c, lab.who("mia", "model_approver"), s)
    r = api.call("GET", "/api/models/selection", ["model_approver"]).json()
    assert r["report"]["evidence_source"] == "synthetic"


def label_row(lab: Lab, b: uuid.UUID) -> Any:
    return lab.world.admin.execute("SELECT status, fault_family FROM training_label WHERE batch_id = %s", (b,)).fetchall()


def test_a_verified_fault_label_carries_its_family_and_nothing_else_may(lab: Lab) -> None:
    b, _ = lab.held_batch()
    v = lab.who("vera", "verifier")
    with connect("ns_release", lab.db) as c:
        amodels.label(c, v, b, "verified_fault", family="privileged_exposure")
    assert label_row(lab, b) == [("verified_fault", "privileged_exposure")]
    for status, fam in (("verified_clean", "bulk"), ("verified_fault", "Bad Name"), ("verified_fault", "x" * 41)):
        with connect("ns_release", lab.db) as c, pytest.raises(psycopg.errors.CheckViolation):
            amodels.label(c, v, b, status, family=fam)
    api = Api(lab)
    ok = api.call("POST", f"/api/batches/{b}/label", ["verifier"], {"status": "verified_fault", "family": "bulk"})
    assert ok.status_code == 200
    for body in ({"status": "verified_clean", "family": "bulk"}, {"status": "verified_fault", "family": "A b"},
                 {"status": "verified_fault", "family": 5}):
        assert api.call("POST", f"/api/batches/{b}/label", ["verifier"], body).status_code == 400


def test_a_rejected_batch_carries_its_family(lab: Lab) -> None:
    b, digest = lab.held_batch()
    with connect("ns_release", lab.db) as c:
        kernel.reject(c, lab.t, b, 0, digest, "rita", "mass_status")
    assert lab.world.admin.execute("SELECT verdict, fault_family FROM decision WHERE batch_id = %s", (b,)).fetchall() \
        == [("reject", "mass_status")]
    b2, d2 = lab.held_batch()
    with connect("ns_release", lab.db) as c:
        kernel.reject(c, lab.t, b2, 0, d2, "rita")
    assert lab.world.admin.execute("SELECT fault_family FROM decision WHERE batch_id = %s", (b2,)).fetchall() == [(None,)]
