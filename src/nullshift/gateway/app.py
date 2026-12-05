"""Approved-only pull endpoint (GOV-03, API-03, API-04).

- The IGA credential maps to one (tenant, target, domain). It reaches no other route.
- First exposure goes through the activation fence: the database rechecks state, expiry and
  supersession, and this code rechecks the sealed bytes. A failed check serves the previous
  generation (or nothing) and never the candidate.
- Every cursor is signed and binds tenant, target, domain, release generation, batch, reader
  lease and expiry. A reader lease keeps its pinned generation readable after a newer one is
  activated. A cursor is never resolved against "the current pointer".
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid5

import psycopg
from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from nullshift.artifacts import ArtifactError, ArtifactStore
from nullshift.control.release import tenant_tx
from nullshift.delivery.publisher import NS
from nullshift.gateway.pages import PageCache
from nullshift.ingest.verify import TamperDetected, verify_view
from nullshift.review.ratelimit import MESSAGE, RateLimit, client_key

DEFAULT_RATE = 6000  # requests per minute for each client. A pull of N lines needs N / page_rows requests, so size it for that


@dataclass(frozen=True)
class Grant:
    tenant: UUID
    domain: UUID
    target: str


def sign(key: bytes, payload: dict[str, Any]) -> str:
    raw = base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode()).decode()
    return raw + "." + hmac.new(key, raw.encode(), hashlib.sha256).hexdigest()


def unsign(key: bytes, cursor: str) -> dict[str, Any]:
    raw, _, sig = cursor.partition(".")
    if not hmac.compare_digest(sig, hmac.new(key, raw.encode(), hashlib.sha256).hexdigest()):
        raise HTTPException(400, "bad cursor")
    try:
        out: dict[str, Any] = json.loads(base64.urlsafe_b64decode(raw))
    except ValueError:
        raise HTTPException(400, "bad cursor") from None
    return out


def create_app(connect: Callable[[], psycopg.Connection[Any]], store: ArtifactStore,
               grants: dict[str, Grant], key: bytes, *, page_rows: int = 3,
               reader_ttl: int = 300, cursor_ttl: int = 300, cache_bytes: int = 256 * 1024 * 1024,
               rate_limit: RateLimit | None = None) -> FastAPI:
    app = FastAPI(title="nullshift-gateway")
    limiter = rate_limit or RateLimit(limit=DEFAULT_RATE)
    cache = PageCache(cache_bytes)  # G1. cache_bytes=0 turns it off: every page then reloads the artifact

    @app.middleware("http")
    async def limit(request: Request, call_next: Callable[[Request], Any]) -> Response:
        # Data routes only. A 429 releases nothing: it answers before any database call.
        if request.url.path not in ("/healthz", "/readyz") and not limiter.allow(
                client_key(request.headers, request.client.host if request.client else None)):
            return JSONResponse({"detail": MESSAGE}, status_code=429, headers={"Retry-After": str(limiter.retry_after())})
        return await call_next(request)  # type: ignore[no-any-return]

    def grant_for(authorization: str) -> Grant:
        for token, g in grants.items():
            if hmac.compare_digest(authorization, f"Bearer {token}"):
                return g
        raise HTTPException(401, "bad credential")

    def cursor(g: Grant, info: dict[str, Any], lease: str, offset: int) -> str:
        return sign(key, {"t": str(g.tenant), "tg": g.target, "d": str(g.domain),
                          "g": info["generation"], "b": str(info["batch"]), "l": lease,
                          "o": offset, "e": time.time() + cursor_ttl})

    @app.post("/v1/domains/{domain}/open")
    def open_(domain: UUID, authorization: str = Header(default="")) -> dict[str, Any]:
        g = grant_for(authorization)
        if domain != g.domain:
            raise HTTPException(403, "domain not granted")
        with connect() as conn:
            with tenant_tx(conn, g.tenant) as cur:
                cur.execute("SELECT ns_gw_next(%s) AS b", (domain,))
                nxt = cur.fetchone()["b"]  # type: ignore[index]
            if nxt is not None:  # activation fence for the first exposure
                try:
                    with tenant_tx(conn, g.tenant) as cur:
                        cur.execute("SELECT ns_gw_view(%s) AS v", (nxt,))
                        v = cur.fetchone()["v"]  # type: ignore[index]
                    body = verify_view(store, g.tenant, v, v["parts"])
                    with tenant_tx(conn, g.tenant) as cur:
                        cur.execute("SELECT ns_gw_activate(%s, %s, %s) AS a",
                                    (nxt, str(uuid5(NS, f"{g.tenant}|{g.target}|{nxt}|pull")),
                                     hashlib.sha256(body).hexdigest()))
                        act = cur.fetchone()["a"]  # type: ignore[index]
                    if hashlib.sha256(body).hexdigest() != act["canonical_digest"]:
                        raise TamperDetected("bytes differ from the activated digest")
                except TamperDetected as e:  # not exposed. The previous generation stays.
                    with tenant_tx(conn, g.tenant) as cur:
                        cur.execute("SELECT ns_audit('tamper_detected', %s::jsonb)",
                                    (json.dumps({"batch": str(nxt), "reason": str(e)}),))
                except psycopg.errors.RaiseException:
                    pass  # expired or superseded: the previous generation stays
            try:
                with tenant_tx(conn, g.tenant) as cur:
                    cur.execute("SELECT ns_gw_open_reader(%s, %s) AS r", (domain, reader_ttl))
                    info = cur.fetchone()["r"]  # type: ignore[index]
            except psycopg.errors.RaiseException:
                raise HTTPException(404, "no approved generation") from None
        return {"generation": info["generation"], "canonical_digest": info["canonical_digest"],
                "row_count": info["row_count"], "cursor": cursor(g, info, info["lease"], 0)}

    def check(g: Grant, c: str, conn: psycopg.Connection[Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        p = unsign(key, c)
        if p["e"] < time.time():
            raise HTTPException(410, "cursor expired")
        if (p["t"], p["tg"], p["d"]) != (str(g.tenant), g.target, str(g.domain)):
            raise HTTPException(403, "cursor was issued for another scope")
        try:
            with tenant_tx(conn, g.tenant) as cur:
                cur.execute("SELECT ns_gw_reader(%s) AS r", (p["l"],))
                info = cur.fetchone()["r"]  # type: ignore[index]
        except psycopg.errors.RaiseException:
            raise HTTPException(410, "reader lease closed or expired") from None
        if info["generation"] != p["g"] or str(info["batch"]) != p["b"]:
            raise HTTPException(409, "cursor does not match its generation")
        return p, info

    @app.get("/v1/pages")
    def pages(cursor_: str = Query(alias="cursor"), authorization: str = Header(default="")) -> dict[str, Any]:
        g = grant_for(authorization)
        with connect() as conn:
            p, info = check(g, cursor_, conn)
        try:  # split on newline only (not splitlines): U+2028 stays in a row
            part, total = cache.page(store, g.tenant, info["canonical_digest"], p["o"], page_rows)
        except ArtifactError:
            raise HTTPException(500, "artifact check failed") from None
        end = p["o"] + len(part)
        nxt = cursor(g, {"generation": p["g"], "batch": p["b"]}, p["l"], end) \
            if end < total else None
        return {"generation": p["g"], "lines": part, "next": nxt}

    @app.post("/v1/readers/close")
    def close(cursor_: str = Query(alias="cursor"), authorization: str = Header(default="")) -> dict[str, bool]:
        g = grant_for(authorization)
        with connect() as conn:
            p, _ = check(g, cursor_, conn)
            with tenant_tx(conn, g.tenant) as cur:
                cur.execute("SELECT ns_gw_close_reader(%s)", (p["l"],))
        return {"closed": True}

    return app
