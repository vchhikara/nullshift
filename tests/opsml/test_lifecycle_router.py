# ruff: noqa: F811  (the lab fixture is imported and used as an argument)
"""E4: label, promote and rollback endpoints. Every refusal and the happy path, through real tokens and
the real database. The router is mounted on a bare app here: the lead mounts it on the review app."""
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_lifecycle import Lab, idp, lab  # noqa: F401

from conftest import connect
from nullshift.control import release as kernel
from nullshift.review.lifecycle import make_router


class Api:
    def __init__(self, lab: Lab) -> None:
        self.lab = lab
        app = FastAPI()
        app.include_router(make_router(idp.verifier(), lambda: connect("ns_release", lab.db)))
        self.http = TestClient(app, raise_server_exceptions=False)

    def post(self, path: str, sub: str | None, roles: list[str], body: object = None,
             domains: list[uuid.UUID] | None = None, raw: bytes | None = None):  # type: ignore[no-untyped-def]
        h = {"Authorization": "Bearer " + idp.token(sub, self.lab.t, domains or [self.lab.d], roles)} if sub else {}
        return self.http.post(path, headers=h, json=body) if raw is None else self.http.post(path, headers=h, content=raw)


@pytest.fixture
def api(lab: Lab) -> Api:
    return Api(lab)


def decided_batch(lab: Lab, reviewer: str) -> uuid.UUID:
    b, digest = lab.held_batch()
    a = lab.world.assessment(lab.t, b, digest)
    with connect("ns_release", lab.db) as c:
        kernel.approve(c, lab.t, b, 0, digest, reviewer, a, reviewer)
    return b


def test_no_valid_token_is_401_everywhere(api: Api, lab: Lab) -> None:
    m = uuid.uuid4()
    for path in (f"/api/models/{m}/promote", f"/api/models/{m}/rollback", f"/api/batches/{m}/label"):
        assert api.post(path, None, [], {"expected_generation": 1}).status_code == 401
        r = api.http.post(path, headers={"Authorization": "Bearer not.a.token"}, json={})
        assert r.status_code == 401
        assert api.http.post(path, headers={"Authorization": "Basic abc"}, json={}).status_code == 401


def test_promote_refusals_and_happy_path(api: Api, lab: Lab) -> None:
    m1 = lab.bootstrap()
    m2, bad = lab.candidate(seed=1, proposer="pat"), lab.candidate(seed=2)
    lab.gate(m2)
    lab.gate(bad, passed=False)
    p = f"/api/models/{m2}/promote"
    for role in ("reviewer", "approver", "verifier"):  # batch roles carry no model right
        assert api.post(p, "zed", [role], {"expected_generation": 1}).status_code == 403
    for body in (None, {}, {"expected_generation": 0}, {"expected_generation": "1"}, {"expected_generation": True}):
        assert api.post(p, "mia", ["model_approver"], body).status_code == 400
    assert api.post(p, "mia", ["model_approver"], raw=b"[1]").status_code == 400
    assert api.post(p, "mia", ["model_approver"], {"expected_generation": 7}).status_code == 409  # stale
    assert api.post(p, "pat", ["model_approver"], {"expected_generation": 1}).status_code == 409  # proposer
    assert api.post(f"/api/models/{bad}/promote", "mia", ["model_approver"], {"expected_generation": 1}).status_code == 409
    assert lab.champion() == (m1, 1)
    r = api.post(p, "mia", ["model_approver"], {"expected_generation": 1})
    assert r.status_code == 200 and r.json() == {"ok": True, "generation": 2}
    assert lab.champion() == (m2, 2)


def test_rollback_refusals_and_happy_path(api: Api, lab: Lab) -> None:
    m1 = lab.bootstrap()
    m2 = lab.candidate(seed=1, proposer="pat")
    lab.gate(m2)
    lab.promote(m2)
    p = f"/api/models/{m1}/rollback"
    assert api.post(p, "rita", ["reviewer"], {"expected_generation": 2}).status_code == 403
    assert api.post(p, "mia", ["model_approver"], {}).status_code == 400
    assert api.post(p, "mia", ["model_approver"], {"expected_generation": 1}).status_code == 409  # stale
    assert api.post(f"/api/models/{m2}/rollback", "mia", ["model_approver"], {"expected_generation": 2}).status_code == 409  # already champion
    assert api.post(f"/api/models/{uuid.uuid4()}/rollback", "mia", ["model_approver"], {"expected_generation": 2}).status_code == 409
    assert lab.champion() == (m2, 2)
    r = api.post(p, "mia", ["model_approver"], {"expected_generation": 2})
    assert r.status_code == 200 and r.json()["generation"] == 3 and lab.champion() == (m1, 3)


def test_label_refusals_and_happy_path(api: Api, lab: Lab) -> None:
    lab.bootstrap()
    b = decided_batch(lab, "alan")
    p = f"/api/batches/{b}/label"
    ok = {"status": "verified_clean", "method": "human_check"}
    assert api.post(p, "rita", ["reviewer"], ok).status_code == 403  # no verifier role
    assert api.post(p, "mia", ["model_approver"], ok).status_code == 403
    assert api.post(p, "vera", ["verifier"], ok, domains=[uuid.uuid4()]).status_code == 403  # other domain
    assert api.post(p, "alan", ["verifier"], ok).status_code == 409  # the decider cannot verify
    for body in ({}, {"status": "great"}, {"status": "verified_clean", "method": "guess"}, {"status": 3}):
        assert api.post(p, "vera", ["verifier"], body).status_code == 400
    assert api.post(f"/api/batches/{uuid.uuid4()}/label", "vera", ["verifier"], ok).status_code == 403  # unknown batch
    assert lab.world.row("SELECT count(*) FROM training_label WHERE tenant_id=%s", lab.t) == (0,)
    r = api.post(p, "vera", ["verifier"], ok)
    assert r.status_code == 200 and r.json()["ok"]
    assert lab.world.row("SELECT status, verifier_subject FROM training_label WHERE batch_id=%s", b) == ("verified_clean", "vera")
