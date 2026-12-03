"""Signed test tokens (RS256) with a local key set. A real Keycloak run is in tests/sec/test_keycloak.py."""
import base64
import json
import time
import uuid
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from nullshift.auth.tokens import TokenVerifier

ISS, AUD = "https://idp.test/realms/nullshift", "nullshift-api"


class Idp:
    def __init__(self, kid: str = "k1") -> None:
        self.kid = kid
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk = json.loads(RSAAlgorithm.to_jwk(self.key.public_key()))
        self.jwks = {"keys": [{**jwk, "kid": kid, "alg": "RS256", "use": "sig"}]}

    def verifier(self) -> TokenVerifier:
        return TokenVerifier(self.jwks, ISS, AUD, leeway=0)

    def token(self, sub: str, tenant: uuid.UUID, domains: list[uuid.UUID], roles: list[str],
              /, **over: Any) -> str:
        now = int(time.time())
        claims: dict[str, Any] = {
            "iss": ISS, "aud": AUD, "sub": sub, "preferred_username": sub, "iat": now,
            "exp": now + 300, "tenant": str(tenant), "domains": [str(d) for d in domains],
            "realm_access": {"roles": roles}}
        claims.update(over)
        claims = {k: v for k, v in claims.items() if v is not None}
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": self.kid})


def b64(d: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
