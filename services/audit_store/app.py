"""Independent audit store (G5). Own process, own database, own login (`ns_audit`).

POST /append  {"expected_head": H, "lines": [body, ...]}  compare-and-append: it stores the lines only when H is
              the current head hash. Else it answers 409 with the current head. The server computes every hash.
GET  /head    {"head": hash, "lines": n, "cursor": {table: highest shipped id}}
GET  /lines?after=SEQ&limit=N   the lines for the verify command
Every call needs the bearer token. The service binds 127.0.0.1 (main.py).
"""
import hmac
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import psycopg
import psycopg.conninfo
import psycopg.sql
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from nullshift.obs.auditchain import GENESIS, line_hash

LOCK_KEY = 0x4E534155  # one append at a time (advisory lock, released at commit)


class Append(BaseModel):
    expected_head: str
    lines: list[dict[str, Any]]


def _head(cur: psycopg.Cursor[Any]) -> str:
    row = cur.execute("SELECT hash FROM audit_line ORDER BY seq DESC LIMIT 1").fetchone()
    return str(row[0]) if row else GENESIS


def create_app(connect: Callable[[], psycopg.Connection[Any]], token: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def auth(authorization: str = Header(default="")) -> None:
        if not hmac.compare_digest(authorization, f"Bearer {token}"):
            raise HTTPException(401, "bad token")

    @app.get("/head", dependencies=[Depends(auth)])
    def head() -> dict[str, Any]:
        with connect() as c:
            cur = c.cursor()
            cursor = {t: int(m) for t, m in cur.execute(
                "SELECT body->>'table', max((body->>'id')::bigint) FROM audit_line"
                " WHERE body ? 'table' AND body ? 'id' GROUP BY 1").fetchall()}
            n = cur.execute("SELECT count(*) FROM audit_line").fetchone()[0]  # type: ignore[index]
            return {"head": _head(cur), "lines": n, "cursor": cursor}

    @app.post("/append", dependencies=[Depends(auth)])
    def append(req: Append) -> dict[str, Any]:
        with connect() as c:
            cur = c.cursor()
            cur.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
            now = _head(cur)
            if now != req.expected_head:
                raise HTTPException(409, {"error": "head differs", "head": now})
            for body in req.lines:
                h = line_hash(now, body)
                key = f"{body['table']}:{body['id']}" if "table" in body and "id" in body else None
                try:
                    cur.execute("INSERT INTO audit_line (prev, hash, body, src_key) VALUES (%s, %s, %s, %s)",
                                (now, h, json.dumps(body), key))
                except psycopg.errors.UniqueViolation:
                    raise HTTPException(422, {"error": "line already stored", "key": key}) from None
                now = h
            return {"head": now, "added": len(req.lines)}

    @app.get("/lines", dependencies=[Depends(auth)])
    def lines(after: int = 0, limit: int = 1000) -> dict[str, Any]:
        with connect() as c:
            rows = c.execute("SELECT seq, hash, body FROM audit_line WHERE seq > %s ORDER BY seq LIMIT %s",
                             (after, min(limit, 5000))).fetchall()
            return {"lines": [{"seq": s, "hash": h, "body": b} for s, h, b in rows]}

    return app


def init_db(admin_dsn: str, dbname: str, ns_audit_password: str) -> None:
    """Admin step, run once with the superuser login: create the login, the database and the table."""
    with psycopg.connect(admin_dsn, autocommit=True) as a:
        verb = "ALTER" if a.execute("SELECT 1 FROM pg_roles WHERE rolname = 'ns_audit'").fetchone() else "CREATE"
        a.execute(psycopg.sql.SQL(verb + " ROLE ns_audit LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}")
                  .format(psycopg.sql.Literal(ns_audit_password)))
        if not a.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,)).fetchone():
            a.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(dbname)))
            a.execute(psycopg.sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(psycopg.sql.Identifier(dbname)))
            a.execute(psycopg.sql.SQL("GRANT CONNECT ON DATABASE {} TO ns_audit").format(psycopg.sql.Identifier(dbname)))
    admin_db = psycopg.conninfo.make_conninfo(admin_dsn, dbname=dbname)
    with psycopg.connect(admin_db, autocommit=True) as a:
        a.execute((Path(__file__).parent / "schema.sql").read_text())  # type: ignore[call-overload]
