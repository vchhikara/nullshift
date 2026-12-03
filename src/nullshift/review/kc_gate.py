"""LAN mode only: a path-filtering proxy in front of the local Keycloak (dev tool, ADR-0014 addendum).

Keycloak stays on 127.0.0.1. A browser on another device needs it for sign-in, so this proxy listens on
ONE private LAN address and forwards to Keycloak. It keeps the Host header, so Keycloak builds issuer and
redirect URLs from the LAN host. It refuses the admin console, the admin API, metrics and health (403), the
password grant of the test client (403) and
any Host header other than the configured `address:port` (421, DNS rebinding). Run it through
`scripts/dev.sh start --lan`. Settings: NS_LAN_IP (required), NS_KC_UPSTREAM (http://127.0.0.1:8180),
NS_KC_GATE_PORT (8180).
Limits: plain HTTP, no rate limit, no WebSocket. Not a hardened gateway.
"""
from __future__ import annotations

import ipaddress
import os
import posixpath
import sys
from urllib.parse import parse_qs, unquote

import httpx
import uvicorn
from fastapi import FastAPI, Request, Response

BLOCKED = ("/admin", "/realms/master", "/metrics", "/health")
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "content-length", "content-encoding", "host"}
RFC1918 = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def lan_address(text: str) -> str:
    """Accept one RFC1918 IPv4 address. Refuse everything else (any-address, loopback, tailscale, public)."""
    try:
        ip = ipaddress.ip_address(text)
    except ValueError as e:
        raise ValueError(f"not an IP address: {text!r}") from e
    if ip.version != 4 or not any(ip in n for n in RFC1918):
        raise ValueError(f"{text} is not a private LAN address (10/8, 172.16/12, 192.168/16)")
    return str(ip)


def blocked(path: str) -> bool:
    """True for a path that reaches an admin or monitoring endpoint, also in encoded or dotted forms."""
    p = path
    for _ in range(3):  # decode up to three times: no layer may hide a prefix
        p = unquote(p)
    p = posixpath.normpath("/" + p.replace("\\", "/").lstrip("/")).lower()
    return any(p == b or p.startswith(b + "/") for b in BLOCKED)


def create_gate(upstream: str, address: str, port: int,
                transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    client = httpx.AsyncClient(base_url=upstream, follow_redirects=False, timeout=30, transport=transport)
    want = f"{address}:{port}"

    @app.api_route("/{path:path}", methods=["GET", "POST", "HEAD", "OPTIONS"])
    async def gate(request: Request) -> Response:
        if request.headers.get("host") != want:
            return Response("Use the configured address.", 421)
        raw = request.scope.get("raw_path", request.url.path.encode()).decode("latin-1")
        if blocked(raw) or blocked(request.url.path):
            return Response("Not available from the network.", 403)
        url = raw + (f"?{request.scope['query_string'].decode('latin-1')}" if request.scope["query_string"] else "")
        headers = [(k, v) for k, v in request.headers.items() if k not in HOP and k != "accept-encoding"]
        headers += [("host", want), ("accept-encoding", "identity")]  # keep the LAN host: Keycloak derives URLs from it
        body = await request.body()
        # The test client allows the password grant. The network never needs it: refuse password guessing there.
        if request.method == "POST" and "password" in parse_qs(body.decode("latin-1")).get("grant_type", []):
            return Response("The password grant is not available from the network.", 403)
        r = await client.request(request.method, url, headers=headers, content=body)
        out = Response(r.content, r.status_code)
        out.raw_headers = [(k.lower().encode("latin-1"), v.encode("latin-1"))
                           for k, v in r.headers.multi_items() if k.lower() not in HOP]
        out.headers["content-length"] = str(len(r.content))
        return out

    return app


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("refuse: do not run as root")
    ip = lan_address(os.environ.get("NS_LAN_IP", ""))
    listen = int(os.environ.get("NS_KC_GATE_PORT", "8180"))
    uvicorn.run(create_gate(os.environ.get("NS_KC_UPSTREAM", "http://127.0.0.1:8180"), ip, listen),
                host=ip, port=listen, log_level="warning")
