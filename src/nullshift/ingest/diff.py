"""Canonical diff against the pinned base (ING-03). Polars does the comparison.

Absent, null, deleted and inactive stay separate:
- `added`: id only in the candidate.
- `removed`: id only in the base. For a snapshot this means "absent from a complete snapshot".
  It is evidence for review. It never deletes anything by itself.
- `deleted`: an explicit tombstone in a delta (set by the caller, see seal).
- `changed`: per-field old and new values. A null is a value. `status_moves` lists status changes.
"""
from __future__ import annotations

from typing import Any

import polars as pl

from .canon import ALL_FIELDS, dumps

SCHEMA = {"id": pl.String, "status": pl.String, "manager_id": pl.String, "department": pl.String,
          "title": pl.String, "privileged": pl.Boolean, "location": pl.String,
          "tenure_days": pl.String, "custom": pl.String}


def _cell(r: dict[str, Any], f: str) -> Any:
    v = r.get(f)  # an optional field that is absent (old batch) reads as null
    if f == "custom":
        return dumps(v).decode() if v else None  # absent and empty map are the same
    return v if isinstance(v, (str, bool, type(None))) else str(v)


def frame(rows: dict[str, dict[str, Any]]) -> pl.DataFrame:
    data = {f: [_cell(rows[i], f) for i in sorted(rows)] for f in ALL_FIELDS}
    return pl.DataFrame(data, schema=SCHEMA)


def diff(base: dict[str, dict[str, Any]], cand: dict[str, dict[str, Any]],
         tombstones: set[str] | None = None) -> dict[str, Any]:
    b, c = frame(base), frame(cand)
    j = b.join(c, on="id", how="full", suffix="_new", coalesce=False)
    both = j.filter(pl.col("id").is_not_null() & pl.col("id_new").is_not_null())
    added = sorted(j.filter(pl.col("id").is_null())["id_new"].to_list())
    gone = sorted(j.filter(pl.col("id_new").is_null())["id"].to_list())
    deleted = sorted(tombstones or set())
    removed = [i for i in gone if i not in set(deleted)]
    changed: dict[str, dict[str, list[Any]]] = {}
    for f in ALL_FIELDS[1:]:
        for row in both.filter(pl.col(f).ne_missing(pl.col(f + "_new"))).select(
                ["id", f, f + "_new"]).iter_rows():
            changed.setdefault(row[0], {})[f] = [row[1], row[2]]
    status_moves = sorted(
        ([i, ch["status"][0], ch["status"][1]] for i, ch in changed.items() if "status" in ch))
    return {
        "added": added, "removed": removed, "deleted": deleted,
        "changed": {i: changed[i] for i in sorted(changed)},
        "status_moves": status_moves,
        "counts": {"base": len(base), "candidate": len(cand), "added": len(added),
                   "removed": len(removed), "deleted": len(deleted), "changed": len(changed)},
    }
