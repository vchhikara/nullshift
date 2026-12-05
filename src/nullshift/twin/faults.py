"""Pure change generators. They return {id: {field: value}} and never touch truth labels.

Each matched pair shares one function that returns the full field change set, so a legitimate
change (applied to truth) and a corruption (applied to observed rows) have the same shape.
Only the separate plan record tells them apart (SIM-02). Titles and the privileged flag always
follow the role policy, so no row breaks a consistency rule because of its cause.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np

from .policy import grade, parse, privileged

Rows = dict[str, dict[str, Any]]
Effect = dict[str, dict[str, Any]]
Titler = Callable[[str, int], str]


def cohort_size(rng: np.random.Generator, n: int) -> int:
    return int(min(max(5, n * float(rng.lognormal(math.log(0.03), 0.8))), n * 0.25))


def active(rows: Rows) -> list[str]:
    return sorted(i for i, r in rows.items() if r["status"] == "active")


def _pick(rows: Rows, rng: np.random.Generator, ids: list[str], k: int) -> list[str]:
    ids = list(ids)
    rng.shuffle(ids)
    return sorted(ids[:k])


def cohort_remap(rows: Rows, rng: np.random.Generator, k: int, managers: dict[str, list[str]],
                 dept_family: dict[str, str], titler: Titler) -> Effect:
    """Move k staff (grade 3 or lower, never a head) of one department to another department."""
    pool = sorted({r["department"] for r in rows.values() if r["department"] in managers
                   and r["status"] == "active"})
    if len(pool) < 2:
        return {}
    a = str(rng.choice(pool))
    staff = [i for i in active(rows) if rows[i]["department"] == a and rows[i]["manager_id"]
             and 0 < grade(rows[i]) <= 3]
    ids = _pick(rows, rng, staff, k)
    if not ids:
        return {}
    top = max(grade(rows[i]) for i in ids)
    b = str(rng.choice([d for d in pool if d != a]))
    mgrs = [m for m in managers[b] if m in rows and grade(rows[m]) > top and m not in ids]
    if not mgrs:
        return {}
    m = str(rng.choice(mgrs))
    fam = dept_family[b]
    return {i: {"department": b, "manager_id": m, "title": titler(fam, grade(rows[i])),
                "privileged": privileged(fam, grade(rows[i])),
                "custom": {"cost_center": f"CC{b}"}} for i in ids}  # F11: the source rewrites the cost center too


def regrade(rows: Rows, rng: np.random.Generator, ids: list[str],
            managers: dict[str, list[str]], titler: Titler) -> Effect:
    """A promotion for each id: new title, flag from the policy, new manager only if needed."""
    out: Effect = {}
    for i in ids:
        p = parse(rows[i]["title"])
        if not p or p[1] >= 4:
            continue
        fam, g = p[0], p[1] + 1
        eff: dict[str, Any] = {"title": titler(fam, g), "privileged": privileged(fam, g)}
        m = rows[i]["manager_id"]
        if m is None or grade(rows.get(m)) <= g:
            cands = [x for x in managers.get(rows[i]["department"] or "", [])
                     if x in rows and grade(rows[x]) > g and x != i]
            if cands:
                eff["manager_id"] = str(rng.choice(cands))
        out[i] = eff
    return out


def wrong_designation(rows: Rows, rng: np.random.Generator, k: int,
                      managers: dict[str, list[str]], titler: Titler) -> Effect:
    ids = [i for i in active(rows) if 0 < grade(rows[i]) < 4]
    return regrade(rows, rng, _pick(rows, rng, ids, k), managers, titler)


def privilege_flip(rows: Rows, rng: np.random.Generator, k: int,
                   managers: dict[str, list[str]], titler: Titler) -> Effect:
    """A promotion that crosses the privilege line. The row still follows the role policy."""
    ids = []
    for i in active(rows):
        p = parse(rows[i]["title"])
        if p and p[1] < 4 and not rows[i]["privileged"] and privileged(p[0], p[1] + 1):
            ids.append(i)
    return regrade(rows, rng, _pick(rows, rng, ids, k), managers, titler)


def mass_status(rows: Rows, rng: np.random.Generator, k: int) -> Effect:
    ids = [i for i in active(rows) if grade(rows[i]) < 5]
    return {i: {"status": "terminated", "manager_id": None} for i in _pick(rows, rng, ids, k)}


def graph_break(rows: Rows, rng: np.random.Generator, k: int) -> Effect:
    ids = _pick(rows, rng, [i for i in active(rows) if rows[i]["manager_id"]], max(2, k))
    kind = str(rng.choice(["orphan", "self", "cycle"]))
    if kind == "orphan":
        return {i: {"manager_id": f"GHOST-{n}"} for n, i in enumerate(ids)}
    if kind == "self":
        return {i: {"manager_id": i} for i in ids}
    return {x: {"manager_id": y} for a, b in zip(ids[0::2], ids[1::2], strict=False)
            for x, y in ((a, b), (b, a))}


def rename_target(rows: Rows, rng: np.random.Generator) -> tuple[str, int] | None:
    plain = sorted({p for i in active(rows) if (p := parse(rows[i]["title"]))
                    and rows[i]["title"] == f"{p[0]} L{p[1]}"})
    if not plain:
        return None
    return plain[int(rng.integers(len(plain)))]


def rename(rows: Rows, fam: str, g: int, day: int) -> Effect:
    """Title mapping change for one designation. Same scheme for a revision and for drift."""
    return {i: {"title": f"{fam} L{g}-rev{day}"} for i in active(rows)
            if rows[i]["title"] == f"{fam} L{g}"}
