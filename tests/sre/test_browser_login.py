# ruff: noqa: F811
"""Browser sign-in (SEC-02, T13): code flow with PKCE, signed session cookie, CSRF, fixation, logout.
The token endpoint is a fake that hands out locally signed tokens. A real Keycloak run is in
tests/sec/test_browser_keycloak.py. Real PostgreSQL behind the review app."""
import base64
import hashlib
import re
import time
import uuid
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from test_review_ui import UI, loaded, ui  # noqa: F401  (fixtures)

from conftest import connect
from nullshift.review.app import create_app
from nullshift.review.session import OidcConfig, Sessions
from secfix import Idp

idp = Idp()
KEY = b"session-key-for-tests"
KC = "https://idp.test/realms/nullshift/protocol/openid-connect/logout"


class Browser:
    """A browser with its own cookie jar and a fake token endpoint."""

    def __init__(self, ui: UI, clock: list[float] | None = None) -> None:
        self.ui, self.codes, self.seen_verifiers = ui, {}, []
        self.now = clock if clock is not None else [time.time()]
        cfg = OidcConfig("https://idp.test/auth", "https://idp.test/token", KC, "nullshift-ui",
                         "http://testserver/auth/callback", "http://testserver/signed-out",
                         exchange=self._exchange)
        self.sessions = Sessions(KEY, idp.verifier(), cfg, clock=lambda: self.now[0])
        self.app = create_app(idp.verifier(), lambda: connect("ns_release", ui.db), b"pepper", self.sessions)
        self.c = TestClient(self.app, follow_redirects=False)

    def _exchange(self, code: str, verifier: str) -> str:
        self.seen_verifiers.append(verifier)
        return self.codes.pop(code)  # type: ignore[no-any-return]

    def token(self, sub: str = "rita", *roles: str, **over: Any) -> str:
        return idp.token(sub, self.ui.t, [self.ui.d], list(roles or ["reviewer"]), **over)

    def sign_in(self, token: str, state: str | None = None) -> Any:
        r = self.c.get("/login")
        assert r.status_code == 303
        q = parse_qs(urlparse(r.headers["location"]).query)
        self.codes["code1"] = token
        return self.c.get("/auth/callback", params={"code": "code1", "state": state or q["state"][0]})

    def h(self, sub: str, *roles: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token(sub, *roles)}"}

    def csrf(self, path: str) -> str:
        return re.search(r'name="csrf" value="([^"]+)"', self.c.get(path).text).group(1)  # type: ignore[union-attr]


def test_code_flow_uses_pkce_and_sets_a_locked_down_cookie(ui: UI) -> None:
    br = Browser(ui)
    r = br.c.get("/login")
    q = parse_qs(urlparse(r.headers["location"]).query)
    assert q["response_type"] == ["code"] and q["code_challenge_method"] == ["S256"]
    assert q["redirect_uri"] == ["http://testserver/auth/callback"] and q["client_id"] == ["nullshift-ui"]
    login_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in login_cookie and "samesite=lax" in login_cookie
    br.codes["c"] = br.token()
    done = br.c.get("/auth/callback", params={"code": "c", "state": q["state"][0]})
    assert done.status_code == 303 and done.headers["location"] == "/batches"
    verifier = br.seen_verifiers[0]
    assert base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode() \
        == q["code_challenge"][0]
    sc = [h.lower() for h in done.headers.get_list("set-cookie") if h.startswith("ns_session")]
    assert len(sc) == 1 and "httponly" in sc[0] and "samesite=lax" in sc[0] and "max-age=900" in sc[0]
    assert br.c.get("/batches").status_code == 200
    h = br.c.get("/batches").headers
    assert h["cache-control"] == "no-store" and "default-src 'none'" in h["content-security-policy"]


def test_tenant_and_scope_come_from_the_token_only(ui: UI) -> None:
    b, _, _ = ui.batch()
    mine, other = Browser(ui), Browser(ui)
    assert mine.sign_in(mine.token()).status_code == 303
    assert mine.c.get(f"/batches/{b}").status_code == 200
    stranger = idp.token("eve", ui.world.tenant(), [ui.d], ["reviewer"])
    assert other.sign_in(stranger).status_code == 303
    assert other.c.get(f"/batches/{b}").status_code == 404  # other tenant: nothing is visible
    # a query or form value cannot change the tenant
    assert other.c.get(f"/batches/{b}?tenant={ui.t}").status_code == 404


def test_unauthenticated_browser_is_sent_to_sign_in_and_scripts_get_401(ui: UI) -> None:
    br = Browser(ui)
    r = br.c.get("/batches", headers={"accept": "text/html"})
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert br.c.get("/batches").status_code == 401
    assert br.c.get("/batches", cookies={"ns_session": "x.y"}).status_code == 401


@pytest.mark.parametrize("name, token_args", [
    ("expired", {"exp": int(time.time()) - 60, "iat": int(time.time()) - 400}),
    ("wrong audience", {"aud": "another-api"}),
    ("wrong issuer", {"iss": "https://idp.test/realms/evil"}),
    ("no tenant claim", {"tenant": None}),
])
def test_bad_tokens_never_open_a_session(ui: UI, name: str, token_args: dict[str, Any]) -> None:
    br = Browser(ui)
    r = br.sign_in(br.token(**token_args))
    assert r.status_code == 401 and "Sign in failed" in r.text, name
    assert "ns_session" not in r.headers.get("set-cookie", "")
    assert br.c.get("/batches").status_code == 401
    assert not br.sessions._rows


def test_token_signed_by_another_key_is_refused(ui: UI) -> None:
    br = Browser(ui)
    forged = Idp().token("rita", ui.t, [ui.d], ["reviewer"])  # same kid, different key
    assert br.sign_in(forged).status_code == 401


def test_missing_role_signs_in_but_every_page_is_forbidden(ui: UI) -> None:
    br = Browser(ui)
    tok = idp.token("nobody", ui.t, [ui.d], [])
    assert br.sign_in(tok).status_code == 303
    assert br.c.get("/batches").status_code == 403
    assert br.c.get("/batches").status_code == 403


def test_state_must_match_and_a_login_cannot_be_replayed(ui: UI) -> None:
    br = Browser(ui)
    assert br.sign_in(br.token(), state="not-the-state").status_code == 401
    assert br.c.get("/batches").status_code == 401
    br2 = Browser(ui)  # no login cookie at all (a code pasted into another browser)
    br2.codes["c"] = br2.token()
    assert br2.c.get("/auth/callback", params={"code": "c", "state": "s"}).status_code == 401
    assert br2.c.get("/auth/callback").status_code == 401
    ok = Browser(ui)
    assert ok.sign_in(ok.token()).status_code == 303
    ok.codes["c2"] = ok.token()
    assert ok.c.get("/auth/callback", params={"code": "c2", "state": "x"}).status_code == 401  # cookie gone
    old = Browser(ui, clock=[time.time()])
    r = old.c.get("/login")
    old.now[0] += 301  # the login page stayed open too long
    old.codes["c"] = old.token()
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    assert old.c.get("/auth/callback", params={"code": "c", "state": state}).status_code == 401


def test_post_needs_the_csrf_token(ui: UI) -> None:
    b, digest, a = ui.batch()
    br = Browser(ui)
    br.sign_in(br.token())
    body = f"version=0&digest={digest}&assessment={a}"
    hdr = {"content-type": "application/x-www-form-urlencoded"}
    for bad in (body, body + "&csrf=", body + "&csrf=wrong"):
        assert br.c.post(f"/batches/{b}/recommend", content=bad, headers=hdr).status_code == 403
    other = Browser(ui)  # a token that belongs to someone else's session
    other.sign_in(other.token("rita2"))
    foreign = other.csrf(f"/batches/{b}")
    assert br.c.post(f"/batches/{b}/recommend", content=body + f"&csrf={foreign}", headers=hdr).status_code == 403
    assert ui.world.row("SELECT count(*) FROM audit_log WHERE event='review_recommend' AND tenant_id=%s",
                        ui.t) == (0,)
    good = br.csrf(f"/batches/{b}")
    assert br.c.post(f"/batches/{b}/recommend", content=body + f"&csrf={good}", headers=hdr).status_code == 200
    assert ui.world.row("SELECT count(*) FROM audit_log WHERE event='review_recommend' AND tenant_id=%s",
                        ui.t) == (1,)


def test_the_form_carries_the_csrf_token_and_bearer_needs_none(ui: UI) -> None:
    b, digest, a = ui.batch()
    br = Browser(ui)
    br.sign_in(br.token())
    assert br.csrf(f"/batches/{b}")
    # a Bearer request has no ambient credential, so it needs no CSRF token and the cookie is ignored
    r = br.c.post(f"/batches/{b}/recommend", content=ui.form(b, digest, a), headers=br.h("rita", "reviewer"))
    assert r.status_code == 200
    stranger = idp.token("eve", ui.world.tenant(), [ui.d], ["reviewer"])
    r = br.c.get(f"/batches/{b}", headers={"Authorization": f"Bearer {stranger}"})
    assert r.status_code == 404  # the Bearer identity won, not the cookie


def test_session_fixation_is_closed(ui: UI) -> None:
    attacker = Browser(ui)
    attacker.sign_in(attacker.token("mallory"))
    planted = attacker.c.cookies["ns_session"]
    victim = Browser(ui)
    victim.c.cookies.set("ns_session", "forged.0000")
    assert victim.c.get("/batches").status_code == 401  # a forged id gives nothing
    victim.c.cookies.clear()
    victim.c.cookies.set("ns_session", planted, domain="testserver.local")  # the attacker plants a cookie before login
    r = victim.sign_in(victim.token("victim"))
    assert r.status_code == 303
    fresh = victim.c.cookies["ns_session"]
    assert fresh != planted
    # the id from before login never turns into the victim's session
    assert len(victim.sessions._rows) == 1
    assert victim.sessions.get(planted) is None
    # a validly signed id that the server never issued is refused
    unissued = victim.sessions.seal("a" * 43)
    assert victim.c.get("/batches", cookies={"ns_session": unissued}).status_code == 401


def test_logout_ends_the_session_everywhere(ui: UI) -> None:
    b, digest, a = ui.batch()
    br = Browser(ui)
    br.sign_in(br.token())
    cookie = br.c.cookies["ns_session"]
    token = br.csrf("/batches")
    assert 'action="/logout"' in br.c.get("/batches").text
    assert br.c.post("/logout", content="csrf=bad", headers={"content-type": "application/x-www-form-urlencoded"}
                     ).status_code == 403
    assert br.c.get("/batches").status_code == 200  # a failed logout did not end it
    r = br.c.post("/logout", content=f"csrf={token}", headers={"content-type": "application/x-www-form-urlencoded"})
    assert r.status_code == 303 and r.headers["location"] == KC
    assert "ns_session" in r.headers["set-cookie"] and "Max-Age=0" in r.headers["set-cookie"]
    replay = TestClient(br.app, follow_redirects=False)  # the old cookie sent from elsewhere
    assert replay.get("/batches", cookies={"ns_session": cookie}).status_code == 401
    assert replay.post(f"/batches/{b}/recommend", cookies={"ns_session": cookie},
                       content=f"csrf={token}&version=0&digest={digest}&assessment={a}",
                       headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 401
    assert not br.sessions._rows


def test_session_is_short_lived_and_never_outlives_the_token(ui: UI) -> None:
    clock = [time.time()]
    br = Browser(ui, clock)
    br.sign_in(br.token())
    assert br.c.get("/batches").status_code == 200
    clock[0] += 901
    assert br.c.get("/batches").status_code == 401
    short = Browser(ui, [time.time()])
    short.sign_in(short.token(exp=int(time.time()) + 60))  # token ends in 60 s
    assert short.c.get("/batches").status_code == 200
    short.now[0] += 61
    assert short.c.get("/batches").status_code == 401


def test_api_is_bearer_only_json_with_the_same_refusals(ui: UI) -> None:
    b, digest, a = ui.batch(30)
    br = Browser(ui)
    br.sign_in(br.token())
    assert br.c.get("/api/batches").status_code == 401  # the cookie does not open /api
    rita, alan = br.h("rita", "reviewer"), br.h("alan", "approver")
    lst = br.c.get("/api/batches", headers=rita).json()
    assert lst["total"] >= 1 and {"id", "version", "sealed", "rows", "blocking"} <= set(lst["rows"][0])
    d = br.c.get(f"/api/batches/{b}", headers=rita).json()
    assert d["digest"] == digest and d["assessment"]["id"] == a and d["actions"] == ["recommend", "reject"]
    assert d["assessment"]["impact"]["effects_total"] == 30
    assert all(e["identity"].startswith("emp-") for e in d["assessment"]["impact"]["effects"])
    assert "E0000" not in str(d)
    body = {"version": 0, "digest": digest, "assessment": a}
    stale = br.c.post(f"/api/batches/{b}/approve", json={**body, "version": 3}, headers=alan)
    assert stale.status_code == 409 and stale.json()["ok"] is False
    assert br.c.post(f"/api/batches/{b}/approve", json=body, headers=alan).status_code == 409  # no recommendation
    assert br.c.post(f"/api/batches/{b}/recommend", json=body, headers=rita).json()["ok"] is True
    assert br.c.post(f"/api/batches/{b}/approve", json=body, headers=alan).json()["ok"] is True
    assert br.c.post(f"/api/batches/{b}/approve", json={}, headers=alan).status_code == 400
    assert br.c.get(f"/api/batches/{uuid.uuid4()}", headers=rita).status_code == 404


def test_api_state_filter_and_decision_log(ui: UI) -> None:
    b, digest, a = ui.batch(10)
    br = Browser(ui)
    rita, alan = br.h("rita", "reviewer"), br.h("alan", "approver")
    held = br.c.get("/api/batches", headers=rita).json()
    assert {r["state"] for r in held["rows"]} == {"held"}
    assert br.c.get("/api/batches?state=bogus", headers=rita).status_code == 422
    assert br.c.get("/api/log", headers=rita).json()["total"] == 0
    body = {"version": 0, "digest": digest, "assessment": a}
    assert br.c.post(f"/api/batches/{b}/recommend", json=body, headers=rita).json()["ok"] is True
    assert br.c.post(f"/api/batches/{b}/approve", json=body, headers=alan).json()["ok"] is True
    hist = br.c.get(f"/api/batches/{b}", headers=rita).json()["history"]
    rec = next(h for h in hist if h["event"] == "review_recommend")
    assert rec["who"] and rec["who"] == rec["who"].strip()  # the reviewer's name, kept beside the subject id
    everything = br.c.get("/api/batches?state=all", headers=rita).json()
    assert str(b) in {r["id"] for r in everything["rows"]} and everything["total"] > held["total"] - 1
    assert str(b) not in {r["id"] for r in br.c.get("/api/batches", headers=rita).json()["rows"]}
    log = br.c.get("/api/log", headers=rita).json()
    assert log["counts"] == {"approve": 1}
    assert log["total"] == 1 and log["rows"][0] == {
        "batch": str(b), "version": 0, "verdict": "approve", "reviewer": "alan",
        "at": log["rows"][0]["at"], "digest": digest}
    assert br.c.get("/api/log").status_code == 401
