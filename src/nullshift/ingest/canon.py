"""Deterministic serialization (ADR-0010). Same input, same bytes, on every run."""
from __future__ import annotations

import json
from typing import Any

FIELDS = ("id", "status", "manager_id", "department", "title", "privileged")
NULLABLE = ("manager_id", "department", "title")
# F11: optional fields (synthetic, no real HR feed was tested). A row may omit them, so old payloads
# and old stored batches still load. `custom` is a map of string to string.
EXTRA = ("location", "tenure_days", "custom")
ALL_FIELDS = FIELDS + EXTRA


def extra_ok(r: dict[str, Any]) -> bool:
    """Types of the optional fields. Absent is allowed. A wrong type is not."""
    loc, ten, cus = r.get("location"), r.get("tenure_days"), r.get("custom", {})
    return ((loc is None or isinstance(loc, str))
            and (ten is None or (isinstance(ten, int) and not isinstance(ten, bool) and ten >= 0))
            and isinstance(cus, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in cus.items()))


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
