"""Reviewer workspace (SRE-04). Server-rendered HTML, no script, no extra dependency.

Rules:
- The bearer token gives tenant, domains and roles. Nothing else names a tenant.
- Every decision form carries batch id, version, digest and assessment id. The server passes them
  to the authorized release calls, which refuse a stale version, digest or model.
- Redaction: employee ids never appear. A keyed pseudonym (`emp-xxxxxxxx`) replaces each id.
  The key stays in the process. Category values (department, title) are shown as they are.
- Lists are paginated (`PAGE` rows). Pages are accessible by structure: lang, landmarks, one h1,
  captions, header scopes, labels, real buttons, no positive tabindex.
Limit: no browser login flow. Callers send `Authorization: Bearer <access token>`.
"""
from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable
from html import escape
from typing import Any
from urllib.parse import parse_qs
from uuid import UUID

import psycopg
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from nullshift.auth import release as authz
from nullshift.auth.tokens import Principal, TokenVerifier, Unauthenticated
from nullshift.control.release import Refused, tenant_tx

PAGE = 25
Conn = Callable[[], psycopg.Connection[Any]]


def create_app(verifier: TokenVerifier, connect: Conn, pepper: bytes) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def who(authorization: str | None) -> Principal:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(401, "bearer token required")
        try:
            p = verifier.verify(authorization[7:].strip())
        except Unauthenticated as e:
            raise HTTPException(401, "invalid token") from e
        if not p.roles & {"reviewer", "approver"}:
            raise HTTPException(403, "reviewer or approver role required")
        return p

    def ps(p: Principal, ident: str) -> str:
        return "emp-" + hmac.new(pepper, f"{p.tenant}|{ident}".encode(), hashlib.sha256).hexdigest()[:8]

    def page(title: str, body: str, status: int = 200) -> HTMLResponse:
        html = (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
                f'<meta name="viewport" content="width=device-width, initial-scale=1">'
                f"<title>{escape(title)} - NullShift review</title></head><body>"
                f'<a href="#main">Skip to main content</a>'
                f'<header><nav aria-label="Primary"><a href="/batches">Held batches</a></nav></header>'
                f'<main id="main"><h1>{escape(title)}</h1>{body}</main></body></html>')
        return HTMLResponse(html, status_code=status)

    def nav(path: str, n: int, total: int, extra: str = "") -> str:
        pages = max(1, -(-total // PAGE))
        prev = f'<a href="{path}?page={n - 1}{extra}">Previous page</a> ' if n > 1 else ""
        nxt = f' <a href="{path}?page={n + 1}{extra}">Next page</a>' if n < pages else ""
        return f'<nav aria-label="Pages"><p>{prev}Page {n} of {pages}{nxt}</p></nav>'

    @app.get("/batches", response_class=HTMLResponse)
    def batches(page_no: int = Query(1, alias="page"), authorization: str | None = Header(default=None)) -> HTMLResponse:
        p = who(authorization)
        n = max(1, page_no)
        with connect() as conn, tenant_tx(conn, p.tenant) as cur:
            cur.execute("SELECT count(*) AS n FROM batch WHERE state = 'held' AND domain_id = ANY(%s)",
                        (list(p.domains),))
            total = int(cur.fetchone()["n"])  # type: ignore[index]
            cur.execute("SELECT b.id, b.version, b.created_at, m.row_count, m.blocking_violations "
                        "FROM batch b LEFT JOIN batch_manifest m ON m.batch_id = b.id "
                        "WHERE b.state = 'held' AND b.domain_id = ANY(%s) "
                        "ORDER BY b.created_at, b.id LIMIT %s OFFSET %s",
                        (list(p.domains), PAGE, (n - 1) * PAGE))
            rows = cur.fetchall()
        body = "".join(
            f'<tr><th scope="row"><a href="/batches/{r["id"]}">{str(r["id"])[:8]}</a></th>'
            f'<td>{r["version"]}</td><td>{escape(str(r["created_at"])[:19])}</td>'
            f'<td>{r["row_count"]}</td><td>{r["blocking_violations"]}</td></tr>' for r in rows)
        return page("Held batches", f'<table><caption>Batches waiting for a decision</caption><thead><tr>'
                    f'<th scope="col">Batch</th><th scope="col">Version</th><th scope="col">Sealed</th>'
                    f'<th scope="col">Rows</th><th scope="col">Blocking violations</th></tr></thead>'
                    f"<tbody>{body}</tbody></table>" + nav("/batches", n, total))

    def table(caption: str, head: list[str], rows: list[list[str]]) -> str:
        h = "".join(f'<th scope="col">{escape(c)}</th>' for c in head)
        b = "".join("<tr>" + f'<th scope="row">{r[0]}</th>' + "".join(f"<td>{c}</td>" for c in r[1:])
                    + "</tr>" for r in rows)
        return f"<table><caption>{escape(caption)}</caption><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"

    @app.get("/batches/{batch_id}", response_class=HTMLResponse)
    def detail(batch_id: UUID, page_no: int = Query(1, alias="page"),
               authorization: str | None = Header(default=None)) -> HTMLResponse:
        p = who(authorization)
        n = max(1, page_no)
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
            hist = cur.fetchone()["h"]  # type: ignore[index]
        s = [(f"<section aria-labelledby='s1'><h2 id='s1'>Summary</h2><p>State {escape(b['state'])}, "
              f"version {b['version']}, digest <code>{b['candidate_digest']}</code>.</p></section>")]
        if a is None:
            s.append("<p>No assessment exists for this batch. A decision is not possible.</p>")
        else:
            ev = a["evidence"]
            s.append(_evidence(ev, p, n, ps, table, nav, batch_id))
            s.append(_forms(b, a["id"], p))
        s.append("<section aria-labelledby='s9'><h2 id='s9'>History</h2>" + table(
            "Decisions and audit entries", ["When", "Who", "Event"],
            [[escape(str(h["at"])[:19]), escape(h["actor"]), escape(h["event"])] for h in hist]) + "</section>")
        return page(f"Batch {str(batch_id)[:8]}", "".join(s))

    async def decide(request: Request, batch_id: UUID, action: str, version: int,
                     digest: str, assessment: int, authorization: str | None) -> HTMLResponse:
        p = who(authorization)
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
            return page("Decision refused", f"<p>{escape(str(e))}. Nothing changed. "
                        f'<a href="/batches/{batch_id}">Open the batch again</a>.</p>', 409)
        return page("Decision recorded", f'<p>{escape(action)} recorded for version {version}. '
                    f'<a href="/batches">Back to the list</a>.</p>')

    @app.post("/batches/{batch_id}/{action}", response_class=HTMLResponse)
    async def post(request: Request, batch_id: UUID, action: str,
                   authorization: str | None = Header(default=None)) -> HTMLResponse:
        # Plain form body, parsed here: no multipart dependency is needed.
        form = parse_qs((await request.body()).decode(), strict_parsing=False)
        try:
            version, digest = int(form["version"][0]), form["digest"][0]
            assessment = int(form.get("assessment", ["0"])[0])
        except (KeyError, ValueError, IndexError) as e:
            raise HTTPException(400, "version, digest and assessment are required") from e
        return await decide(request, batch_id, action, version, digest, assessment, authorization)

    return app


def _forms(b: dict[str, Any], assessment: int, p: Principal) -> str:
    hidden = (f'<input type="hidden" name="version" value="{b["version"]}">'
              f'<input type="hidden" name="digest" value="{b["candidate_digest"]}">'
              f'<input type="hidden" name="assessment" value="{assessment}">')
    if b["state"] != "held":
        return "<p>This batch is no longer held. No decision is possible.</p>"
    out = [("<section aria-labelledby='s8'><h2 id='s8'>Decision</h2>"
            "<p>A decision applies to exactly this version, digest and assessment.</p>")]
    for action, roles in (("recommend", {"reviewer"}), ("approve", {"approver"}),
                          ("reject", {"reviewer", "approver"})):
        if p.roles & roles:
            out.append(f'<form method="post" action="/batches/{b["id"]}/{action}">{hidden}'
                       f'<button type="submit">{action.capitalize()} this batch</button></form>')
    return "".join(out) + "</section>"


def _evidence(ev: dict[str, Any], p: Principal, n: int, ps: Callable[[Principal, str], str],
              table: Callable[..., str], nav: Callable[..., str], batch_id: UUID) -> str:
    f, exp = ev["features"], ev["expected"]
    rows = [[escape(k), f"{f.get(k, 0):g}", f"{v['median']:g}", f"{v['p95']:g}"] for k, v in exp.items()]
    u = ev["uncertainty"]
    out = ["<section aria-labelledby='s2'><h2 id='s2'>Observed and expected</h2>",
           table("Change counts today against history", ["Measure", "Observed", "Median", "95th percentile"],
                 rows), "</section>"]
    why = "".join(f"<li>{escape(r['feature'])}: observed {r['observed']:g}, history 95th percentile "
                  f"{r['history_p95']:g}</li>" for r in ev["reasons"]) or "<li>No single measure stands out.</li>"
    out.append(f"<section aria-labelledby='s3'><h2 id='s3'>Why it was held</h2><ul>{why}</ul>"
               f"<p>Score {ev['score']:.3f}, hold threshold {ev['threshold']:.3f} at budget {ev['budget']}. "
               f"The detector recommends a hold. It cannot release.</p></section>")
    out.append(f"<section aria-labelledby='s4'><h2 id='s4'>Uncertainty</h2><p>History {u['history_days']} days, "
               f"calibration {u['calibration_days']} days. {escape(u['note'])}. "
               f"{'Too little history: the model abstains and holds.' if u['abstain'] else ''}</p></section>")
    imp = ev["impact"]
    effects = imp.get("effects", [])
    lo = (n - 1) * PAGE
    erows = [[escape(ps(p, i)), escape(a)] for i, a in effects[lo:lo + PAGE]]
    out.append("<section aria-labelledby='s5'><h2 id='s5'>Predicted effect on access</h2>"
               f"<p>{len(effects)} effects, {len(imp.get('privileged_grants', []))} privileged grants, "
               f"{len(imp.get('role_changes', []))} role changes.</p>"
               + table("Effects (page of the full list)", ["Identity", "Action"], erows)
               + nav(f"/batches/{batch_id}", n, len(effects)) + "</section>")
    plans = ev["authorization"]["plans"]
    prow = [[escape(str(q.get("plan_id", "plan"))), escape(str(q.get("size", "")))] for q in plans]
    out.append("<section aria-labelledby='s6'><h2 id='s6'>Authorization evidence</h2>"
               + (table("Plans on record", ["Plan", "Size"], prow) if prow
                  else "<p>No authorization evidence on record.</p>") + "</section>")
    ch = ev["changes"]
    crow = [[escape(ps(p, c["id"])), escape(", ".join(c["fields"]))] for c in ch[lo:lo + PAGE]]
    out.append("<section aria-labelledby='s7'><h2 id='s7'>Changed identities</h2>"
               + table("Drill-down (page of the full list)", ["Identity", "Fields changed"], crow)
               + nav(f"/batches/{batch_id}", n, len(ch)) + "</section>")
    return "".join(out)
