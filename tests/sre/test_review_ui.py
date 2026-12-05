"""SRE-04: reviewer workspace. Authenticated, version-bound, redacted, paginated, structurally
accessible. Real PostgreSQL. Reviewers here are scripts: any workload number is synthetic and is not a
study with people."""
import hashlib
import json
import re
import time
import uuid
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient

from conftest import World, connect
from nullshift.review import evidence
from nullshift.review.app import PAGE, create_app
from nullshift.training import artifact
from opfix import Day
from secfix import Idp

idp = Idp()
PEPPER = b"test-pepper"


@pytest.fixture(scope="module")
def loaded(stream: list[Day]) -> artifact.Loaded:
    data = artifact.build([(d.iso, d.f) for d in stream[:150]],
                          [(d.iso, d.f) for d in stream[150:230] if d.clean], 0)
    return artifact.load(data, hashlib.sha256(data).hexdigest())


class UI:
    def __init__(self, db: str, world: World, loaded: artifact.Loaded, stream: list[Day]) -> None:
        self.db, self.world, self.loaded, self.stream = db, world, loaded, stream
        self.t = world.tenant()
        self.d = world.domain(self.t)
        self.client = TestClient(create_app(idp.verifier(), lambda: connect("ns_release", db), PEPPER))

    def batch(self, n_changes: int = 60, domain: uuid.UUID | None = None,
              names: dict[str, object] | None = None) -> tuple[uuid.UUID, str, int]:
        d = domain or self.d
        b, digest = self.world.batch(self.t, d)
        day = self.stream[522]
        ids = [f"E{i:05d}" for i in range(n_changes)]
        ev = evidence.build(
            self.loaded, day.iso, day.f,
            changes=[{"id": i, "fields": ["department", "manager_id"], **({"name": names[i]} if names and i in names else {})}
                     for i in ids],
            impact={"effects": [[i, "update"] for i in ids], "privileged_grants": ids[:2],
                    "role_changes": ids[:3]},
            plans=[{"plan_id": "plan-7", "size": n_changes}])
        return b, digest, self.world.assessment(self.t, b, digest, evidence=json.dumps(ev), recommend=False)

    def h(self, sub: str, *roles: str, tenant: uuid.UUID | None = None,
          domains: list[uuid.UUID] | None = None) -> dict[str, str]:
        tok = idp.token(sub, tenant or self.t, [self.d] if domains is None else domains, list(roles))
        return {"Authorization": f"Bearer {tok}"}

    def form(self, b: uuid.UUID, digest: str, a: int, version: int = 0) -> bytes:
        return f"version={version}&digest={digest}&assessment={a}".encode()


@pytest.fixture
def ui(db: str, world: World, loaded: artifact.Loaded, stream: list[Day]) -> UI:
    return UI(db, world, loaded, stream)


def test_token_is_required_and_scope_is_enforced(ui: UI) -> None:
    b, _, _ = ui.batch()
    assert ui.client.get("/batches").status_code == 401
    assert ui.client.get("/batches", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert ui.client.get("/batches", headers=ui.h("nobody")).status_code == 403
    assert ui.client.get(f"/batches/{b}", headers=ui.h("rita", "reviewer")).status_code == 200
    other = ui.world.tenant()
    assert ui.client.get(f"/batches/{b}", headers=ui.h("rita", "reviewer", tenant=other)).status_code == 404
    assert ui.client.get(f"/batches/{b}", headers=ui.h("rita", "reviewer", domains=[])).status_code == 404


def test_list_is_paginated_and_shows_only_held_batches_in_scope(ui: UI) -> None:
    for _ in range(PAGE * 2 + 5):
        ui.batch(3)
    ui.world.batch(ui.t, ui.d, state="approved")
    ui.batch(3, domain=ui.world.domain(ui.t))  # a domain outside the token scope
    h = ui.h("rita", "reviewer")
    rows = [len(re.findall(r"<tr><th scope=\"row\"><a", ui.client.get(f"/batches?page={n}", headers=h).text))
            for n in (1, 2, 3, 4)]
    assert rows == [PAGE, PAGE, 5, 0]
    assert "Page 1 of 3" in ui.client.get("/batches", headers=h).text
    assert "Next page" in ui.client.get("/batches", headers=h).text


def test_detail_shows_observed_expected_reasons_uncertainty_impact_and_history(ui: UI) -> None:
    b, digest, _a = ui.batch()
    ui.world.admin.execute("INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s,'sealer','sealed',%s)",
                           (ui.t, json.dumps({"batch": str(b)})))
    html = ui.client.get(f"/batches/{b}", headers=ui.h("rita", "reviewer")).text
    for needle in ("Observed and expected", "95th percentile", "What the detector found", "history 95th percentile",
                   "Uncertainty", "not a probability", "Predicted effect on access", "3 role changes",
                   "2 privileged grants", "Authorization evidence", "plan-7", "Changed identities",
                   "History", "sealer", digest):
        assert needle in html, needle


def test_employee_ids_never_appear_and_pseudonyms_are_stable_and_keyed(ui: UI) -> None:
    b, _, _ = ui.batch(5)
    h = ui.h("rita", "reviewer")
    one, two = ui.client.get(f"/batches/{b}", headers=h).text, ui.client.get(f"/batches/{b}", headers=h).text
    assert not re.search(r"E0000\d", one)
    assert set(re.findall(r"emp-[0-9a-f]{8}", one)) == set(re.findall(r"emp-[0-9a-f]{8}", two))
    assert len(set(re.findall(r"emp-[0-9a-f]{8}", one))) == 5
    other = TestClient(create_app(idp.verifier(), lambda: connect("ns_release", ui.db), b"another"))
    assert set(re.findall(r"emp-[0-9a-f]{8}", other.get(f"/batches/{b}", headers=h).text)).isdisjoint(
        re.findall(r"emp-[0-9a-f]{8}", one))


def test_large_result_stays_small_and_pages_work(ui: UI) -> None:
    b, _, _ = ui.batch(5000)
    h = ui.h("rita", "reviewer")
    t0 = time.perf_counter()
    r1 = ui.client.get(f"/batches/{b}", headers=h)
    dt = time.perf_counter() - t0
    r2 = ui.client.get(f"/batches/{b}?page=2", headers=h)
    assert r1.status_code == r2.status_code == 200
    assert len(r1.text) < 200_000 and dt < 2.0
    assert "Page 1 of 200" in r1.text and "Page 2 of 200" in r2.text
    assert set(re.findall(r"emp-[0-9a-f]{8}", r1.text)).isdisjoint(re.findall(r"emp-[0-9a-f]{8}", r2.text))
    assert ui.client.get(f"/batches/{b}?page=99999", headers=h).status_code == 200


def test_two_person_decision_through_the_screen(ui: UI) -> None:
    b, digest, a = ui.batch()
    body = ui.form(b, digest, a)
    rita, alan = ui.h("rita", "reviewer"), ui.h("alan", "approver")
    assert ui.client.post(f"/batches/{b}/approve", content=body, headers=alan).status_code == 409  # no recommendation
    assert ui.client.post(f"/batches/{b}/recommend", content=body, headers=rita).status_code == 200
    assert ui.client.post(f"/batches/{b}/approve", content=body, headers=alan).status_code == 200
    assert ui.world.row("SELECT reviewer, batch_version FROM decision WHERE batch_id=%s", b) == ("alan", 0)
    assert "no longer held" in ui.client.get(f"/batches/{b}", headers=alan).text
    page = ui.client.get(f"/batches/{b}", headers=alan).text
    assert "<td>Approved</td>" in page and "decision_approve" not in page, "history shows plain words"
    assert ui.client.post(f"/batches/{b}/approve", content=body, headers=alan).status_code == 409


def test_stale_version_digest_or_assessment_changes_nothing(ui: UI) -> None:
    b, digest, a = ui.batch()
    rita, alan = ui.h("rita", "reviewer"), ui.h("alan", "approver")
    for bad in (ui.form(b, digest, a, version=1), ui.form(b, "f" * 64, a), ui.form(b, digest, a + 999),
                b"digest=x"):
        r = ui.client.post(f"/batches/{b}/recommend", content=bad, headers=rita)
        assert r.status_code in (400, 409)
    assert ui.world.row("SELECT count(*) FROM audit_log WHERE event='review_recommend' AND tenant_id=%s",
                        ui.t) == (0,)
    ui.client.post(f"/batches/{b}/recommend", content=ui.form(b, digest, a), headers=rita)
    # the model changes after the reviewer looked: the screen refuses the approval
    m2 = ui.world.model(ui.t, state="champion")
    ui.world.admin.execute("UPDATE model_pointer SET champion_id=%s, generation=2 WHERE tenant_id=%s", (m2, ui.t))
    r = ui.client.post(f"/batches/{b}/approve", content=ui.form(b, digest, a), headers=alan)
    assert r.status_code == 409 and "stale" in r.text
    assert ui.world.row("SELECT state FROM batch WHERE id=%s", b) == ("held",)


def test_buttons_follow_roles(ui: UI) -> None:
    b, _, _ = ui.batch()
    rev = ui.client.get(f"/batches/{b}", headers=ui.h("rita", "reviewer")).text
    app = ui.client.get(f"/batches/{b}", headers=ui.h("alan", "approver")).text
    assert "Recommend this batch" in rev and "Approve this batch" not in rev and "Reject this batch" in rev
    assert "Approve this batch" in app and "Recommend this batch" not in app
    r = ui.client.post(f"/batches/{b}/approve", content=ui.form(b, "e" * 64, 1), headers=ui.h("rita", "reviewer"))
    assert r.status_code == 409


class Structure(HTMLParser):
    """Structural accessibility checks. Not a WCAG audit."""

    def __init__(self) -> None:
        super().__init__()
        self.h: list[int] = []
        self.problems: list[str] = []
        self.ids: set[str] = set()
        self.label_for: set[str] = set()
        self.inputs: list[dict[str, str | None]] = []
        self.lang = self.main = self.skip = False
        self.tables = self.captions = 0
        self.th_without_scope = 0
        self._a_text: list[str] | None = None
        self.first_link = True

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "html":
            self.lang = bool(a.get("lang"))
        if tag == "main":
            self.main = True
        if re.fullmatch(r"h[1-6]", tag):
            self.h.append(int(tag[1]))
        if tag == "table":
            self.tables += 1
        if tag == "caption":
            self.captions += 1
        if tag == "th" and "scope" not in a:
            self.th_without_scope += 1
        if a.get("tabindex") not in (None, "0", "-1"):
            self.problems.append("positive tabindex")
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "label" and a.get("for"):
            self.label_for.add(str(a["for"]))
        if tag in ("input", "select", "textarea") and a.get("type") != "hidden":
            self.inputs.append(a)
        if tag == "a":
            if self.first_link:
                self.skip = a.get("href") == "#main"
                self.first_link = False
            self._a_text = []

    def handle_data(self, data: str) -> None:
        if self._a_text is not None:
            self._a_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._a_text is not None:
            if not "".join(self._a_text).strip():
                self.problems.append("link without text")
            self._a_text = None


@pytest.mark.parametrize("path", ["list", "detail", "decided"])
def test_pages_pass_structural_accessibility_checks(ui: UI, path: str) -> None:
    b, digest, a = ui.batch(30)
    h = ui.h("alan", "approver", "reviewer")
    if path == "decided":
        ui.client.post(f"/batches/{b}/reject", content=ui.form(b, digest, a), headers=h)
    text = ui.client.get("/batches" if path == "list" else f"/batches/{b}", headers=h).text
    s = Structure()
    s.feed(text)
    assert s.lang and s.main and s.skip
    assert s.h.count(1) == 1 and s.h[0] == 1
    assert all(b2 - a2 <= 1 for a2, b2 in zip(s.h, s.h[1:], strict=False)), s.h  # no skipped levels
    assert s.tables == s.captions and s.th_without_scope == 0
    assert all(i.get("id") in s.label_for or i.get("aria-label") for i in s.inputs)
    assert not s.problems, s.problems
    assert "<script" not in text
    assert ('<button type="submit">' in text) == (path == "detail")


def test_scripted_review_costs_five_requests_per_batch(ui: UI) -> None:
    """Synthetic workload: a script that lists, opens, recommends, reopens and approves. Not people."""
    b, digest, a = ui.batch(200)
    calls = []
    rita, alan = ui.h("rita", "reviewer"), ui.h("alan", "approver")
    t0 = time.perf_counter()
    calls.append(ui.client.get("/batches", headers=rita))
    calls.append(ui.client.get(f"/batches/{b}", headers=rita))
    calls.append(ui.client.post(f"/batches/{b}/recommend", content=ui.form(b, digest, a), headers=rita))
    calls.append(ui.client.get(f"/batches/{b}", headers=alan))
    calls.append(ui.client.post(f"/batches/{b}/approve", content=ui.form(b, digest, a), headers=alan))
    assert [c.status_code for c in calls] == [200] * 5
    assert time.perf_counter() - t0 < 5
