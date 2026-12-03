"""Verified identity from an OIDC access token (SEC-02, GOV-07).

Tenant, domains, roles and the reviewer name come only from a token that passed signature,
issuer, audience and expiry checks. The algorithm is pinned to RS256: a token that names another
algorithm (including `none`) is refused. Keys come from a fixed key set, not from the token.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

import jwt
from jwt import PyJWKSet

ROLES = frozenset({"reviewer", "approver", "verifier", "model_approver"})


class Unauthenticated(Exception):
    """The token is missing, malformed, expired, or from the wrong issuer or audience."""


@dataclass(frozen=True)
class Principal:
    subject: str
    name: str  # recorded as the reviewer in decisions and audit rows
    tenant: UUID
    domains: frozenset[UUID]
    roles: frozenset[str]


class TokenVerifier:
    def __init__(self, jwks: dict[str, Any], issuer: str, audience: str,
                 leeway: int = 5) -> None:
        self.keys, self.issuer, self.audience, self.leeway = PyJWKSet.from_dict(jwks), issuer, \
            audience, leeway

    def verify(self, token: str) -> Principal:
        try:
            kid = jwt.get_unverified_header(token).get("kid")
            key = next(k for k in self.keys.keys if k.key_id == kid)
            c = jwt.decode(token, key.key, algorithms=["RS256"], issuer=self.issuer,
                           audience=self.audience, leeway=self.leeway,
                           options={"require": ["exp", "iat", "sub", "iss", "aud"]})
            return Principal(
                subject=str(c["sub"]), name=str(c.get("preferred_username") or c["sub"]),
                tenant=UUID(str(c["tenant"])),
                domains=frozenset(UUID(str(d)) for d in c.get("domains", [])),
                roles=frozenset(c.get("realm_access", {}).get("roles", [])) & ROLES)
        except (jwt.PyJWTError, StopIteration, KeyError, ValueError, TypeError) as e:
            raise Unauthenticated(type(e).__name__) from e
