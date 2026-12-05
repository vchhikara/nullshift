"""Read-only impact evaluator (ML-07, ML-08). It reads two row sets and a policy. It never calls a
target. Severity (the anomaly score) and impact (this report) stay separate."""
from __future__ import annotations

from typing import Any

from nullshift.impact.catalog import CATALOG
from nullshift.twin.policy import POLICY_VERSION, parse, privileged

Rows = dict[str, dict[str, Any]]


def _role(r: dict[str, Any] | None) -> str | None:
    p = parse(r["title"]) if r and r["status"] == "active" else None
    return f"{p[0]}-L{p[1]}" if p else None


def _priv(r: dict[str, Any] | None) -> bool:
    return bool(r and r["status"] == "active" and r["privileged"])


def evaluate(base: Rows, cand: Rows, policy_version: str = POLICY_VERSION) -> dict[str, Any]:
    """Exact base and exact candidate in, predicted effect set out. A different policy version
    gives `status: stale` and no prediction (re-evaluate with the current policy)."""
    if policy_version != POLICY_VERSION:
        return {"status": "stale", "policy_version": POLICY_VERSION, "asked": policy_version}
    effects = ([(i, "create") for i in sorted(set(cand) - set(base))]
               + [(i, "update") for i in sorted(set(cand) & set(base)) if cand[i] != base[i]]
               + [(i, "delete") for i in sorted(set(base) - set(cand))])
    ids = sorted(set(base) | set(cand))
    grants = [i for i in ids if _priv(cand.get(i)) and not _priv(base.get(i))]
    removals = [i for i in ids if _priv(base.get(i)) and not _priv(cand.get(i))]
    role_moves = [i for i in ids if _role(base.get(i)) != _role(cand.get(i))]
    unknown = [i for i, r in cand.items() if r["status"] == "active" and parse(r["title"]) is None]
    flag_vs_policy = [i for i, r in cand.items() if r["status"] == "active" and (p := parse(r["title"]))
                      and r["privileged"] != privileged(*p)]
    tier3, sod = [], []
    for i in ids:  # F15: a new tier-3 entitlement, or a forbidden pair that the base did not have
        b, c = CATALOG.entitlements(base.get(i)), CATALOG.entitlements(cand.get(i))
        if CATALOG.tier3(c) - CATALOG.tier3(b):
            tier3.append(i)
        sod += [{"id": i, "pair": [x, y]} for x, y in CATALOG.sod if {x, y} <= c and not {x, y} <= b]
    return {"status": "ok", "policy_version": POLICY_VERSION, "effects": effects,
            "catalog": {"version": CATALOG.version, "digest": CATALOG.digest, "synthetic": True},
            "tier3_grants": tier3, "sod_violations": sod,
            "privileged_grants": grants, "privileged_removals": removals,
            "role_changes": role_moves, "unknown_policy_coverage": unknown,
            "flag_disagrees_with_policy": flag_vs_policy}
