"""Pure change generators. They return {id: {field: value}} and never touch truth labels.

The same `cohort_remap` serves a legitimate reorganization (applied to truth) and a
corruption (applied to observed rows). Both draw from one distribution, so only the
separate plan record tells them apart (SIM-02, matched pairs).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

Rows = dict[str, dict[str, Any]]
Effect = dict[str, dict[str, Any]]


def cohort_size(rng: np.random.Generator, n: int) -> int:
    return int(min(max(5, n * float(rng.lognormal(math.log(0.03), 0.8))), n * 0.25))


def _active(rows: Rows) -> list[str]:
    return sorted(i for i, r in rows.items() if r["status"] == "active")


def cohort_remap(rows: Rows, rng: np.random.Generator, k: int, depts: list[str],
                 managers: dict[str, list[str]]) -> Effect:
    """Move k staff of one department to another department and one new manager.

    `managers[dept]` lists valid managers there. The result is valid-looking and wrong or right
    depending only on cause.
    """
    src = sorted({r["department"] for r in rows.values() if r["department"]})
    pool = [d for d in src if sum(1 for r in rows.values() if r["department"] == d
                                  and r["status"] == "active") >= 3]
    if not pool or len(depts) < 2:
        return {}
    a = str(rng.choice(pool))
    ids = [i for i in _active(rows) if rows[i]["department"] == a and rows[i]["manager_id"]]
    rng.shuffle(ids)
    ids = ids[:max(1, min(k, len(ids)))]
    b = str(rng.choice([d for d in depts if d != a and managers.get(d)] or [a]))
    mgrs = managers.get(b) or []
    if b == a or not mgrs:
        return {}
    m = str(rng.choice(mgrs))
    return {i: {"department": b, "manager_id": m} for i in sorted(ids) if i != m}


def wrong_titles(rows: Rows, rng: np.random.Generator, k: int) -> Effect:
    titles = sorted({r["title"] for r in rows.values() if r["title"]})
    ids = _active(rows)
    rng.shuffle(ids)
    out: Effect = {}
    for i in ids[:k]:
        other = [t for t in titles if t != rows[i]["title"]]
        if other:
            out[i] = {"title": str(rng.choice(other))}
    return out


def privilege_flip(rows: Rows, rng: np.random.Generator, k: int) -> Effect:
    ids = [i for i in _active(rows) if not rows[i]["privileged"]]
    rng.shuffle(ids)
    return {i: {"privileged": True} for i in sorted(ids[:k])}


def mass_status(rows: Rows, rng: np.random.Generator, k: int) -> Effect:
    ids = _active(rows)
    rng.shuffle(ids)
    return {i: {"status": "terminated"} for i in sorted(ids[:k])}


def graph_break(rows: Rows, rng: np.random.Generator, k: int) -> Effect:
    ids = [i for i in _active(rows) if rows[i]["manager_id"]]
    rng.shuffle(ids)
    ids = ids[:max(2, k)]
    kind = str(rng.choice(["orphan", "self", "cycle"]))
    if kind == "orphan":
        return {i: {"manager_id": f"GHOST-{n}"} for n, i in enumerate(sorted(ids))}
    if kind == "self":
        return {i: {"manager_id": i} for i in sorted(ids)}
    pairs = zip(ids[0::2], ids[1::2], strict=False)
    return {x: {"manager_id": y} for a, b in pairs for x, y in ((a, b), (b, a))}


def mapping_change(rows: Rows, rng: np.random.Generator, k: int) -> Effect:
    """Schema or mapping drift inside the fixed schema: a valid remap of one title, or a mass null."""
    ids = _active(rows)
    if rng.random() < 0.5:
        titles = sorted({rows[i]["title"] for i in ids if rows[i]["title"]})
        t = str(rng.choice(titles))
        new = f"{t}-v2"
        return {i: {"title": new} for i in ids if rows[i]["title"] == t}
    rng.shuffle(ids)
    return {i: {"department": None} for i in sorted(ids[:k])}
