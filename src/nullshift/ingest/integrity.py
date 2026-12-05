"""Deterministic integrity rules (ING-05, GOV-06). No score is involved.

Rules are data. The `rules_version` string goes into every manifest.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import polars as pl

from .canon import ALL_FIELDS, FIELDS, extra_ok

STATUSES = ("active", "inactive", "terminated")


@dataclass(frozen=True)
class Rules:
    version: str = "rules-1"
    dangling_manager: str = "block"  # "block" or "warn"
    cycle: str = "block"
    self_manager: str = "block"
    terminated_manager_with_active_reports: str = "warn"


def check(rows: dict[str, dict[str, Any]], rules: Rules | None = None) -> list[dict[str, Any]]:
    """Return violations sorted by (code, id). `blocking` marks what approve must refuse."""
    rules = rules or Rules()
    out: list[dict[str, Any]] = []

    def add(code: str, ident: str, level: str) -> None:
        out.append({"code": code, "id": ident, "blocking": level == "block"})

    for i, r in rows.items():
        if r["status"] not in STATUSES:
            add("bad_status", i, "block")
        for f in ("manager_id", "department", "title"):
            if r[f] is not None and not isinstance(r[f], str):
                add(f"bad_type_{f}", i, "block")
        if not isinstance(r["privileged"], bool):
            add("bad_type_privileged", i, "block")
        if not set(FIELDS) <= set(r) <= set(ALL_FIELDS):
            add("unknown_field", i, "block")
        elif not extra_ok(r):
            add("bad_type_extra", i, "block")

    df = pl.DataFrame(
        {"id": list(rows), "manager_id": [r["manager_id"] if isinstance(r["manager_id"], str)
                                          else None for r in rows.values()],
         "status": [str(r["status"]) for r in rows.values()]},
        schema={"id": pl.String, "manager_id": pl.String, "status": pl.String})
    ids = df["id"]
    with_mgr = df.filter(pl.col("manager_id").is_not_null())
    for i in with_mgr.filter(pl.col("manager_id") == pl.col("id"))["id"]:
        add("self_manager", i, rules.self_manager)
    for i in with_mgr.filter(~pl.col("manager_id").is_in(ids.implode()) &
                             (pl.col("manager_id") != pl.col("id")))["id"]:
        add("dangling_manager", i, rules.dangling_manager)
    inactive = df.filter(pl.col("status") == "terminated").select(pl.col("id").alias("manager_id"))
    for i in (with_mgr.filter(pl.col("status") == "active").join(inactive, on="manager_id")["id"]):
        add("terminated_manager_with_active_reports", i,
            rules.terminated_manager_with_active_reports)

    mgr = dict(zip(with_mgr["id"], with_mgr["manager_id"], strict=True))
    state: dict[str, int] = {}  # 0 = on the current path, 1 = done
    for start in sorted(mgr):
        path: list[str] = []
        node: str | None = start
        while node is not None and node in mgr and node not in state:
            state[node] = 0
            path.append(node)
            node = mgr[node]
        if node is not None and state.get(node) == 0 and node in path and node != mgr.get(node):
            cycle = path[path.index(node):]
            add("manager_cycle", min(cycle), rules.cycle)
        for n in path:
            state[n] = 1
    return sorted(out, key=lambda v: (v["code"], v["id"]))
