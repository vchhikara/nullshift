# ruff: noqa: F811
"""API-04, SEC-04: negative and malformed input against the Python review app (pages and /api).

Every case must end in a clean refusal (4xx), never a 500, and must leave the database unchanged.
Real PostgreSQL behind the app. Fixtures come from test_review_ui.
"""
import base64
import json
import logging
import time
import uuid
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from test_review_ui import UI, idp, loaded, ui  # noqa: F401  (fixtures)

from conftest import connect
from nullshift.review.app import create_app

HEADERS = ("cache-control", "x-content-type-options", "referrer-policy", "content-security-policy",
           "x-frame-options")


def state(ui: UI, b: uuid.UUID) -> tuple[Any, ...]:
    return ui.world.row("SELECT state, version FROM batch WHERE id=%s", b)  # type: ignore[return-value]


def decisions(ui: UI) -> int:
    return int(ui.world.row("SELECT count(*) FROM decision WHERE tenant_id=%s", ui.t)[0])  # type: ignore[index]


def client(ui: UI) -> TestClient:
    return TestClient(create_app(idp.verifier(), lambda: connect("ns_release", ui.db), b"pepper"),
                      raise_server_exceptions=False)


def jwt_parts(tok: str) -> list[str]:
    return tok.split(".")


def b64(d: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()


# ---- bad credentials ------------------------------------------------------------------------

def bad_tokens(ui: UI) -> list[tuple[str, str]]:
    good = idp.token("rita", ui.t, [ui.d], ["reviewer"])
    h, p, s = jwt_parts(good)
    return [
        ("empty bearer", "Bearer "),
        ("bearer only", "Bearer"),
        ("basic scheme", "Basic cml0YTpwdw=="),
        ("token scheme", f"Token {good}"),
        ("two words", f"Bearer {good} extra"),
        ("garbage", "Bearer not.a.jwt"),
        ("one segment", "Bearer abcdef"),
        ("truncated", f"Bearer {good[:-10]}"),
        ("signature stripped", f"Bearer {h}.{p}."),
        ("signature swapped", f"Bearer {h}.{p}.{'A' * len(s)}"),
        ("alg none", f"Bearer {b64({'alg': 'none', 'typ': 'JWT'})}.{p}."),
        ("alg HS256", f"Bearer {b64({'alg': 'HS256', 'typ': 'JWT'})}.{p}.{s}"),
        ("payload not json", f"Bearer {h}.{b64({'x': 1})[:-2]}.{s}"),
        ("one megabyte", "Bearer " + "A" * 1_000_000),
        ("null bytes", "Bearer " + chr(0) * 3),
        ("unicode", "Bearer " + chr(0x202e) + chr(0) + "tok"),
    ]


def test_every_malformed_token_gives_401_and_no_server_error(ui: UI) -> None:
    c = client(ui)
    b, _, _ = ui.batch(3)
    for name, value in bad_tokens(ui):
        for path in ("/batches", f"/batches/{b}", "/api/batches", f"/api/batches/{b}", "/api/log"):
            try:
                r = c.get(path, headers={"Authorization": value})
            except Exception as e:  # noqa: BLE001  httpx refuses some header values itself: that is also a refusal
                assert "header" in str(e).lower() or "ascii" in str(e).lower(), (name, e)
                continue
            assert r.status_code == 401, (name, path, r.status_code)
    assert state(ui, b) == ("held", 0)


def test_expired_wrong_audience_wrong_issuer_and_unsigned_claims_are_refused(ui: UI) -> None:
    c = client(ui)
    for over in ({"exp": int(time.time()) - 5}, {"aud": "other"}, {"iss": "https://evil.test"}, {"tenant": None}):
        tok = idp.token("rita", ui.t, [ui.d], ["reviewer"], **over)
        assert c.get("/api/batches", headers={"Authorization": f"Bearer {tok}"}).status_code == 401, over


# ---- security headers and methods -----------------------------------------------------------

@pytest.mark.parametrize("path", ["/batches", "/nothing-here", "/api/batches", "/api/log", "/signed-out"])
def test_security_headers_are_on_every_answer_including_errors(ui: UI, path: str) -> None:
    r = client(ui).get(path)
    for h in HEADERS:
        assert h in r.headers, (path, h)
    assert r.headers["cache-control"] == "no-store"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert "script" not in r.text.lower() or "<script" not in r.text.lower()


@pytest.mark.parametrize("method", ["put", "delete", "patch"])
def test_unsupported_methods_are_refused(ui: UI, method: str) -> None:
    b, _, _ = ui.batch(3)
    c = client(ui)
    for path in ("/batches", f"/batches/{b}", f"/api/batches/{b}/approve"):
        r = getattr(c, method)(path, headers=ui.h("alan", "approver"))
        assert r.status_code in (404, 405), (path, r.status_code)


# ---- bad parameters --------------------------------------------------------------------------

@pytest.mark.parametrize("page", ["-1", "0", "abc", "1e9", "99999999999999999999", "%00", "1;drop table batch"])
def test_odd_page_numbers_never_give_a_server_error(ui: UI, page: str) -> None:
    b, _, _ = ui.batch(3)
    c, h = client(ui), ui.h("rita", "reviewer")
    for path in ("/batches", f"/batches/{b}", "/api/batches", f"/api/batches/{b}", "/api/log"):
        r = c.get(path, params={"page": page}, headers=h)
        assert r.status_code in (200, 400, 422), (path, page, r.status_code)


@pytest.mark.parametrize("state_arg", ["x", "ALL", "held;", "all all", "%27", ""])
def test_the_state_filter_accepts_only_held_or_all(ui: UI, state_arg: str) -> None:
    r = client(ui).get("/api/batches", params={"state": state_arg}, headers=ui.h("rita", "reviewer"))
    assert r.status_code == 422


@pytest.mark.parametrize("ident", ["not-a-uuid", "1", "../../etc/passwd", "%00", "0" * 36, "g" * 36])
def test_bad_batch_ids_are_refused_before_the_database(ui: UI, ident: str) -> None:
    c, h = client(ui), ui.h("rita", "reviewer")
    for path in (f"/batches/{ident}", f"/api/batches/{ident}"):
        assert c.get(path, headers=h).status_code in (404, 422), path
    assert c.post(f"/api/batches/{ident}/approve", headers=h, json={}).status_code in (404, 422)


def test_a_batch_that_does_not_exist_is_404_and_leaks_nothing(ui: UI) -> None:
    r = client(ui).get(f"/api/batches/{uuid.uuid4()}", headers=ui.h("rita", "reviewer"))
    assert r.status_code == 404 and r.json() == {"detail": "no such batch"}


# ---- bad decision bodies ---------------------------------------------------------------------

def good_body(ui: UI, b: uuid.UUID, digest: str, a: int) -> dict[str, Any]:
    return {"version": 0, "digest": digest, "assessment": a}


def test_bad_json_bodies_give_400_and_change_nothing(ui: UI) -> None:
    b, _digest, _a = ui.batch(3)
    c, h = client(ui), {**ui.h("alan", "approver"), "content-type": "application/json"}
    bodies: list[bytes] = [b"", b"{", b"null", b"[]", b"1", b'"x"', b'{"version":"x"}', b'{"version":null}',
                           b'{"version":1.5,"digest":"d"}', b"\xff\xfe\x00", b'{"version":' + b"9" * 400 + b"}",
                           b"[" * 100000, b'{"a":' * 50000]
    for body in bodies:
        r = c.post(f"/api/batches/{b}/approve", headers=h, content=body)
        assert r.status_code in (400, 409, 413, 422), (body[:30], r.status_code)
    assert state(ui, b) == ("held", 0) and decisions(ui) == 0


@pytest.mark.parametrize("field,value", [
    ("version", -1), ("version", 2**31), ("version", 2**63), ("version", 2**70), ("version", True),
    ("assessment", -5), ("assessment", 2**63), ("assessment", 2**70), ("assessment", 0),
    ("digest", ""), ("digest", "x" * 100000), ("digest", "\x00"), ("digest", None), ("digest", 5),
    ("digest", "F" * 64), ("digest", "'; drop table batch; --")])
def test_out_of_range_or_wrong_type_fields_are_refused_cleanly(ui: UI, field: str, value: Any) -> None:
    b, digest, a = ui.batch(3)
    body = good_body(ui, b, digest, a)
    body[field] = value
    c = client(ui)
    for action in ("approve", "reject", "recommend"):
        if field == "assessment" and value == 0 and action == "reject":
            continue  # a rejection names no assessment: 0 is the normal value
        role = "approver" if action == "approve" else "reviewer"
        r = c.post(f"/api/batches/{b}/{action}", headers=ui.h("zed", role), json=body)
        assert r.status_code in (400, 409, 413, 422), (field, value, action, r.status_code, r.text[:80])
    assert state(ui, b) == ("held", 0) and decisions(ui) == 0


def test_an_unknown_action_is_refused(ui: UI) -> None:
    b, digest, a = ui.batch(3)
    c = client(ui)
    for action in ("delete", "APPROVE", "approve%20", "..", "supersede"):
        r = c.post(f"/api/batches/{b}/{action}", headers=ui.h("alan", "approver"),
                   json=good_body(ui, b, digest, a))
        assert r.status_code in (400, 404, 405, 422), (action, r.status_code)
    assert state(ui, b) == ("held", 0)


def test_form_posts_with_bad_bodies_give_400_and_change_nothing(ui: UI) -> None:
    b, _digest, _a = ui.batch(3)
    c, h = client(ui), ui.h("alan", "approver")
    for body in (b"", b"version=x&digest=d", b"version=0", b"\xff\xfe=1", b"version=0&digest=" + b"A" * 70000,
                 b"version=" + b"9" * 500 + b"&digest=d&assessment=1", b"&&&===", b"version=0&version=1"):
        r = c.post(f"/batches/{b}/approve", headers=h, content=body)
        assert r.status_code in (400, 409, 413, 422), (body[:30], r.status_code)
    assert state(ui, b) == ("held", 0) and decisions(ui) == 0


def test_a_body_over_the_limit_is_refused_with_413(ui: UI) -> None:
    b, _digest, _a = ui.batch(3)
    big = b"version=0&digest=" + b"A" * (2 * 1024 * 1024)
    r = client(ui).post(f"/batches/{b}/approve", headers=ui.h("alan", "approver"), content=big)
    assert r.status_code == 413
    r = client(ui).post(f"/api/batches/{b}/approve", headers=ui.h("alan", "approver"),
                        content=b'{"digest":"' + b"A" * (2 * 1024 * 1024) + b'"}')
    assert r.status_code == 413


# ---- stale, wrong digest, replay, wrong tenant, roles ---------------------------------------

def test_stale_version_and_wrong_digest_are_refused_and_nothing_changes(ui: UI) -> None:
    b, digest, a = ui.batch(3)
    c, h = client(ui), ui.h("rita", "reviewer")
    assert c.post(f"/api/batches/{b}/recommend", headers=h, json={**good_body(ui, b, digest, a), "version": 7}
                  ).status_code == 409
    assert c.post(f"/api/batches/{b}/recommend", headers=h, json={**good_body(ui, b, digest, a), "digest": "e" * 64}
                  ).status_code == 409
    assert state(ui, b) == ("held", 0) and decisions(ui) == 0


def test_a_decision_cannot_be_replayed(ui: UI) -> None:
    b, digest, a = ui.batch(3)
    c = client(ui)
    body = good_body(ui, b, digest, a)
    assert c.post(f"/api/batches/{b}/reject", headers=ui.h("rita", "reviewer"), json=body).status_code == 200
    again = c.post(f"/api/batches/{b}/reject", headers=ui.h("rita", "reviewer"), json=body)
    assert again.status_code == 409 and again.json()["ok"] is False
    assert decisions(ui) == 1


def test_another_tenant_cannot_see_or_decide(ui: UI) -> None:
    b, digest, a = ui.batch(3)
    other = ui.world.tenant()
    c = client(ui)
    h = ui.h("mallory", "approver", "reviewer", tenant=other, domains=[ui.d])
    assert c.get(f"/api/batches/{b}", headers=h).status_code == 404
    r = c.post(f"/api/batches/{b}/reject", headers=h, json=good_body(ui, b, digest, a))
    assert r.status_code in (404, 409)
    assert state(ui, b) == ("held", 0) and decisions(ui) == 0
    assert c.get("/api/batches", headers=h).json()["total"] == 0


def test_a_reviewer_cannot_approve_and_an_approver_cannot_approve_without_a_recommendation(ui: UI) -> None:
    b, digest, a = ui.batch(3)
    c = client(ui)
    body = good_body(ui, b, digest, a)
    assert c.post(f"/api/batches/{b}/approve", headers=ui.h("rita", "reviewer"), json=body).status_code == 409
    assert c.post(f"/api/batches/{b}/approve", headers=ui.h("alan", "approver"), json=body).status_code == 409
    assert state(ui, b) == ("held", 0)


def test_the_same_person_cannot_recommend_and_approve(ui: UI) -> None:
    b, digest, a = ui.batch(3)
    c = client(ui)
    body = good_body(ui, b, digest, a)
    both = ui.h("pat", "reviewer", "approver")
    assert c.post(f"/api/batches/{b}/recommend", headers=both, json=body).status_code == 200
    r = c.post(f"/api/batches/{b}/approve", headers=both, json=body)
    assert r.status_code == 409
    assert state(ui, b) == ("held", 0)


def test_no_error_text_leaks_internals(ui: UI) -> None:
    b, digest, a = ui.batch(3)
    r = client(ui).post(f"/api/batches/{b}/approve", headers=ui.h("alan", "approver"),
                        json={**good_body(ui, b, digest, a), "version": 2**70})
    for word in ("Traceback", "psycopg", "postgres", "SELECT ", "/home/", "ns_release"):
        assert word not in r.text, word


# ---- health, request id, log, HSTS -----------------------------------------------------------

def test_health_needs_no_sign_in_and_readiness_follows_the_database(ui: UI) -> None:
    c = client(ui)
    assert c.get("/healthz").json() == {"status": "ok"}
    assert c.get("/readyz").json() == {"status": "ready"}

    def broken() -> Any:
        raise psycopg.OperationalError("password=hunter2 host=db")

    down = TestClient(create_app(idp.verifier(), broken, b"pepper"), raise_server_exceptions=False)
    r = down.get("/readyz")
    assert r.status_code == 503 and r.json() == {"status": "not ready", "why": "database"}
    assert "hunter2" not in r.text
    assert down.get("/healthz").status_code == 200, "liveness does not depend on the database"


def test_every_answer_has_a_new_request_id_and_the_log_has_no_secret(ui: UI, caplog: pytest.LogCaptureFixture) -> None:
    c = client(ui)
    h = ui.h("rita", "reviewer")
    with caplog.at_level(logging.INFO, logger="nullshift.review"):
        ids = {c.get("/api/batches?page=2&state=held", headers=h).headers["x-request-id"] for _ in range(5)}
        c.get("/healthz", headers={"Authorization": "Bearer SECRET-TOKEN-VALUE", "Cookie": "ns_session=SECRET-COOKIE"})
    assert len(ids) == 5
    text = json.dumps([r.__dict__.get("fields") for r in caplog.records])
    assert "SECRET" not in text and "page=2" not in text and "Bearer" not in text
    rec = [r.__dict__["fields"] for r in caplog.records if r.getMessage() == "request"]
    assert rec and {"request_id", "method", "path", "status", "ms"} <= set(rec[0])


def test_an_https_site_sends_hsts_and_an_http_site_does_not(ui: UI) -> None:
    from nullshift.review.session import OidcConfig, Sessions
    for scheme, want in (("https", True), ("http", False)):
        cfg = OidcConfig("x", "y", "z", "nullshift-ui", f"{scheme}://site.test/auth/callback", f"{scheme}://site.test/signed-out")
        app = create_app(idp.verifier(), lambda: connect("ns_release", ui.db), b"p", Sessions(b"k" * 16, idp.verifier(), cfg))
        r = TestClient(app).get("/healthz")
        assert ("strict-transport-security" in r.headers) is want


def test_the_python_screen_shows_plain_words_and_no_raw_names(ui: UI) -> None:
    b, _digest, _v = ui.batch()
    h = ui.h("rita", "reviewer")
    detail = ui.client.get(f"/batches/{b}", headers=h).text
    lst = ui.client.get("/batches", headers=h).text
    for raw in ("manager_id", ">update<", "n_changes", "n_dept", "blocking_violations", "Blocking violations",
                "State held", ">Rows<"):
        assert raw not in detail + lst, raw
    for plain in ("Manager", "Change existing access", "Blocking problems", "Employee records",
                  "State: Waiting for a decision"):
        assert plain in detail + lst, plain
