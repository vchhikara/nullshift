"""E4: label, promote and rollback endpoints (JSON, Bearer token only, no cookie).

    app.include_router(lifecycle.make_router(verifier, connect))

Tenant, name, subject and roles come from the verified token (as in the other routes). The
database and `nullshift.auth.models` decide. This module only maps their refusals to HTTP codes:
401 no or bad token, 403 role or domain missing, 409 the action is refused in the current state,
400 bad body. A promotion or rollback makes held assessments stale: re-score them with
`assess.reassess_held`, as before.

    POST /api/models/{model}/promote    {"expected_generation": 3}   role model_approver
    POST /api/models/{model}/rollback   {"expected_generation": 3}   role model_approver
    POST /api/batches/{batch}/label     {"status": "verified_clean", "method": "human_check"}   role verifier
                                        (verified_fault may add "family": "privileged_exposure")
    GET  /api/models/selection          latest per-family selection report, role model_approver (no screen)
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from nullshift.auth import models as amodels
from nullshift.auth.release import Forbidden
from nullshift.auth.tokens import Principal, TokenVerifier, Unauthenticated
from nullshift.control.release import Refused, tenant_tx
from nullshift.training import selection

STATUSES = {"verified_clean", "verified_fault", "unverified"}
METHODS = {"human_check", "audit_sample"}
MAX_BODY = 4096
FAMILY = re.compile(r"[a-z][a-z0-9_]{0,39}")


def make_router(verifier: TokenVerifier, connect: Callable[[], psycopg.Connection[Any]]) -> APIRouter:
    r = APIRouter()

    def who(request: Request) -> Principal:
        h = request.headers.get("authorization", "")
        if not h.lower().startswith("bearer "):
            raise HTTPException(401, "bearer token required")
        try:
            return verifier.verify(h[7:].strip())
        except Unauthenticated as e:
            raise HTTPException(401, "invalid token") from e

    async def body(request: Request) -> dict[str, Any]:
        raw = await request.body()
        try:
            j = json.loads(raw) if 0 < len(raw) <= MAX_BODY else None
        except (ValueError, RecursionError):
            j = None
        if not isinstance(j, dict):
            raise HTTPException(400, "a JSON object body is required")
        return j

    def refuse(fn: Callable[[], Any]) -> JSONResponse:
        try:
            return JSONResponse({"ok": True, **fn()})
        except Forbidden as e:
            raise HTTPException(403, str(e)) from e
        except Refused as e:
            raise HTTPException(409, str(e)) from e
        except psycopg.errors.RaiseException as e:
            raise HTTPException(409, e.diag.message_primary or "refused") from e

    def gen_of(j: dict[str, Any]) -> int:
        g = j.get("expected_generation")
        if isinstance(g, bool) or not isinstance(g, int) or g < 1:
            raise HTTPException(400, "expected_generation must be a whole number of 1 or more")
        return g

    @r.post("/api/models/{model}/promote")
    async def promote(request: Request, model: UUID) -> JSONResponse:
        p, g = who(request), gen_of(await body(request))
        def act() -> dict[str, Any]:
            with connect() as c:
                return {"generation": amodels.promote(c, p, model, g)}
        return refuse(act)

    @r.post("/api/models/{model}/rollback")
    async def rollback(request: Request, model: UUID) -> JSONResponse:
        p, g = who(request), gen_of(await body(request))
        def act() -> dict[str, Any]:
            with connect() as c:
                return {"generation": amodels.rollback(c, p, model, g)}
        return refuse(act)

    @r.post("/api/batches/{batch}/label")
    async def label(request: Request, batch: UUID) -> JSONResponse:
        p, j = who(request), await body(request)
        if j.get("status") not in STATUSES or j.get("method", "human_check") not in METHODS:
            raise HTTPException(400, "status and method must be allowed values")
        fam = j.get("family")
        if fam is not None and not (isinstance(fam, str) and FAMILY.fullmatch(fam) and j["status"] == "verified_fault"):
            raise HTTPException(400, "family must be a snake_case name and only goes with verified_fault")
        def act() -> dict[str, Any]:
            with connect() as c:
                if "verifier" not in p.roles:
                    raise Forbidden("role verifier is required")
                with tenant_tx(c, p.tenant) as cur:  # the verifier must not be the person who decided
                    cur.execute("SELECT 1 FROM decision WHERE batch_id = %s"
                                " AND coalesce(reviewer_subject, reviewer) = %s", (batch, p.subject))
                    if cur.fetchone():
                        raise Refused("the verifier decided this batch: another person must label it")
                return {"label": amodels.label(c, p, batch, j["status"], j.get("method", "human_check"),
                                               j.get("family"))}
        return refuse(act)

    @r.get("/api/models/selection")
    async def selection_report(request: Request) -> JSONResponse:
        p = who(request)
        def act() -> dict[str, Any]:
            with connect() as c:
                return {"report": selection.latest(c, p)}
        return refuse(act)

    return r
