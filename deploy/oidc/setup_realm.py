"""Create the `nullshift` realm in a local Keycloak (dev mode, 127.0.0.1 only).

Usage: python deploy/oidc/setup_realm.py <base_url> <admin_password> <tenant_uuid> <domain_uuid>
Creates: realm roles reviewer and approver, client `nullshift-api` (audience mapper, tenant and
domains attribute mappers, password grant for tests), client `nullshift-ui` (browser code flow with
PKCE S256, exact redirect URIs for the review app on 8400 and the Rust UI on 8500, plus the Rust UI
on the LAN address when NS_LAN_IP is set), users rita
(reviewer) and alan (approver). The test password is
random and printed once as JSON on stdout. Nothing is written to disk.

Production mode (NS_REALM_PRODUCTION=1): the script never deletes a realm (it stops when `nullshift`
exists), `nullshift-api` has no password grant, no demo users are made, the realm requires https
(sslRequired=all) and has brute-force protection. The redirect addresses come from NS_REVIEW_PUBLIC_URL
and NS_UI_PUBLIC_URL (https only, at least one). Create the people in the Keycloak console with the
attributes `tenant` and `domains` and the realm role `reviewer` or `approver`.
"""
import json
import os
import secrets
import sys
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse

import httpx


def plan(env: Mapping[str, str]) -> dict[str, Any]:
    """What differs between a development realm and a production realm. Pure, so tests can check it."""
    if env.get("NS_REALM_PRODUCTION") != "1":
        ui = {"http://127.0.0.1:8400": "/auth/callback", "http://127.0.0.1:8500": "/callback"}
        if lan := env.get("NS_LAN_IP"):  # LAN mode: exact URIs for that one address, never a wildcard
            from nullshift.review.kc_gate import lan_address
            ui[f"http://{lan_address(lan)}:8500"] = "/callback"
        return {"production": False, "ui": ui, "direct_grant": True, "demo_users": True,
                "realm": {"accessTokenLifespan": 300}}
    ui = {}
    for key, path in (("NS_REVIEW_PUBLIC_URL", "/auth/callback"), ("NS_UI_PUBLIC_URL", "/callback")):
        if url := env.get(key, "").rstrip("/"):
            u = urlparse(url)
            if u.scheme != "https" or not u.hostname or u.path or u.query or u.fragment or "*" in url:
                raise SystemExit(f"refuse: {key} must be https://host[:port] with no path and no wildcard")
            ui[url] = path
    if not ui:
        raise SystemExit("refuse: production mode needs NS_REVIEW_PUBLIC_URL or NS_UI_PUBLIC_URL")
    return {"production": True, "ui": ui, "direct_grant": False, "demo_users": False,
            "realm": {"accessTokenLifespan": 300, "sslRequired": "all", "bruteForceProtected": True}}


def main(base: str, admin_pw: str, tenant: str, domain: str) -> dict[str, str]:
    p = plan(os.environ)
    c = httpx.Client(base_url=base, timeout=30)
    tok = c.post("/realms/master/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": "admin-cli", "username": "admin",
        "password": admin_pw}).raise_for_status().json()["access_token"]
    c.headers["Authorization"] = f"Bearer {tok}"
    realm = "nullshift"
    if c.get(f"/admin/realms/{realm}").status_code == 200:
        if p["production"]:
            raise SystemExit("refuse: the realm nullshift exists. Production mode never deletes a realm")
        c.delete(f"/admin/realms/{realm}").raise_for_status()
    c.post("/admin/realms", json={"realm": realm, "enabled": True, **p["realm"]}).raise_for_status()
    prof = c.get(f"/admin/realms/{realm}/users/profile").raise_for_status().json()
    prof["unmanagedAttributePolicy"] = "ENABLED"  # tenant and domains are admin-set attributes
    c.put(f"/admin/realms/{realm}/users/profile", json=prof).raise_for_status()
    for r in ("reviewer", "approver"):
        c.post(f"/admin/realms/{realm}/roles", json={"name": r}).raise_for_status()

    def mapper(name: str, typ: str, cfg: dict[str, str]) -> dict[str, object]:
        return {"name": name, "protocol": "openid-connect", "protocolMapper": typ,
                "config": {"access.token.claim": "true", "id.token.claim": "false",
                           "introspection.token.claim": "true", **cfg}}
    mappers = [
        mapper("aud", "oidc-audience-mapper", {"included.custom.audience": "nullshift-api"}),
        mapper("tenant", "oidc-usermodel-attribute-mapper", {
            "user.attribute": "tenant", "claim.name": "tenant", "jsonType.label": "String"}),
        mapper("domains", "oidc-usermodel-attribute-mapper", {
            "user.attribute": "domains", "claim.name": "domains",
            "jsonType.label": "String", "multivalued": "true"})]
    c.post(f"/admin/realms/{realm}/clients", json={
        "clientId": "nullshift-api", "publicClient": True, "directAccessGrantsEnabled": p["direct_grant"],
        "standardFlowEnabled": False, "fullScopeAllowed": True,
        "protocolMappers": mappers}).raise_for_status()
    ui: dict[str, str] = p["ui"]
    c.post(f"/admin/realms/{realm}/clients", json={
        "clientId": "nullshift-ui", "publicClient": True, "directAccessGrantsEnabled": False,
        "standardFlowEnabled": True, "fullScopeAllowed": True,
        "redirectUris": [o + path for o, path in ui.items()],
        "attributes": {"pkce.code.challenge.method": "S256",
                       "post.logout.redirect.uris": "##".join(o + "/signed-out" for o in ui)},
        "protocolMappers": mappers}).raise_for_status()
    pw = secrets.token_urlsafe(16)
    if not p["demo_users"]:
        return {}
    for user, role in (("rita", "reviewer"), ("alan", "approver")):
        c.post(f"/admin/realms/{realm}/users", json={
            "username": user, "enabled": True, "email": f"{user}@example.test",
            "firstName": user, "lastName": "Test", "emailVerified": True,
            "attributes": {"tenant": [tenant], "domains": [domain]},
            "credentials": [{"type": "password", "value": pw, "temporary": False}]
        }).raise_for_status()
        uid = c.get(f"/admin/realms/{realm}/users", params={"username": user}).json()[0]["id"]
        rr = c.get(f"/admin/realms/{realm}/roles/{role}").json()
        c.post(f"/admin/realms/{realm}/users/{uid}/role-mappings/realm", json=[rr]
               ).raise_for_status()
    return {"password": pw}


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:5])))
