"""Deterministic serialization (ADR-0010). Same input, same bytes, on every run."""
from __future__ import annotations

import json
from typing import Any

FIELDS = ("id", "status", "manager_id", "department", "title", "privileged")
NULLABLE = ("manager_id", "department", "title")


def dumps(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def ndjson(rows: dict[str, dict[str, Any]]) -> bytes:
    """Full candidate state, one row per line, sorted by external ID."""
    return b"".join(dumps(rows[i]) + b"\n" for i in sorted(rows))


def parse_ndjson(data: bytes) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for line in data.splitlines():
        row = json.loads(line)
        out[row["id"]] = row
    return out
