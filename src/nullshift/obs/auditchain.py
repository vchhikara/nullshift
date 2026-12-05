"""G5: hash-chained export of the audit trail. Each line holds the hash of the line before it, so a
changed, removed or reordered line breaks every hash after it. Store the head hash (printed by the
export) somewhere the database operator cannot write: a WORM store is the platform's job (docs/deploy-notes.md)."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from typing import Any

GENESIS = "0" * 64
TABLES = (  # fixed order, fixed sort key: the same database gives the same chain
    ("audit_log", "SELECT tenant_id, id, actor, event, detail, at FROM audit_log ORDER BY tenant_id, id"),
    ("decision", ("SELECT tenant_id, id, batch_id, verdict, reviewer, batch_version, candidate_digest,"
                  " decided_at FROM decision ORDER BY tenant_id, id")),
    ("model_event", ("SELECT tenant_id, id, kind, model_id, from_model, generation, actor, at"
                     " FROM model_event ORDER BY tenant_id, id")),
)


def line_hash(prev: str, body: dict[str, Any]) -> str:
    return hashlib.sha256((prev + json.dumps(body, sort_keys=True, separators=(",", ":"))).encode()).hexdigest()


def chain(rows: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    prev = GENESIS
    for body in rows:
        prev = line_hash(prev, body)
        yield {"body": body, "hash": prev}


def verify(lines: Iterable[str]) -> tuple[bool, int, str]:
    """Return (ok, number of lines checked, head hash or the reason)."""
    prev, n = GENESIS, 0
    for n, raw in enumerate(lines, 1):
        try:
            d = json.loads(raw)
            body, h = d["body"], d["hash"]
        except (ValueError, KeyError, TypeError):
            return False, n, f"line {n} is not a chain line"
        if line_hash(prev, body) != h:
            return False, n, f"hash mismatch at line {n}"
        prev = h
    return True, n, prev
