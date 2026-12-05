"""G5: client side of the independent audit store (services/audit_store).

`ship` copies new rows of audit_log, decision and model_event from the main database to the store with
compare-and-append against the head the store reports. `verify` downloads every line, checks the hash chain
and, with `expected_head`, the head you kept elsewhere (a cut at the end changes the head).
Limit: a row is shipped only when it is older than `lag_s` seconds, because a slow transaction can commit a low
id late. A transaction longer than the lag can be missed. Run `ship` often and compare row counts yourself.
"""
from __future__ import annotations

from typing import Any

import httpx
import psycopg

from nullshift.obs.auditchain import GENESIS, verify

SQL = {
    "audit_log": ("SELECT tenant_id, id, actor, event, detail, at FROM audit_log WHERE id > %s"
                  " AND at < now() - make_interval(secs => %s) ORDER BY id LIMIT %s"),
    "decision": ("SELECT tenant_id, id, batch_id, verdict, reviewer, batch_version, candidate_digest, decided_at"
                 " FROM decision WHERE id > %s AND decided_at < now() - make_interval(secs => %s) ORDER BY id LIMIT %s"),
    "model_event": ("SELECT tenant_id, id, kind, model_id, from_model, generation, actor, at FROM model_event"
                    " WHERE id > %s AND at < now() - make_interval(secs => %s) ORDER BY id LIMIT %s"),
}


class Store:
    def __init__(self, url: str, token: str) -> None:
        self.http = httpx.Client(base_url=url, headers={"Authorization": f"Bearer {token}"}, timeout=10)

    def head(self) -> dict[str, Any]:
        r = self.http.get("/head")
        r.raise_for_status()
        return dict(r.json())

    def append(self, expected: str, lines: list[dict[str, Any]]) -> httpx.Response:
        return self.http.post("/append", json={"expected_head": expected, "lines": lines})

    def lines(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        while True:
            r = self.http.get("/lines", params={"after": out[-1]["seq"] if out else 0, "limit": 1000})
            r.raise_for_status()
            page = r.json()["lines"]
            if not page:
                return out
            out += page


def _plain(r: dict[str, Any]) -> dict[str, Any]:  # same body shape as scripts/export_audit.py
    return {k: (v if isinstance(v, int | dict | list | type(None)) else str(v)) for k, v in r.items()}


def ship(src: psycopg.Connection[Any], store: Store, lag_s: float = 5.0, batch: int = 500) -> int:
    """Send every row the store does not have yet. Returns the number of lines added. Stops on a 409."""
    from psycopg.rows import dict_row
    cur = src.cursor(row_factory=dict_row)
    sent = 0
    for table, sql in SQL.items():
        while True:
            h = store.head()
            rows = cur.execute(sql, (h["cursor"].get(table, 0), lag_s, batch)).fetchall()
            if not rows:
                break
            r = store.append(h["head"], [{"table": table, **_plain(x)} for x in rows])
            if r.status_code == 409:  # another shipper won the race: read the head again and retry
                continue
            r.raise_for_status()
            sent += len(rows)
    return sent


def check(store: Store, expected_head: str | None = None) -> tuple[bool, int, str]:
    """(ok, lines, head or reason). The store gives `seq`, `hash` and `body`. Gaps in seq count as a cut."""
    import json
    got = store.lines()
    seqs = [x["seq"] for x in got]
    if seqs and seqs != list(range(seqs[0], seqs[0] + len(seqs))) or (seqs and seqs[0] != 1):
        return False, len(got), "gap in the line numbers (a line was removed)"
    ok, n, info = verify(json.dumps({"body": x["body"], "hash": x["hash"]}) for x in got)
    if ok and expected_head is not None and info != expected_head:
        return False, n, f"head {info} differs from the stored head (lines removed at the end?)"
    return ok, n, info if got else GENESIS
