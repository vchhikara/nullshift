"""HTTP client for a push target (the mock IGA). Sorts every failure into a class the publisher
can act on. Only a failure that provably happened before any byte was sent is `NotSent`."""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx


class NotSent(Exception):
    """The request never left this host (connect failed). A retry is safe."""


class Ambiguous(Exception):
    """The request may have reached the target. The effect is unknown."""


def mac(key: bytes, *parts: object) -> str:
    return hmac.new(key, "|".join(str(p) for p in parts).encode(), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class Ack:
    status: int
    body: dict[str, Any]


@dataclass(frozen=True)
class Readback:
    state: str  # complete, partial or empty
    generation: int
    digest: str
    mac: str


class IgaClient:
    def __init__(self, url: str, token: str, key: bytes, timeout: float = 2.0) -> None:
        self.url, self.key = url.rstrip("/"), key
        self._h = {"Authorization": f"Bearer {token}"}
        self._t = httpx.Timeout(timeout, connect=timeout)

    def send(self, op: UUID, domain: UUID, generation: int, body: bytes) -> Ack:
        try:
            r = httpx.post(f"{self.url}/v1/import", params={"domain": str(domain),
                           "generation": generation}, content=body, timeout=self._t,
                           headers={**self._h, "Idempotency-Key": str(op)})
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as e:
            raise NotSent(str(e)) from e
        except httpx.TransportError as e:
            raise Ambiguous(type(e).__name__) from e
        try:
            doc = r.json()
        except ValueError:
            doc = {}
        return Ack(r.status_code, doc if isinstance(doc, dict) else {})

    def ack_proves_effect(self, ack: Ack, op: UUID, domain: UUID, generation: int,
                          digest: str) -> bool:
        """Only HTTP 200 with a valid receipt for this exact operation and payload counts."""
        b = ack.body
        want = mac(self.key, op, domain, generation, digest, "applied")
        return (ack.status == 200 and b.get("status") == "applied" and b.get("digest") == digest
                and b.get("op_id") == str(op) and hmac.compare_digest(str(b.get("mac")), want))

    def readback(self, domain: UUID) -> Readback | None:
        """Authenticated read of what the target holds. None when unreachable or unauthentic."""
        try:
            r = httpx.get(f"{self.url}/v1/readback", params={"domain": str(domain)},
                          headers=self._h, timeout=self._t)
            b = r.json()
            rb = Readback(b["state"], int(b["generation"]), b["digest"], b["mac"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None
        want = mac(self.key, "readback", domain, rb.generation, rb.digest, rb.state)
        if r.status_code != 200 or not hmac.compare_digest(rb.mac, want):
            return None
        return rb
