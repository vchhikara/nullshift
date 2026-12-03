"""Mock IGA target (GOV-09). A separate process. Its ledger lives in its own SQLite file that
NullShift never opens. Four credentials: push (publisher), readback (reconciler), oracle (tests),
control (faults). Push mode takes an import. Pull mode fetches from the NullShift gateway.

Faults (PUT /_control/faults): lost_ack (apply, then stall), accept_202 (queue, apply on tick),
partial_at (apply N effects, then fail), non_idempotent (ignore Idempotency-Key),
reject_with (answer a status, no effect).
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import sqlite3
import threading
import time
import uuid
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Request, Response

SCHEMA = """
CREATE TABLE IF NOT EXISTS apply_log (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, op_id TEXT,
  domain TEXT, generation INTEGER, digest TEXT, via TEXT, created INT, updated INT, deleted INT,
  complete INT);
CREATE TABLE IF NOT EXISTS effect (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, op_id TEXT,
  domain TEXT, generation INTEGER, digest TEXT, subject TEXT, action TEXT, via TEXT);
CREATE TABLE IF NOT EXISTS request_log (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL,
  credential TEXT, method TEXT, path TEXT, op_id TEXT, outcome TEXT);
CREATE TABLE IF NOT EXISTS domain_state (domain TEXT PRIMARY KEY, generation INT, digest TEXT,
  state TEXT, rows TEXT);
CREATE TABLE IF NOT EXISTS op_seen (op_id TEXT PRIMARY KEY, response TEXT);
CREATE TABLE IF NOT EXISTS pending (op_id TEXT PRIMARY KEY, domain TEXT, generation INT, body BLOB);
"""


def _mac(key: bytes, *parts: object) -> str:
    return hmac.new(key, "|".join(str(p) for p in parts).encode(), hashlib.sha256).hexdigest()


class Ledger:
    def __init__(self, path: str) -> None:
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.executescript(SCHEMA)
        self.lock = threading.Lock()

    def q(self, sql: str, *a: Any) -> list[tuple[Any, ...]]:
        with self.lock:
            return self.db.execute(sql, a).fetchall()


def create_app(db_path: str, push: str, readback: str, oracle: str, control: str,
               key: bytes) -> FastAPI:
    app = FastAPI(title="mock-iga")
    led = Ledger(db_path)
    faults: dict[str, Any] = {}
    sessions: dict[str, dict[str, Any]] = {}

    def auth(request: Request, token: str, who: str, op: str = "") -> None:
        ok = hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {token}")
        led.q("INSERT INTO request_log (ts, credential, method, path, op_id, outcome)"
              " VALUES (?,?,?,?,?,?)", time.time(), who, request.method, request.url.path, op,
              "ok" if ok else "denied")
        if not ok:
            raise HTTPException(401, "bad credential")

    def apply(op: str, domain: str, generation: int, body: bytes, via: str,
              limit: int | None = None) -> dict[str, Any]:
        new = {r["id"]: r for r in map(json.loads, body.splitlines())}
        cur = led.q("SELECT rows FROM domain_state WHERE domain=?", domain)
        old = json.loads(cur[0][0]) if cur else {}
        effects = ([(i, "create") for i in sorted(set(new) - set(old))]
                   + [(i, "update") for i in sorted(set(new) & set(old)) if new[i] != old[i]]
                   + [(i, "delete") for i in sorted(set(old) - set(new))])
        pdigest = digest = hashlib.sha256(body).hexdigest()  # payload digest goes in the ledger
        done = effects if limit is None else effects[:limit]
        complete = len(done) == len(effects)
        rows = dict(old)
        for i, a in done:
            if a == "delete":
                rows.pop(i, None)
            else:
                rows[i] = new[i]
        if not complete:
            digest = hashlib.sha256(b"partial:" + body).hexdigest()
        now = time.time()
        for i, a in done:
            led.q("INSERT INTO effect (ts, op_id, domain, generation, digest, subject, action, via)"
                  " VALUES (?,?,?,?,?,?,?,?)", now, op, domain, generation, digest, i, a, via)
        led.q("INSERT INTO apply_log (ts, op_id, domain, generation, digest, via, created,"
              " updated, deleted, complete) VALUES (?,?,?,?,?,?,?,?,?,?)", now, op, domain,
              generation, pdigest, via, sum(a == "create" for _, a in done),
              sum(a == "update" for _, a in done), sum(a == "delete" for _, a in done),
              int(complete))
        led.q("INSERT INTO domain_state (domain, generation, digest, state, rows)"
              " VALUES (?,?,?,?,?) ON CONFLICT(domain) DO UPDATE SET generation=excluded."
              "generation, digest=excluded.digest, state=excluded.state, rows=excluded.rows",
              domain, generation, digest, "complete" if complete else "partial", json.dumps(rows))
        return {"digest": digest, "complete": complete}

    def receipt(op: str, domain: str, generation: int, digest: str) -> dict[str, Any]:
        return {"status": "applied", "op_id": op, "domain": domain, "generation": generation,
                "digest": digest, "mac": _mac(key, op, domain, generation, digest, "applied")}

    @app.post("/v1/import")
    async def import_(request: Request, domain: str, generation: int,
                      idempotency_key: str = Header(default="")) -> Response:
        auth(request, push, "push", idempotency_key)
        body = await request.body()
        op = idempotency_key or str(uuid.uuid4())
        if code := faults.get("reject_with"):
            led.q("UPDATE request_log SET outcome='rejected' WHERE seq=(SELECT max(seq)"
                  " FROM request_log)")
            raise HTTPException(int(code), "rejected before any effect")
        if not faults.get("non_idempotent"):
            seen = led.q("SELECT response FROM op_seen WHERE op_id=?", op)
            if seen:  # duplicate request: same answer, no new effect
                return Response(seen[0][0], 200, media_type="application/json")
        if faults.get("accept_202"):
            led.q("INSERT OR REPLACE INTO pending VALUES (?,?,?,?)", op, domain, generation, body)
            return Response(json.dumps({"status": "accepted", "op_id": op}), 202,
                            media_type="application/json")
        res = apply(op, domain, generation, body, "push", faults.get("partial_at"))
        if not res["complete"]:
            raise HTTPException(500, "partial import")
        out = json.dumps(receipt(op, domain, generation, res["digest"]))
        led.q("INSERT OR REPLACE INTO op_seen VALUES (?,?)", op, out)
        if faults.get("lost_ack"):
            await asyncio.sleep(float(faults["lost_ack"]))
            raise HTTPException(504, "acknowledgement lost")
        return Response(out, 200, media_type="application/json")

    @app.get("/v1/readback")
    def readback_(request: Request, domain: str) -> dict[str, Any]:
        auth(request, readback, "readback")
        r = led.q("SELECT generation, digest, state FROM domain_state WHERE domain=?", domain)
        g, d, s = r[0] if r else (0, "", "empty")
        return {"domain": domain, "generation": g, "digest": d, "state": s,
                "mac": _mac(key, "readback", domain, g, d, s)}

    @app.get("/oracle/ledger")
    def oracle_(request: Request) -> dict[str, Any]:
        auth(request, oracle, "oracle")
        cols = {"apply_log": "ts,op_id,domain,generation,digest,via,created,updated,deleted,complete",
                "effect": "op_id,domain,generation,digest,subject,action,via",
                "request_log": "credential,method,path,op_id,outcome"}
        out: dict[str, Any] = {}
        for t, c in cols.items():
            out[t] = [dict(zip(c.split(","), r, strict=True))
                      for r in led.q(f"SELECT {c} FROM {t} ORDER BY seq")]
        return out

    def ctl(request: Request) -> None:
        if not hmac.compare_digest(request.headers.get("x-control-token", ""), control):
            raise HTTPException(401, "bad control token")

    @app.put("/_control/faults")
    async def set_faults(request: Request) -> dict[str, Any]:
        ctl(request)
        faults.clear()
        faults.update(await request.json())
        return faults

    @app.post("/_control/tick")
    def tick(request: Request) -> dict[str, int]:
        """Apply queued 202 imports (the delayed apply)."""
        ctl(request)
        rows = led.q("SELECT op_id, domain, generation, body FROM pending")
        for op, dom, gen, body in rows:
            res = apply(op, dom, gen, body, "push")
            led.q("INSERT OR REPLACE INTO op_seen VALUES (?,?)", op,
                  json.dumps(receipt(op, dom, gen, res["digest"])))
            led.q("DELETE FROM pending WHERE op_id=?", op)
        return {"applied": len(rows)}

    # --- pull mode: fetch from the NullShift gateway, apply when the last page arrived ---
    @app.post("/_control/pull/start")
    async def pull_start(request: Request) -> dict[str, Any]:
        ctl(request)
        a = await request.json()
        h = {"Authorization": f"Bearer {a['token']}"}
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.post(f"{a['gateway']}/v1/domains/{a['domain']}/open", headers=h)
        if r.status_code != 200:
            return {"ok": False, "status": r.status_code, "detail": r.text}
        info = r.json()
        sid = uuid.uuid4().hex
        sessions[sid] = {"gateway": a["gateway"], "h": h, "domain": a["domain"], "info": info,
                         "next": info["cursor"], "last": info["cursor"], "lines": [], "done": False}
        return {"ok": True, "session": sid, "generation": info["generation"]}

    @app.post("/_control/pull/continue")
    async def pull_continue(request: Request) -> dict[str, Any]:
        ctl(request)
        a = await request.json()
        s = sessions[a["session"]]
        left = a.get("pages")
        async with httpx.AsyncClient(timeout=5) as c:
            while s["next"] and (left is None or left > 0):
                s["last"] = s["next"]
                r = await c.get(f"{s['gateway']}/v1/pages", params={"cursor": s["next"]},
                                headers=s["h"])
                if r.status_code != 200:
                    return {"ok": False, "status": r.status_code, "detail": r.text}
                doc = r.json()
                if doc["generation"] != s["info"]["generation"]:
                    return {"ok": False, "detail": "generation changed mid import"}
                s["lines"] += doc["lines"]
                s["next"] = doc["next"]
                left = None if left is None else left - 1
            if s["next"] is None and not s["done"]:
                body = "".join(line + "\n" for line in s["lines"]).encode()
                op = f"pull-{a['session']}"
                res = apply(op, s["domain"], s["info"]["generation"], body, "pull")
                s["done"] = True
                async with httpx.AsyncClient(timeout=5) as c2:  # release the reader lease
                    await c2.post(f"{s['gateway']}/v1/readers/close",
                                  params={"cursor": s["last"]}, headers=s["h"])
                return {"ok": True, "done": True, "digest": res["digest"]}
        return {"ok": True, "done": s["done"], "lines": len(s["lines"])}

    return app
