"""Reviewer workspace (SRE-04). Server-rendered HTML, no script, no extra dependency.

Rules:
- The bearer token gives tenant, domains and roles. Nothing else names a tenant.
- Every decision form carries batch id, version, digest and assessment id. The server passes them
  to the authorized release calls, which refuse a stale version, digest or model.
- Redaction: employee ids never appear. A keyed pseudonym (`emp-xxxxxxxx`) replaces each id. A demo evidence list may
  carry a placeholder `name` ("Sample Person 0017"). It is shown as "name (code)". A real feed has none.
  The key stays in the process. Category values (department, title) are shown as they are.
- Lists are paginated (`PAGE` rows). Pages are accessible by structure: lang, landmarks, one h1,
  captions, header scopes, labels, real buttons, no positive tabindex.
- Two ways in. `Authorization: Bearer <access token>` (scripts, the Rust UI, `/api`). Or a browser
  session from the OIDC code flow with PKCE (`session.py`). Both end in the same verified Principal.
  A request that carries a Bearer header never uses the cookie. A cookie request needs the CSRF token.
- `/api/*` is JSON, Bearer only, same checks and same refusals as the pages. `/api/batches?state=all`
  lists every state. `/api/log` lists decisions.
Limits: sessions live in the process. No refresh token: when the access token ends, the person signs in again.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from html import escape
from typing import Any
from urllib.parse import parse_qs
from uuid import UUID

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from nullshift.auth import release as authz
from nullshift.auth.tokens import Principal, TokenVerifier, Unauthenticated
from nullshift.control.release import Refused, tenant_tx
from nullshift.review import labels, lifecycle
from nullshift.review.ratelimit import MESSAGE, RateLimit, client_key
from nullshift.review.session import LOGIN_COOKIE, SESSION_COOKIE, Session, Sessions

PAGE = 25
_NAME = re.compile(r"[A-Za-z0-9 .'-]{1,40}")


def demo_names(changes: list[dict[str, Any]]) -> dict[str, str]:
    """Placeholder names that a demo evidence list carries, by id. A real feed has none (nothing is returned).
    A value that is not a short plain string is dropped, so it never reaches a page."""
    return {c["id"]: c["name"] for c in changes
            if isinstance(c.get("name"), str) and _NAME.fullmatch(c["name"])}
MAX_PAGE = 1_000_000  # a larger page number is clamped: it could not be a real page and would overflow the OFFSET
MAX_BODY = 64 * 1024
INT32, INT64 = 2**31 - 1, 2**63 - 1
DIGEST = re.compile(r"[0-9a-f]{64}")
Conn = Callable[[], psycopg.Connection[Any]]
log = logging.getLogger("nullshift.review")


def check_decision(version: Any, digest: Any, assessment: Any) -> tuple[int, str, int]:
    """Validate the three values of a decision at the edge. Raise ValueError with a plain reason."""
    for name, v in (("version", version), ("assessment", assessment)):
        if isinstance(v, bool) or not isinstance(v, (int, str)):
            raise ValueError(f"{name} must be a whole number")  # noqa: TRY004 - one error type for the caller
    try:
        ver, ass = int(version), int(assessment)
    except ValueError as e:
        raise ValueError("version and assessment must be whole numbers") from e
    if not 0 <= ver <= INT32:
        raise ValueError("version is out of range")
    if not 0 <= ass <= INT64:
        raise ValueError("assessment is out of range")
    if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
        raise ValueError("digest must be 64 lowercase hex characters")
    return ver, digest, ass


async def read_body(request: Request, limit: int) -> bytes:
    """Read the body up to `limit` bytes. A longer body gets 413 before it is held in memory."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise HTTPException(413, "request body too large")
    buf = bytearray()
    async for chunk in request.stream():
        buf += chunk
        if len(buf) > limit:
            raise HTTPException(413, "request body too large")
    return bytes(buf)


CSS = ("a.skip{position:absolute;left:-999px}a.skip:focus{position:static}"
       "body{font:16px/1.5 system-ui,sans-serif;max-width:60rem;margin:0 auto;padding:1rem;color:#1b1f23}"
       "header{display:flex;gap:1rem;align-items:center;border-bottom:1px solid #d0d7de;padding-bottom:.5rem}"
       "header form{margin:0 0 0 auto}table{border-collapse:collapse;width:100%;margin:.5rem 0 1rem}"
       "caption{text-align:left;font-weight:600;padding:.25rem 0}th,td{border:1px solid #d0d7de;"
       "padding:.3rem .5rem;text-align:left}thead th{background:#f3f4f6}code{word-break:break-all}"
       "button{font:inherit;padding:.4rem .9rem;margin:.25rem .5rem .25rem 0;cursor:pointer}"
       "a{color:#0b5cad}a:focus-visible,button:focus-visible{outline:3px solid #0b5cad;outline-offset:2px}"
       "form[action$=approve] button{background:#1a7f37;color:#fff;border:1px solid #1a7f37}"
       "form[action$=reject] button{background:#fff;color:#a40e26;border:1px solid #a40e26}")
CSP = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"


def create_app(verifier: TokenVerifier, connect: Conn, pepper: bytes,
               login: Sessions | None = None, max_body: int = MAX_BODY,
               rate_limit: RateLimit | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    limiter = rate_limit or RateLimit()

    secure_site = bool(login and login.cfg.redirect_uri.startswith("https://"))

    @app.middleware("http")
    async def headers(request: Request, call_next: Callable[[Request], Any]) -> Response:
        rid, t0 = uuid.uuid4().hex[:16], time.perf_counter()
        try:
            if request.url.path not in ("/healthz", "/readyz") and not limiter.allow(
                    client_key(request.headers, request.client.host if request.client else None)):
                r: Response = JSONResponse({"detail": MESSAGE}, status_code=429,
                                           headers={"Retry-After": str(limiter.retry_after())})
            else:
                r = await call_next(request)
        except Exception as e:  # noqa: BLE001 - last resort: log the type only, answer with a plain 500
            log.error("unhandled error", extra={"fields": {"request_id": rid, "path": request.url.path,
                                                           "error": type(e).__name__}})
            r = JSONResponse({"detail": "internal error"}, status_code=500)
        r.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                          "Referrer-Policy": "no-referrer", "Content-Security-Policy": CSP,
                          "X-Frame-Options": "DENY", "X-Request-Id": rid})
        if secure_site:
            r.headers["Strict-Transport-Security"] = "max-age=31536000"
        # One line per request. No query, no cookie, no body: nothing secret can reach the log.
        log.info("request", extra={"fields": {"request_id": rid, "method": request.method,
                                              "path": request.url.path, "status": r.status_code,
                                              "ms": round((time.perf_counter() - t0) * 1000, 1)}})
        return r

    # ---- health (no sign-in, no tenant data) -------------------------------------------------
    @app.get("/healthz")
    def healthz() -> JSONResponse:
        return JSONResponse({"status": "ok"})

    @app.get("/readyz")
    def readyz() -> JSONResponse:
        try:
            with connect() as conn:
                conn.execute("SELECT 1")
        except psycopg.Error:
            return JSONResponse({"status": "not ready", "why": "database"}, status_code=503)
        return JSONResponse({"status": "ready"})

    def who(request: Request, bearer_only: bool = False) -> tuple[Principal, Session | None]:
        authorization = request.headers.get("authorization")
        sess: Session | None = None
        if authorization:  # a Bearer header means the cookie is never read
            if not authorization.lower().startswith("bearer "):
                raise HTTPException(401, "bearer token required")
            try:
                p = verifier.verify(authorization[7:].strip())
            except Unauthenticated as e:
                raise HTTPException(401, "invalid token") from e
        elif login and not bearer_only and (sess := login.get(request.cookies.get(SESSION_COOKIE))):
            p = sess.principal
        elif login and not bearer_only and "text/html" in request.headers.get("accept", ""):
            raise HTTPException(303, "sign in", headers={"Location": "/login"})
        else:
            raise HTTPException(401, "bearer token required")
        if not p.roles & {"reviewer", "approver"}:
            raise HTTPException(403, "reviewer or approver role required")
        return p, sess

    def ps(p: Principal, ident: str) -> str:
        return "emp-" + hmac.new(pepper, f"{p.tenant}|{ident}".encode(), hashlib.sha256).hexdigest()[:8]

    def page(title: str, body: str, status: int = 200, sess: Session | None = None) -> HTMLResponse:
        out = (f'<form method="post" action="/logout"><input type="hidden" name="csrf" value="{sess.csrf}">'
               f'<button type="submit" aria-label="Sign out {escape(sess.principal.name)}">Sign out</button>'
               f"</form>") if sess else ""
        html = (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
                f'<meta name="viewport" content="width=device-width, initial-scale=1">'
                f"<title>{escape(title)} - NullShift review</title><style>{CSS}</style></head><body>"
                f'<a class="skip" href="#main">Skip to main content</a>'
                f'<header><nav aria-label="Primary"><a href="/batches">Held batches</a></nav>{out}</header>'
                f'<main id="main"><h1>{escape(title)}</h1>{body}</main></body></html>')
        return HTMLResponse(html, status_code=status)

    def nav(path: str, n: int, total: int, extra: str = "") -> str:
        pages = max(1, -(-total // PAGE))
        prev = f'<a href="{path}?page={n - 1}{extra}">Previous page</a> ' if n > 1 else ""
        nxt = f' <a href="{path}?page={n + 1}{extra}">Next page</a>' if n < pages else ""
        return f'<nav aria-label="Pages"><p>{prev}Page {n} of {pages}{nxt}</p></nav>'

    def held(p: Principal, n: int, every_state: bool = False) -> tuple[list[dict[str, Any]], int]:
        # `every_state` lists all states (the Rust UI). The HTML pages keep the held list.
        where = "TRUE" if every_state else "b.state = 'held'"
        with connect() as conn, tenant_tx(conn, p.tenant) as cur:
            cur.execute(f"SELECT count(*) AS n FROM batch b WHERE {where} AND b.domain_id = ANY(%s)",
                        (list(p.domains),))
            total = int(cur.fetchone()["n"])  # type: ignore[index]
            cur.execute("SELECT b.id, b.version, b.state, b.created_at, m.row_count, m.blocking_violations "
                        "FROM batch b LEFT JOIN batch_manifest m ON m.batch_id = b.id "
                        f"WHERE {where} AND b.domain_id = ANY(%s) "
                        "ORDER BY b.created_at, b.id LIMIT %s OFFSET %s",
                        (list(p.domains), PAGE, (n - 1) * PAGE))
            return cur.fetchall(), total

    def load(p: Principal, batch_id: UUID) -> tuple[dict[str, Any], dict[str, Any] | None, list[Any]]:
        with connect() as conn, tenant_tx(conn, p.tenant) as cur:
            cur.execute("SELECT * FROM batch WHERE id = %s AND domain_id = ANY(%s)",
                        (batch_id, list(p.domains)))
            b = cur.fetchone()
            if b is None:
                raise HTTPException(404, "no such batch")
            cur.execute("SELECT id, evidence FROM assessment WHERE batch_id = %s "
                        "ORDER BY id DESC LIMIT 1", (batch_id,))
            a = cur.fetchone()
            cur.execute("SELECT ns_batch_history(%s) AS h", (batch_id,))
            return b, a, cur.fetchone()["h"]  # type: ignore[index]

    def decide(p: Principal, batch_id: UUID, action: str, version: int, digest: str,
               assessment: int) -> str | None:
        """Run one decision through the authorized release calls. Return the refusal text or None."""
        try:
            with connect() as conn:
                if action == "recommend":
                    authz.recommend(conn, p, batch_id, version, digest, assessment)
                elif action == "approve":
                    authz.approve(conn, p, batch_id, version, digest, assessment)
                elif action == "reject":
                    authz.reject(conn, p, batch_id, version, digest)
                else:
                    raise HTTPException(400, "unknown action")
        except Refused as e:  # Forbidden is a Refused. State is unchanged.
            return str(e)
        return None

    # ---- sign in and out -------------------------------------------------------------------
    if login:
        secure = login.cfg.redirect_uri.startswith("https://")

        def cookie(r: Response, name: str, value: str, age: int) -> None:
            r.set_cookie(name, value, max_age=age, httponly=True, samesite="lax", secure=secure, path="/")

        @app.get("/login")
        def sign_in() -> Response:
            url, ck = login.begin()
            r = RedirectResponse(url, 303)
            cookie(r, LOGIN_COOKIE, ck, 300)
            return r

        @app.get("/auth/callback", response_class=HTMLResponse)
        def callback(request: Request, code: str = "", state: str = "") -> Response:
            try:
                if not code or not state:
                    raise ValueError("the provider sent no code")
                sid, _ = login.finish(request.cookies.get(LOGIN_COOKIE), state, code)
            except ValueError as e:
                bad = page("Sign in failed", f"<p>{escape(str(e))}. <a href=\"/login\">Try again</a>.</p>", 401)
                bad.delete_cookie(LOGIN_COOKIE, path="/")
                return bad
            r = RedirectResponse("/batches", 303)
            r.delete_cookie(LOGIN_COOKIE, path="/")
            cookie(r, SESSION_COOKIE, sid, 900)
            return r

        @app.post("/logout")
        async def sign_out(request: Request) -> Response:
            ck = request.cookies.get(SESSION_COOKIE)
            s = login.get(ck)
            if s is None:
                return RedirectResponse("/login", 303)
            form = _form(await read_body(request, max_body))
            if not hmac.compare_digest(form.get("csrf", [""])[0], s.csrf):
                raise HTTPException(403, "csrf token missing or wrong")
            login.drop(ck)
            r = RedirectResponse(login.cfg.logout_url, 303)
            r.delete_cookie(SESSION_COOKIE, path="/")
            return r

        @app.get("/signed-out", response_class=HTMLResponse)
        def signed_out() -> HTMLResponse:
            return page("Signed out", '<p>You are signed out. <a href="/login">Sign in again</a>.</p>')

    # ---- pages -----------------------------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    def home() -> Response:
        return RedirectResponse("/batches", 303)

    @app.get("/batches", response_class=HTMLResponse)
    def batches(request: Request, page_no: int = Query(1, alias="page")) -> HTMLResponse:
        p, sess = who(request)
        n = min(max(1, page_no), MAX_PAGE)
        rows, total = held(p, n)
        body = "".join(
            f'<tr><th scope="row"><a href="/batches/{r["id"]}">{str(r["id"])[:8]}</a></th>'
            f'<td>{r["version"]}</td><td>{escape(str(r["created_at"])[:19])}</td>'
            f'<td>{r["row_count"]}</td><td>{r["blocking_violations"]}</td></tr>' for r in rows)
        return page("Held batches", f'<table><caption>Batches waiting for a decision</caption><thead><tr>'
                    f'<th scope="col">Batch reference</th><th scope="col">Version</th><th scope="col">Sealed at</th>'
                    f'<th scope="col">Employee records</th><th scope="col">Blocking problems</th></tr></thead>'
                    f"<tbody>{body}</tbody></table>" + nav("/batches", n, total), sess=sess)

    def table(caption: str, head: list[str], rows: list[list[str]]) -> str:
        h = "".join(f'<th scope="col">{escape(c)}</th>' for c in head)
        b = "".join("<tr>" + f'<th scope="row">{r[0]}</th>' + "".join(f"<td>{c}</td>" for c in r[1:])
                    + "</tr>" for r in rows)
        return f"<table><caption>{escape(caption)}</caption><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"

    @app.get("/batches/{batch_id}", response_class=HTMLResponse)
    def detail(request: Request, batch_id: UUID, page_no: int = Query(1, alias="page")) -> HTMLResponse:
        p, sess = who(request)
        n = min(max(1, page_no), MAX_PAGE)
        b, a, hist = load(p, batch_id)
        s = [(f"<section aria-labelledby='s1'><h2 id='s1'>Summary</h2><p>State: {escape(labels.state(b['state']))}, "
              f"version {b['version']}, digest <code>{b['candidate_digest']}</code>."
              f"{' <a href=#s8>Go to the decision</a>.' if a else ''}</p></section>")]
        if a is None:
            s.append("<p>No assessment exists for this batch. A decision is not possible.</p>")
        else:
            s.append(_evidence(a["evidence"], p, n, ps, table, nav, batch_id))
            s.append(_forms(b, a["id"], p, sess.csrf if sess else None))
        s.append("<section aria-labelledby='s9'><h2 id='s9'>History</h2>" + table(
            "Decisions and audit entries", ["When", "Who", "Event"],
            [[escape(str(h["at"])[:19]), escape(h["actor"]), escape(labels.event(h["event"]))] for h in hist]) + "</section>")
        return page(f"Batch {str(batch_id)[:8]}", "".join(s), sess=sess)

    @app.post("/batches/{batch_id}/{action}", response_class=HTMLResponse)
    async def post(request: Request, batch_id: UUID, action: str) -> HTMLResponse:
        p, sess = who(request)
        # Plain form body, parsed here: no multipart dependency is needed.
        form = _form(await read_body(request, max_body))
        if sess is not None and not hmac.compare_digest(form.get("csrf", [""])[0], sess.csrf):
            raise HTTPException(403, "csrf token missing or wrong")
        try:
            version, digest, assessment = check_decision(
                form["version"][0], form["digest"][0], form.get("assessment", ["0"])[0])
        except (KeyError, ValueError, IndexError) as e:
            raise HTTPException(400, f"version, digest and assessment are required and valid ({e})") from e
        if (why := decide(p, batch_id, action, version, digest, assessment)) is not None:
            return page("Decision refused", f"<p>{escape(why)}. Nothing changed. "
                        f'<a href="/batches/{batch_id}">Open the batch again</a>.</p>', 409, sess)
        return page("Decision recorded", f'<p>{escape(action)} recorded for version {version}. '
                    f'<a href="/batches">Back to the list</a>.</p>', sess=sess)

    # ---- JSON for the Rust UI (Bearer only, same checks) ---------------------------------------
    @app.get("/api/batches")
    def api_list(request: Request, page_no: int = Query(1, alias="page"),
                 state: str = Query("held", pattern="^(held|all)$")) -> JSONResponse:
        p, _ = who(request, bearer_only=True)
        n = min(max(1, page_no), MAX_PAGE)
        rows, total = held(p, n, state == "all")
        return JSONResponse({"page": n, "pages": max(1, -(-total // PAGE)), "total": total, "rows": [
            {"id": str(r["id"]), "version": r["version"], "state": r["state"], "sealed": str(r["created_at"])[:19],
             "rows": r["row_count"], "blocking": r["blocking_violations"]} for r in rows]})

    @app.get("/api/log")
    def api_log(request: Request, page_no: int = Query(1, alias="page")) -> JSONResponse:
        """Decisions on batches in the caller's domains, newest first."""
        p, _ = who(request, bearer_only=True)
        n = min(max(1, page_no), MAX_PAGE)
        with connect() as conn, tenant_tx(conn, p.tenant) as cur:
            cur.execute("SELECT count(*) AS n FROM decision d JOIN batch b ON b.id = d.batch_id "
                        "WHERE b.domain_id = ANY(%s)", (list(p.domains),))
            total = int(cur.fetchone()["n"])  # type: ignore[index]
            cur.execute("SELECT d.verdict, count(*) AS n FROM decision d JOIN batch b ON b.id = d.batch_id "
                        "WHERE b.domain_id = ANY(%s) GROUP BY d.verdict", (list(p.domains),))
            counts = {str(r["verdict"]): int(r["n"]) for r in cur.fetchall()}
            cur.execute("SELECT d.batch_id, d.batch_version, d.verdict, d.reviewer, d.decided_at, "
                        "d.candidate_digest FROM decision d JOIN batch b ON b.id = d.batch_id "
                        "WHERE b.domain_id = ANY(%s) ORDER BY d.decided_at DESC, d.id DESC LIMIT %s OFFSET %s",
                        (list(p.domains), PAGE, (n - 1) * PAGE))
            rows = cur.fetchall()
        return JSONResponse({"page": n, "pages": max(1, -(-total // PAGE)), "total": total, "counts": counts, "rows": [
            {"batch": str(r["batch_id"]), "version": r["batch_version"], "verdict": r["verdict"],
             "reviewer": r["reviewer"], "at": str(r["decided_at"])[:19], "digest": r["candidate_digest"]}
            for r in rows]})

    @app.get("/api/batches/{batch_id}")
    def api_detail(request: Request, batch_id: UUID, page_no: int = Query(1, alias="page")) -> JSONResponse:
        p, _ = who(request, bearer_only=True)
        n = min(max(1, page_no), MAX_PAGE)
        b, a, hist = load(p, batch_id)
        lo = (n - 1) * PAGE
        out: dict[str, Any] = {
            "id": str(b["id"]), "state": b["state"], "version": b["version"],
            "digest": b["candidate_digest"], "page": n, "assessment": None, "actions": [],
            "history": [{"at": str(h["at"])[:19], "actor": h["actor"], "who": h.get("detail", {}).get("by"),
                         "event": h["event"]} for h in hist]}
        if a is not None:
            ev = a["evidence"]
            effects, ch = ev["impact"].get("effects", []), ev["changes"]
            nm = demo_names(ch)
            out["assessment"] = {
                "id": a["id"], "score": ev["score"], "threshold": ev["threshold"], "budget": ev["budget"],
                "hold": ev["hold"], "observed": [{"measure": k, "observed": ev["features"].get(k, 0), "median": v["median"],
                              "p95": v["p95"]} for k, v in ev["expected"].items()],
                "reasons": ev["reasons"], "reasons_note": ev.get("reasons_note", ""), "uncertainty": ev["uncertainty"],
                "impact": {"effects_total": len(effects),
                           "privileged_grants": len(ev["impact"].get("privileged_grants", [])),
                           "role_changes": len(ev["impact"].get("role_changes", [])),
                           "effects": [{"identity": ps(p, i), "action": x, **({"name": nm[i]} if i in nm else {})}
                                       for i, x in effects[lo:lo + PAGE]]},
                "plans": ev["authorization"]["plans"],
                "changes_total": len(ch),
                "changes": [{"identity": ps(p, c["id"]), "fields": c.get("fields", []),
                             "values": _changed(p, c, ps),
                             **({"name": nm[c["id"]]} if c["id"] in nm else {})} for c in ch[lo:lo + PAGE]]}
            if b["state"] == "held":
                out["actions"] = [x for x, roles in _ACTIONS if p.roles & roles]
        return JSONResponse(out)

    @app.post("/api/batches/{batch_id}/{action}")
    async def api_decide(request: Request, batch_id: UUID, action: str) -> JSONResponse:
        p, _ = who(request, bearer_only=True)
        try:
            j = json.loads(await read_body(request, max_body))
            version, digest, assessment = check_decision(j["version"], j["digest"], j.get("assessment", 0))
        except (KeyError, ValueError, TypeError, RecursionError, AttributeError) as e:
            raise HTTPException(400, "version, digest and assessment are required and valid") from e
        if (why := decide(p, batch_id, action, version, digest, assessment)) is not None:
            return JSONResponse({"ok": False, "error": why}, status_code=409)
        return JSONResponse({"ok": True, "action": action, "version": version})

    app.include_router(lifecycle.make_router(verifier, connect))
    return app


def _form(raw: bytes) -> dict[str, list[str]]:
    try:
        return parse_qs(raw.decode(), strict_parsing=False)
    except UnicodeDecodeError as e:
        raise HTTPException(400, "the form must be UTF-8 text") from e


_ACTIONS = (("recommend", {"reviewer"}), ("approve", {"approver"}), ("reject", {"reviewer", "approver"}))


def _forms(b: dict[str, Any], assessment: int, p: Principal, csrf: str | None = None) -> str:
    hidden = ((f'<input type="hidden" name="csrf" value="{csrf}">' if csrf else "")
              + f'<input type="hidden" name="version" value="{b["version"]}">'
              f'<input type="hidden" name="digest" value="{b["candidate_digest"]}">'
              f'<input type="hidden" name="assessment" value="{assessment}">')
    if b["state"] != "held":
        return "<p>This batch is no longer held. No decision is possible.</p>"
    out = [("<section aria-labelledby='s8'><h2 id='s8'>Decision</h2>"
            "<p>A decision applies to exactly this version, digest and assessment.</p>")]
    for action, roles in _ACTIONS:
        if p.roles & roles:
            out.append(f'<form method="post" action="/batches/{b["id"]}/{action}">{hidden}'
                       f'<button type="submit">{action.capitalize()} this batch</button></form>')
    return "".join(out) + "</section>"


def _changed(p: Principal, c: dict[str, Any], ps: Callable[[Principal, str], str]) -> list[dict[str, Any]]:
    """Old and new value of each changed field. Rows beyond the stored detail cap have none.
    A manager value is an employee ID, so it shows as a keyed pseudonym."""
    def val(f: str, v: Any) -> Any:
        return ps(p, v) if f == "manager_id" and isinstance(v, str) and v else v
    o, n = c.get("old", {}), c.get("new", {})
    return [{"field": f, "old": val(f, o[f]), "new": val(f, n[f])}
            for f in c.get("fields", []) if f in o and f in n]


def _evidence(ev: dict[str, Any], p: Principal, n: int, ps: Callable[[Principal, str], str],
              table: Callable[..., str], nav: Callable[..., str], batch_id: UUID) -> str:
    f, exp = ev["features"], ev["expected"]
    rows = [[escape(labels.measure(k)), f"{f.get(k, 0):g}", f"{v['median']:g}", f"{v['p95']:g}"] for k, v in exp.items()]
    u = ev["uncertainty"]
    out = ["<section aria-labelledby='s2'><h2 id='s2'>Observed and expected</h2>",
           table("Change counts today against history", ["What was counted", "Today", "Median", "95th percentile"],
                 rows), "</section>"]
    why = "".join(f"<li>{escape(labels.measure(r['feature']))}: observed {r['observed']:g}, history 95th percentile "
                  f"{r['history_p95']:g}</li>" for r in ev["reasons"]) or f"<li>{escape(ev.get('reasons_note') or labels.NO_REASON)}</li>"
    verdict = ("The detector recommends a hold." if ev["hold"]
               else "The detector does not recommend a hold. The batch still waits for a person.")
    imp0 = ev["impact"]
    out.append(f"<section aria-labelledby='s3'><h2 id='s3'>What the detector found</h2><ul>{why}</ul>"
               f"<table><caption>Rank and impact are two separate measures</caption><thead><tr>"
               f"<th scope='col'>Unusualness rank against this tenant's own history</th>"
               f"<th scope='col'>Access impact (its own measure, not part of the rank)</th></tr></thead><tbody><tr>"
               f"<td>{ev['score']:.3f} (hold threshold {ev['threshold']:.3f} at budget {ev['budget']}). "
               f"A rank, not a probability.</td>"
               f"<td>{len(imp0.get('effects', []))} changes to access, {len(imp0.get('privileged_grants', []))} "
               f"privileged grants, {len(imp0.get('role_changes', []))} role changes</td></tr></tbody></table>"
               f"<p>{verdict} It cannot release.</p></section>")
    out.append(f"<section aria-labelledby='s4'><h2 id='s4'>Uncertainty</h2><p>History {u['history_days']} days, "
               f"calibration {u['calibration_days']} days. {escape(u['note'])}. "
               f"{'Too little history: the model abstains and holds.' if u['abstain'] else ''}</p></section>")
    imp = ev["impact"]
    effects = imp.get("effects", [])
    lo = (n - 1) * PAGE
    nm = demo_names(ev["changes"])

    def person(i: str) -> str:
        return escape(f"{nm[i]} ({ps(p, i)})" if i in nm else ps(p, i))
    erows = [[person(i), escape(labels.action(a))] for i, a in effects[lo:lo + PAGE]]
    out.append("<section aria-labelledby='s5'><h2 id='s5'>Predicted effect on access</h2>"
               f"<p>{len(effects)} effects, {len(imp.get('privileged_grants', []))} privileged grants, "
               f"{len(imp.get('role_changes', []))} role changes.</p>"
               + table("Effects (page of the full list)", ["Person", "What would happen"], erows)
               + nav(f"/batches/{batch_id}", n, len(effects)) + "</section>")
    plans = ev["authorization"]["plans"]
    prow = [[escape(str(q.get("plan_id", "plan"))), escape(str(q.get("size", "")))] for q in plans]
    out.append("<section aria-labelledby='s6'><h2 id='s6'>Authorization evidence</h2>"
               + (table("Plans on record", ["Plan", "Size"], prow) if prow
                  else "<p>No authorization evidence on record.</p>") + "</section>")
    ch = ev["changes"]
    def what(c: dict[str, Any]) -> str:
        v = {x["field"]: x for x in _changed(p, c, ps)}
        return escape(", ".join(
            f"{labels.field(f)}: {v[f]['old'] if v[f]['old'] not in (None, '') else 'empty'} to "
            f"{v[f]['new'] if v[f]['new'] not in (None, '') else 'empty'}" if f in v else labels.field(f)
            for f in c.get("fields", [])))
    crow = [[person(c["id"]), what(c)] for c in ch[lo:lo + PAGE]]
    out.append("<section aria-labelledby='s7'><h2 id='s7'>Changed identities</h2>"
               + table("Drill-down (page of the full list)", ["Person", "What changed"], crow)
               + nav(f"/batches/{batch_id}", n, len(ch)) + "</section>")
    return "".join(out)
