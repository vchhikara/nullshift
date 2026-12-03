# ruff: noqa: F811
"""Browser code flow with PKCE against the real Keycloak (rootless, 127.0.0.1:8180). Skipped when it
is down. It rebuilds the realm `nullshift`: run `scripts/dev.sh start` again afterwards."""
import html
import importlib.util
import os
import re
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from test_review_ui import UI, loaded, ui  # noqa: F401  (fixtures)

from conftest import ROOT, SECRETS, connect
from nullshift.auth.tokens import TokenVerifier
from nullshift.review.app import create_app
from nullshift.review.session import OidcConfig, Sessions

BASE = os.environ.get("NS_KC_URL", "http://127.0.0.1:8180")
REALM = f"{BASE}/realms/nullshift"


def _up() -> bool:
    try:
        return httpx.get(f"{BASE}/realms/master", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _up(), reason="Keycloak is not running")


@pytest.fixture(scope="module")
def kc() -> dict[str, Any]:
    spec = importlib.util.spec_from_file_location("setup_realm", ROOT / "deploy/oidc/setup_realm.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    t, d = uuid.uuid4(), uuid.uuid4()
    pw = mod.main(BASE, Path(SECRETS / "kcadmin").read_text().strip(), str(t), str(d))["password"]
    return {"t": t, "d": d, "pw": pw,
            "jwks": httpx.get(f"{REALM}/protocol/openid-connect/certs").json()}


OIDC = f"{REALM}/protocol/openid-connect"
ME = "http://127.0.0.1:8400"


def test_real_login_logout_and_scope(ui: UI, kc: dict[str, Any]) -> None:
    ui.world.admin.execute("INSERT INTO tenant (id, name) VALUES (%s, 'kc2')", (kc["t"],))
    ui.world.admin.execute("INSERT INTO identity_domain (tenant_id, id, approved_generation,"
                           " reconciled_generation) VALUES (%s, %s, 0, 0)", (kc["t"], kc["d"]))
    b, digest = ui.world.batch(kc["t"], kc["d"])
    ui.world.assessment(kc["t"], b, digest)
    cfg = OidcConfig(f"{OIDC}/auth", f"{OIDC}/token", f"{OIDC}/logout", "nullshift-ui",
                     f"{ME}/auth/callback", f"{ME}/signed-out")
    sessions = Sessions(b"k" * 32, TokenVerifier(kc["jwks"], REALM, "nullshift-api"), cfg)  # type: ignore[arg-type]
    app = TestClient(create_app(sessions.verifier, lambda: connect("ns_release", ui.db), b"p", sessions),
                     base_url=ME, follow_redirects=False)
    start = app.get("/login")
    kcx = httpx.Client(follow_redirects=False)
    page = kcx.get(start.headers["location"])
    assert page.status_code == 200, page.text[:300]
    for ck in kcx.cookies.jar:
        ck.secure = False  # Keycloak marks them Secure. A real browser treats 127.0.0.1 as secure.
    action = html.unescape(re.search(r'id="kc-form-login"[^>]*action="([^"]+)"', page.text).group(1))  # type: ignore[union-attr]
    done = kcx.post(action, data={"username": "rita", "password": kc["pw"]})
    assert done.status_code == 302, re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", done.text))[-600:]
    q = parse_qs(urlparse(done.headers["location"]).query)
    back = app.get("/auth/callback", params={"code": q["code"][0], "state": q["state"][0]})
    assert back.status_code == 303
    assert str(b)[:8] in app.get("/batches").text  # tenant and domain came from the real token
    csrf = re.search(r'name="csrf" value="([^"]+)"', app.get("/batches").text).group(1)  # type: ignore[union-attr]
    out = app.post("/logout", content=f"csrf={csrf}", headers={"content-type": "application/x-www-form-urlencoded"})
    assert out.status_code == 303 and out.headers["location"] == OIDC + "/logout"
    assert app.get("/batches").status_code == 401
    # a code cannot be used twice
    again = TestClient(app.app, base_url=ME, follow_redirects=False)
    r2 = again.get("/login")
    again.get("/auth/callback", params={"code": q["code"][0], "state": parse_qs(urlparse(r2.headers["location"]).query)["state"][0]})
    assert again.get("/batches").status_code == 401
