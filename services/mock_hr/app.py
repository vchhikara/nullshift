"""Mock HR source (ING-06). A separate process with its own credentials and its own memory.

Data API (bearer token): open a pinned snapshot or delta, then follow signed cursors.
Control API (second token): publish generations and inject faults. NullShift never gets the
control token.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response

Row = dict[str, Any]


def _bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _digest(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class State:
    def __init__(self, source_id: str, domain: str) -> None:
        self.source_id = source_id
        self.domain = domain
        self.generations: dict[int, dict[str, Row]] = {0: {}}
        self.as_of: dict[int, str] = {0: "1970-01-01T00:00:00Z"}
        self.page_size = 100
        self.faults: dict[str, Any] = {}
        self.plans: dict[str, list[Row]] = {}  # date (YYYY-MM-DD) to plan records
        self.sessions: dict[str, dict[str, Any]] = {}
        self.requests_seen = 0
        self.cursor_key = secrets.token_bytes(32)

    @property
    def current(self) -> int:
        return max(self.generations)

    def delta_rows(self, a: int, b: int) -> list[Row]:
        old, new = self.generations[a], self.generations[b]
        out: list[Row] = []
        for i in sorted(set(old) | set(new)):
            if i not in new:
                out.append({"id": i, "op": "delete"})  # explicit tombstone
            elif i not in old:
                out.append({"op": "upsert", **new[i]})
            else:
                changed = {k: v for k, v in new[i].items() if old[i].get(k) != v or k not in old[i]}
                if changed:  # a missing key means "unchanged". An explicit null means "set to null".
                    out.append({"op": "upsert", "id": i, **changed})
        return out

    def pages(self, rows: list[Row]) -> list[list[Row]]:
        n = self.page_size
        return [rows[i:i + n] for i in range(0, len(rows), n)] or [[]]

    def sign(self, payload: dict[str, Any]) -> str:
        raw = _bytes(payload)
        mac = hmac.new(self.cursor_key, raw, hashlib.sha256).hexdigest()
        return base64.urlsafe_b64encode(raw).decode() + "." + mac

    def unsign(self, cursor: str) -> dict[str, Any]:
        try:
            body, mac = cursor.split(".")
            raw = base64.urlsafe_b64decode(body.encode())
            ok = hmac.compare_digest(hmac.new(self.cursor_key, raw, hashlib.sha256).hexdigest(), mac)
            if not ok:
                raise ValueError
            return json.loads(raw)  # type: ignore[no-any-return]
        except Exception:
            raise HTTPException(400, "bad cursor") from None


def create_app(token: str, control_token: str, source_id: str = "hr-1",
               domain: str = "employees") -> FastAPI:
    st = State(source_id, domain)
    app = FastAPI(title="mock-hr")

    def auth(authorization: str = Header(default="")) -> None:
        if not hmac.compare_digest(authorization, f"Bearer {token}"):
            raise HTTPException(401, "bad credential")

    def control(x_control_token: str = Header(default="")) -> None:
        if not hmac.compare_digest(x_control_token, control_token):
            raise HTTPException(401, "bad control credential")

    # ---- control ----
    @app.post("/_control/generations", dependencies=[Depends(control)])
    async def publish(request: Request) -> dict[str, int]:
        body = await request.json()
        g = st.current + 1
        st.generations[g] = {r["id"]: r for r in body["rows"]}
        st.as_of[g] = body.get("as_of", f"2026-01-{g:02d}T00:00:00Z")
        if "page_size" in body:
            st.page_size = int(body["page_size"])
        return {"generation": g}

    @app.post("/_control/plans", dependencies=[Depends(control)])
    async def publish_plans(request: Request) -> dict[str, int]:
        """Plan records for one date: [{plan_id, scope_digest, size}]. The source keeps those fields only."""
        body = await request.json()
        st.plans[body["date"]] = [{k: x[k] for k in ("plan_id", "scope_digest", "size")} for x in body["plans"]]
        return {"plans": len(st.plans[body["date"]])}

    @app.put("/_control/faults", dependencies=[Depends(control)])
    async def set_faults(request: Request) -> dict[str, Any]:
        st.faults = await request.json()
        st.requests_seen = 0
        return st.faults

    # ---- data ----
    def build(kind: str, a: int, b: int) -> dict[str, Any]:
        rows = (sorted(st.generations[b].values(), key=lambda r: str(r["id"]))
                if kind == "snapshot" else st.delta_rows(a, b))
        if st.faults.get("duplicate_row") and rows:
            rows = [*rows, dict(rows[0])]  # the same identity twice in one set
        pages = st.pages(rows)
        sid = f"{kind}-{a}-{b}"  # same request, same bytes: a retry must be idempotent
        bodies = [_bytes({"snapshot_id": sid, "generation": b, "part": i, "rows": p})
                  for i, p in enumerate(pages)]
        st.sessions[sid] = {"kind": kind, "from": a, "gen": b, "bodies": bodies, "pages": pages}
        f = st.faults
        digests = [_digest(x) for x in bodies]
        if "lie_part_digest" in f:
            digests[f["lie_part_digest"]] = "0" * 64
        info = {
            "source_id": st.source_id, "domain": st.domain, "kind": kind, "snapshot_id": sid,
            "generation": b, "from_generation": a if kind == "delta" else None,
            "as_of": st.as_of[b], "schema_version": 1,
            "parts": len(pages) + f.get("manifest_parts_delta", 0),
            "rows": len(rows) + f.get("manifest_rows_delta", 0),
            "part_digests": digests, "complete": True,
            "first_cursor": st.sign({"sid": sid, "seq": 0, "exp": time.time() + 600}),
        }
        return info

    @app.get("/v1/plans", dependencies=[Depends(auth)])
    async def plans(date: str) -> dict[str, Any]:
        """Authorized plan records for one date. An empty list when the source has none."""
        return {"source_id": st.source_id, "date": date, "plans": st.plans.get(date, [])}

    @app.post("/v1/snapshots", dependencies=[Depends(auth)])
    async def open_snapshot(request: Request) -> dict[str, Any]:
        body = await request.json()
        g = body.get("generation", st.current)
        if g not in st.generations:
            raise HTTPException(404, "unknown generation")
        return build("snapshot", 0, g)

    @app.post("/v1/deltas", dependencies=[Depends(auth)])
    async def open_delta(request: Request) -> dict[str, Any]:
        body = await request.json()
        a, b = body["from_generation"], body.get("to_generation", st.current)
        if a not in st.generations or b not in st.generations or a >= b:
            raise HTTPException(404, "unknown generation range")
        return build("delta", a, b)

    @app.get("/v1/pages", dependencies=[Depends(auth)])
    async def page(cursor: str) -> Response:
        st.requests_seen += 1
        f = st.faults
        if st.requests_seen <= f.get("error_first", 0):
            raise HTTPException(503, "injected failure")
        if f.get("slow_ms"):
            await asyncio.sleep(f["slow_ms"] / 1000)
        c = st.unsign(cursor)
        if c["exp"] < time.time():
            raise HTTPException(410, "cursor expired")
        sess = st.sessions.get(c["sid"])
        if sess is None:
            raise HTTPException(404, "unknown snapshot")
        n = len(sess["bodies"])
        order = list(range(n))
        if "reorder" in f:
            i, j = f["reorder"]
            order[i], order[j] = order[j], order[i]
        if "missing_part" in f and f["missing_part"] in order:
            order.remove(f["missing_part"])
        if "duplicate_conflict" in f and f["duplicate_conflict"] in order:
            k = order.index(f["duplicate_conflict"])
            order.insert(k + 1, -1)  # -1 marks the conflicting second copy
        pos = c["seq"]
        if pos >= len(order):
            raise HTTPException(404, "past the end")
        idx = order[pos]
        if idx == -1:
            src = sess["pages"][f["duplicate_conflict"]]
            body = _bytes({"snapshot_id": c["sid"], "generation": sess["gen"],
                           "part": f["duplicate_conflict"],
                           "rows": [{**r, "department": "TAMPERED"} if r.get("id") else r
                                    for r in src]})
        elif f.get("replay_part") == idx and sess["gen"] > 1:
            old = st.generations[sess["gen"] - 1]
            body = _bytes({"snapshot_id": c["sid"], "generation": sess["gen"] - 1, "part": idx,
                           "rows": sorted(old.values(), key=lambda r: str(r["id"]))[:st.page_size]})
        elif f.get("unpinned") and pos > 0:
            cur = sorted(st.generations[st.current].values(), key=lambda r: str(r["id"]))
            body = _bytes({"snapshot_id": c["sid"], "generation": st.current, "part": idx,
                           "rows": cur[:st.page_size]})
        else:
            body = sess["bodies"][idx]
        nxt = (st.sign({"sid": c["sid"], "seq": pos + 1, "exp": time.time() + 600})
               if pos + 1 < len(order) else None)
        return Response(body, media_type="application/json",
                        headers={"X-Next-Cursor": nxt or ""})

    return app
