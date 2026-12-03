"""LAN mode proxy in front of Keycloak: blocked paths, Host check, address rule, header and body pass-through.
A mock upstream stands in for Keycloak. The live path is checked by `scripts/lan_check.sh`."""
import httpx
import pytest
from fastapi.testclient import TestClient

from nullshift.review.kc_gate import blocked, create_gate, lan_address

ADDR, PORT = "192.168.1.9", 8180
seen: list[httpx.Request] = []


def upstream(request: httpx.Request) -> httpx.Response:
    seen.append(request)
    if request.url.path == "/redir":
        return httpx.Response(302, headers={"location": "http://192.168.1.9:8180/next"})
    return httpx.Response(200, headers=[("set-cookie", "a=1; Path=/"), ("set-cookie", "b=2; Path=/")],
                          content=b"ok " + request.content)


@pytest.fixture
def gate() -> TestClient:
    seen.clear()
    app = create_gate("http://127.0.0.1:8180", ADDR, PORT, httpx.MockTransport(upstream))
    return TestClient(app, base_url=f"http://{ADDR}:{PORT}", follow_redirects=False)


def test_double_slash_admin_is_blocked_by_the_rule() -> None:
    # The HTTP test client reads "//admin" as a host name, so the rule is checked directly here
    # and over a real socket by scripts/lan_check.sh.
    assert blocked("//admin/realms") and blocked("///realms/master")


@pytest.mark.parametrize("path", [
    "/admin", "/admin/", "/admin/realms/nullshift", "/ADMIN/master/console/", "/realms/master",
    "/realms/master/protocol/openid-connect/token", "/metrics", "/health/ready",
    "/%61dmin/realms", "/%2561dmin/realms", "/realms/nullshift/../master/x", "/./admin", "/a/../admin",
    "/admin%2Frealms", "/%5cadmin"])
def test_admin_and_monitoring_paths_are_blocked(gate: TestClient, path: str) -> None:
    assert blocked(path), path
    assert gate.get(path).status_code == 403
    assert not seen, "a blocked path must never reach Keycloak"


@pytest.mark.parametrize("path", [
    "/realms/nullshift/protocol/openid-connect/auth", "/realms/nullshift/protocol/openid-connect/certs",
    "/resources/abc/login/keycloak.v2/css/styles.css", "/realms/nullshift/login-actions/authenticate",
    "/administrator", "/adminx"])
def test_sign_in_paths_pass(path: str) -> None:
    assert not blocked(path), path


def test_host_header_must_be_the_configured_address(gate: TestClient) -> None:
    for bad in ("127.0.0.1:8180", "evil.example:8180", f"{ADDR}:8181", f"{ADDR}", "localhost:8180"):
        assert gate.get("/realms/nullshift", headers={"host": bad}).status_code == 421, bad
    assert not seen
    assert gate.get("/realms/nullshift").status_code == 200


def test_request_is_forwarded_with_host_query_form_and_cookies_kept(gate: TestClient) -> None:
    r = gate.post("/realms/nullshift/login-actions/authenticate?session_code=x%2By&execution=1",
                  content=b"username=rita", headers={"cookie": "KC=1", "content-type": "application/x-www-form-urlencoded"})
    assert r.status_code == 200 and r.content == b"ok username=rita"
    up = seen[0]
    assert up.headers["host"] == f"{ADDR}:{PORT}" and up.headers["cookie"] == "KC=1"
    assert up.url.query == b"session_code=x%2By&execution=1" and up.headers["accept-encoding"] == "identity"
    assert [v for k, v in r.headers.multi_items() if k == "set-cookie"] == ["a=1; Path=/", "b=2; Path=/"]


def test_password_grant_is_refused_but_the_code_grant_passes(gate: TestClient) -> None:
    token = "/realms/nullshift/protocol/openid-connect/token"
    for body in ("grant_type=password&username=rita&password=x", "client_id=a&grant_type=password",
                 "grant_type=pass%77ord&username=x", "grant_type=authorization_code&grant_type=password"):
        r = gate.post(token, content=body, headers={"content-type": "application/x-www-form-urlencoded"})
        assert r.status_code == 403, body
    assert not seen
    ok = gate.post(token, content="grant_type=authorization_code&code=c&code_verifier=v",
                   headers={"content-type": "application/x-www-form-urlencoded"})
    assert ok.status_code == 200 and len(seen) == 1


def test_redirects_are_passed_on_not_followed(gate: TestClient) -> None:
    r = gate.get("/redir")
    assert r.status_code == 302 and r.headers["location"] == "http://192.168.1.9:8180/next"
    assert len(seen) == 1


@pytest.mark.parametrize("ok", ["192.168.1.9", "10.1.2.3", "172.16.0.5", "172.31.255.1"])
def test_only_private_lan_addresses_are_accepted(ok: str) -> None:
    assert lan_address(ok) == ok


@pytest.mark.parametrize("bad", ["0.0.0.0", "127.0.0.1", "100.78.182.78", "8.8.8.8", "172.32.0.1",
                                 "169.254.1.1", "::1", "::", "192.168.1", "", "lan", "192.168.1.9/24"])
def test_other_addresses_are_refused(bad: str) -> None:
    with pytest.raises(ValueError):
        lan_address(bad)
