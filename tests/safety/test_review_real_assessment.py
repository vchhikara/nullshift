# ruff: noqa: F811  (the rig fixture is imported and used as an argument)
"""B1 to B4 of the 2026-12-05 gap register: a real assessment (from the real seal and assess path,
not a seeded fixture) must open on both detail routes, show what changed, and never show a raw employee ID."""
import re

from fastapi.testclient import TestClient
from test_assessed_release import champion, idp, rig, sealed  # noqa: F401

from conftest import connect
from nullshift.review.app import create_app
from nullshift.review.assess import hold_and_assess

PEPPER = b"test-pepper"


def test_real_assessment_opens_on_both_detail_routes(rig, stream) -> None:  # type: ignore[no-untyped-def]
    champion(rig, stream)
    b = sealed(rig)
    with connect("ns_assessment", rig.db) as c:
        hold_and_assess(c, rig.store, rig.tenant, b)
    cl = TestClient(create_app(idp.verifier(), lambda: connect("ns_release", rig.db), PEPPER),
                    raise_server_exceptions=False)
    h = {"Authorization": "Bearer " + idp.token("rita", rig.tenant, [rig.domain], ["reviewer"])}
    api = cl.get(f"/api/batches/{b}", headers=h)
    assert api.status_code == 200, api.text
    ch = api.json()["assessment"]["changes"]
    assert len(ch) == 8 and all(x["fields"] == ["added"] for x in ch)
    html = cl.get(f"/batches/{b}", headers=h)
    assert html.status_code == 200 and "What the detector found" in html.text
    assert "Added" in html.text and not re.search(r"\be\d\b", html.text.split("Changed identities")[1])


def test_old_and_new_values_show_and_the_manager_id_is_pseudonymised(rig, stream) -> None:  # type: ignore[no-untyped-def]
    from hrfix import org
    champion(rig, stream)
    rig.hr.publish(org(8), page_size=3)
    from nullshift.ingest.seal import seal
    with connect("ns_ingestion", rig.db) as c:
        b1 = seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1", rig.hr.client().fetch("snapshot")).batch_id
    with connect("ns_assessment", rig.db) as c:
        v, a = hold_and_assess(c, rig.store, rig.tenant, b1)
    digest = rig.world.row("SELECT manifest_digest FROM batch_manifest WHERE batch_id=%s", b1)[0]  # type: ignore[index]
    from nullshift.auth import release as authz
    with connect("ns_release", rig.db) as c:
        authz.recommend(c, idp.verifier().verify(idp.token("rita", rig.tenant, [rig.domain], ["reviewer"])), b1, v, digest, a)
        authz.approve(c, idp.verifier().verify(idp.token("alan", rig.tenant, [rig.domain], ["approver"])), b1, v, digest, a)
    rig.deliver()
    rows = org(8)
    rows[3] = {**rows[3], "title": "Engineer L9", "manager_id": "e2"}
    rig.hr.publish(rows, page_size=3)
    with connect("ns_ingestion", rig.db) as c:
        b2 = seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1", rig.hr.client().fetch("snapshot")).batch_id
    with connect("ns_assessment", rig.db) as c:
        hold_and_assess(c, rig.store, rig.tenant, b2)
    cl = TestClient(create_app(idp.verifier(), lambda: connect("ns_release", rig.db), PEPPER),
                    raise_server_exceptions=False)
    h = {"Authorization": "Bearer " + idp.token("rita", rig.tenant, [rig.domain], ["reviewer"])}
    r = cl.get(f"/api/batches/{b2}", headers=h)
    assert r.status_code == 200, r.text
    (item,) = r.json()["assessment"]["changes"]
    vals = {x["field"]: x for x in item["values"]}
    assert vals["title"]["new"] == "Engineer L9"
    assert vals["manager_id"]["old"].startswith("emp-") and vals["manager_id"]["new"].startswith("emp-")
    assert "e2" not in (vals["manager_id"]["old"], vals["manager_id"]["new"])
    page = cl.get(f"/batches/{b2}", headers=h).text
    assert "Job title: staff to Engineer L9" in page and "Manager: emp-" in page


def test_an_empty_batch_is_assessed_and_held_with_an_abstain_note(rig, stream) -> None:  # type: ignore[no-untyped-def]
    champion(rig, stream)
    rig.hr.publish([], page_size=3)
    with connect("ns_ingestion", rig.db) as c:
        from nullshift.ingest.seal import seal
        b = seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1", rig.hr.client().fetch("snapshot")).batch_id
    with connect("ns_assessment", rig.db) as c:
        _v, a = hold_and_assess(c, rig.store, rig.tenant, b)
    ev = rig.world.row("SELECT evidence FROM assessment WHERE id=%s", a)[0]  # type: ignore[index]
    assert ev["hold"] is True and ev["uncertainty"]["abstain"] is True and ev["features"]["headcount"] == 0.0
