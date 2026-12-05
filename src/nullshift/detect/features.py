"""Causal per-day features from one ObservedDay and the day before (ML-01, ML-03).

Every feature describes today's change set. No absolute stuck state is scored (decision 2026-12-03).
Only `ObservedDay` fields are read. Truth and scenario modules are never imported here.
"""
from __future__ import annotations

import hashlib
from collections import Counter
from typing import Any

from nullshift.twin.feed import ObservedDay
from nullshift.twin.policy import parse, privileged

NAMES = ("n_chg", "n_add", "n_rem", "n_status", "n_title", "n_dept", "n_mgr", "n_priv",
         "n_fam_mis", "n_pol_viol", "n_orphan", "n_cycle", "n_unseen", "n_cross_mgr", "n_rare_dept", "n_rare_title",
         "conc_dept", "conc_mgr", "conc_title", "n_loc", "n_cust", "n_cc_mis", "n_short_priv", "headcount")
SHORT_TENURE = 90  # days (F11, synthetic)


def digest(ids: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()


def _dept_family(rows: dict[str, dict[str, Any]]) -> dict[str, str]:
    c: dict[str, Counter[str]] = {}
    for r in rows.values():
        p = parse(r["title"])
        if p:
            c.setdefault(r["department"], Counter())[p[0]] += 1
    return {d: k.most_common(1)[0][0] for d, k in c.items()}


def _dept_cc(rows: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Most common cost center per department (F11). Rows without a cost center do not vote."""
    c: dict[str, Counter[str]] = {}
    for r in rows.values():
        cc = (r.get("custom") or {}).get("cost_center")
        if cc and r["department"]:
            c.setdefault(r["department"], Counter())[cc] += 1
    return {d: k.most_common(1)[0][0] for d, k in c.items()}


def _cycles(rows: dict[str, dict[str, Any]]) -> int:
    state: dict[str, int] = {}
    n = 0
    for s in rows:
        path: list[str] = []
        cur: str | None = s
        while cur is not None and cur in rows and state.get(cur) is None:
            state[cur] = 1
            path.append(cur)
            cur = rows[cur]["manager_id"]
        if cur is not None and state.get(cur) == 1 and cur in path:
            n += 1
        for p in path:
            state[p] = 2
    return n


def _conc(vals: list[Any]) -> float:
    return Counter(vals).most_common(1)[0][1] / len(vals) if vals else 0.0


class Extractor:
    """Keeps the previous state and the category values seen so far (causal)."""

    def __init__(self) -> None:
        self.prev: dict[str, dict[str, Any]] = {}
        self.seen: set[tuple[str, Any]] = set()
        self.prev_orphans = 0
        self.prev_cycles = 0
        self.trans: Counter[tuple[str, str, str]] = Counter()  # smoothed category moves

    def step(self, od: ObservedDay) -> dict[str, float]:
        rows, prev = od.rows, self.prev
        fam = _dept_family(rows)
        dcc = _dept_cc(rows)
        f = dict.fromkeys(NAMES, 0.0)
        f["headcount"] = float(len(rows))
        chg_new: list[dict[str, Any]] = []
        for i, new in od.changes.items():
            f["n_chg"] += 1
            old = prev.get(i)
            if new is None:
                f["n_rem"] += 1
                continue
            if old is None:
                f["n_add"] += 1
            else:
                f["n_status"] += old["status"] != new["status"]
                f["n_title"] += old["title"] != new["title"]
                f["n_dept"] += old["department"] != new["department"]
                f["n_mgr"] += old["manager_id"] != new["manager_id"]
                f["n_priv"] += old["privileged"] != new["privileged"]
                f["n_loc"] += old.get("location") != new.get("location")
                f["n_cust"] += old.get("custom") != new.get("custom")
            chg_new.append(new)
            cc = (new.get("custom") or {}).get("cost_center")
            f["n_cc_mis"] += bool(cc and dcc.get(new["department"]) not in (None, cc))
            ten = new.get("tenure_days")
            f["n_short_priv"] += bool(new["privileged"] and not (old and old["privileged"])
                                      and ten is not None and ten < SHORT_TENURE)
            if old is not None:
                for k in ("department", "title"):
                    if old[k] != new[k]:
                        key = (k, old[k], new[k])
                        f["n_rare_dept" if k == "department" else "n_rare_title"] += self.trans[key] < 2
                        if od.split in ("train", "calibration"):  # history is frozen after day 514
                            self.trans[key] += 1
            p = parse(new["title"])
            f["n_fam_mis"] += bool(p and fam.get(new["department"]) not in (None, p[0]))
            f["n_pol_viol"] += bool(p and new["privileged"] != privileged(*p))
            f["n_unseen"] += ((("title", new["title"]) not in self.seen)
                              + (("department", new["department"]) not in self.seen)
                              ) if self.seen else 0
            m = rows.get(new["manager_id"]) if new["manager_id"] else None
            f["n_cross_mgr"] += bool(m and m["department"] != new["department"])
        f["conc_dept"] = _conc([r["department"] for r in chg_new])
        f["conc_mgr"] = _conc([r["manager_id"] for r in chg_new])
        f["conc_title"] = _conc([r["title"] for r in chg_new])
        orph = sum(1 for r in rows.values() if r["manager_id"] and r["manager_id"] not in rows)
        cyc = _cycles(rows)
        f["n_orphan"] = float(max(0, orph - self.prev_orphans))  # delta, not stuck level
        f["n_cycle"] = float(max(0, cyc - self.prev_cycles))
        self.prev_orphans, self.prev_cycles = orph, cyc
        for r in chg_new:
            self.seen.add(("title", r["title"]))
            self.seen.add(("department", r["department"]))
        if not self.seen:  # first day: all categories are the baseline
            for r in rows.values():
                self.seen.add(("title", r["title"]))
                self.seen.add(("department", r["department"]))
        self.prev = rows
        return f
