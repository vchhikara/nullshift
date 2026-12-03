"""Create the `nullshift` realm in a local Keycloak (dev mode, 127.0.0.1 only).

Usage: python deploy/oidc/setup_realm.py <base_url> <admin_password> <tenant_uuid> <domain_uuid>
Creates: realm roles reviewer and approver, client `nullshift-api` (audience mapper, tenant and
domains attribute mappers), users rita (reviewer) and alan (approver). The test password is
random and printed once as JSON on stdout. Nothing is written to disk.
"""
import json
import secrets
import sys

import httpx


def main(base: str, admin_pw: str, tenant: str, domain: str) -> dict[str, str]:
    c = httpx.Client(base_url=base, timeout=30)
    tok = c.post("/realms/master/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": "admin-cli", "username": "admin",
        "password": admin_pw}).raise_for_status().json()["access_token"]
    c.headers["Authorization"] = f"Bearer {tok}"
    realm = "nullshift"
    if c.get(f"/admin/realms/{realm}").status_code == 200:
        c.delete(f"/admin/realms/{realm}").raise_for_status()
    c.post("/admin/realms", json={"realm": realm, "enabled": True, "accessTokenLifespan": 300}
           ).raise_for_status()
    prof = c.get(f"/admin/realms/{realm}/users/profile").raise_for_status().json()
    prof["unmanagedAttributePolicy"] = "ENABLED"  # tenant and domains are admin-set attributes
    c.put(f"/admin/realms/{realm}/users/profile", json=prof).raise_for_status()
    for r in ("reviewer", "approver"):
        c.post(f"/admin/realms/{realm}/roles", json={"name": r}).raise_for_status()

    def mapper(name: str, typ: str, cfg: dict[str, str]) -> dict[str, object]:
        return {"name": name, "protocol": "openid-connect", "protocolMapper": typ,
                "config": {"access.token.claim": "true", "id.token.claim": "false",
                           "introspection.token.claim": "true", **cfg}}
    c.post(f"/admin/realms/{realm}/clients", json={
        "clientId": "nullshift-api", "publicClient": True, "directAccessGrantsEnabled": True,
        "standardFlowEnabled": False, "fullScopeAllowed": True,
        "protocolMappers": [
            mapper("aud", "oidc-audience-mapper", {"included.custom.audience": "nullshift-api"}),
            mapper("tenant", "oidc-usermodel-attribute-mapper", {
                "user.attribute": "tenant", "claim.name": "tenant", "jsonType.label": "String"}),
            mapper("domains", "oidc-usermodel-attribute-mapper", {
                "user.attribute": "domains", "claim.name": "domains",
                "jsonType.label": "String", "multivalued": "true"})]}).raise_for_status()
    pw = secrets.token_urlsafe(16)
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
