"""SEC-02 against a real Keycloak 26.8.2 (rootless, dev mode, 127.0.0.1:8180). Skipped when it is
not running. Start: see docs/evidence/keycloak-rootless.md."""
import importlib.util
import os
import uuid
from pathlib import Path

import httpx
import pytest

from conftest import ROOT, SECRETS, World, connect
from nullshift.auth import release as authz
from nullshift.auth.tokens import TokenVerifier, Unauthenticated

BASE = os.environ.get("NS_KC_URL", "http://127.0.0.1:8180")
REALM = f"{BASE}/realms/nullshift"


def _up() -> bool:
    try:
        return httpx.get(f"{BASE}/realms/master", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _up(), reason="Keycloak is not running")


@pytest.fixture(scope="module")
def kc() -> dict[str, object]:
    spec = importlib.util.spec_from_file_location("setup_realm",
                                                  ROOT / "deploy/oidc/setup_realm.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    t, d = uuid.uuid4(), uuid.uuid4()
    pw = mod.main(BASE, Path(SECRETS / "kcadmin").read_text().strip(), str(t), str(d))["password"]
    jwks = httpx.get(f"{REALM}/protocol/openid-connect/certs").json()
    return {"t": t, "d": d, "pw": pw, "jwks": jwks}


def login(kc: dict[str, object], user: str, pw: str | None = None) -> str:
    r = httpx.post(f"{REALM}/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": "nullshift-api", "username": user,
        "password": pw or kc["pw"]})
    r.raise_for_status()
    return str(r.json()["access_token"])


def test_real_tokens_drive_two_person_release(db: str, world: World, kc: dict[str, object]) -> None:
    ver = TokenVerifier(kc["jwks"], REALM, "nullshift-api")  # type: ignore[arg-type]
    rita, alan = ver.verify(login(kc, "rita")), ver.verify(login(kc, "alan"))
    assert rita.roles == {"reviewer"} and alan.roles == {"approver"}
    assert rita.tenant == kc["t"] and rita.domains == {kc["d"]}
    # seed a batch in the tenant and domain named by the token claims
    t, d = kc["t"], kc["d"]
    world.admin.execute("INSERT INTO tenant (id, name) VALUES (%s, 'kc')", (t,))
    world.admin.execute("INSERT INTO identity_domain (tenant_id, id, approved_generation,"
                        " reconciled_generation) VALUES (%s, %s, 0, 0)", (t, d))
    b, digest = world.batch(t, d)  # type: ignore[arg-type]
    a = world.assessment(t, b, digest, recommend=False)  # type: ignore[arg-type]
    with connect("ns_release", db) as c:
        with pytest.raises(authz.Forbidden):
            authz.approve(c, alan, b, 0, digest, a)  # no recommendation yet
        authz.recommend(c, rita, b, 0, digest, a)
        assert authz.approve(c, alan, b, 0, digest, a) == 1
    assert world.row("SELECT reviewer FROM decision WHERE batch_id=%s", b) == ("alan",)


def test_real_token_with_wrong_audience_or_issuer_is_refused(kc: dict[str, object]) -> None:
    tok = login(kc, "rita")
    with pytest.raises(Unauthenticated):
        TokenVerifier(kc["jwks"], REALM, "other-api").verify(tok)  # type: ignore[arg-type]
    with pytest.raises(Unauthenticated):
        TokenVerifier(kc["jwks"], BASE + "/realms/evil", "nullshift-api").verify(tok)  # type: ignore[arg-type]


def test_wrong_password_gets_no_token(kc: dict[str, object]) -> None:
    with pytest.raises(httpx.HTTPStatusError):
        login(kc, "rita", "wrong")
