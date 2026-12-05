"""Shadow comparison and promotion gate (OPSML-03). The challenger scores the same days as the
champion. It may not lose protected severe cases and may not add false holds."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from nullshift.training.artifact import Loaded

MIN_NORMAL_DAYS = 30


@dataclass(frozen=True)
class Day:
    iso: str
    f: dict[str, float]
    fault: bool  # truth label, used only here, never by a detector
    family: str = ""  # fault family (for example "privileged_exposure"), used only here
    severity: str = ""  # for example "severe"
    protected: bool = False  # a case the challenger must keep holding


def compare(champion: Loaded, challenger: Loaded, days: list[Day], budget: float = 0.01) -> dict[str, Any]:
    out: dict[str, Any] = {"budget": budget}
    for name, m in (("champion", champion), ("challenger", challenger)):
        holds = [(d.fault, m.hold(d.iso, d.f, budget)) for d in days]
        out[name] = {"false_holds": sum(h for fault, h in holds if not fault),
                     "normal_days": sum(not fault for fault, _ in holds),
                     "fault_held": sum(h for fault, h in holds if fault),
                     "fault_days": sum(fault for fault, _ in holds)}
    c, n = out["champion"], out["challenger"]
    reasons = []
    if c["normal_days"] < MIN_NORMAL_DAYS:
        reasons.append("too few normal days in the shadow window")
    if n["fault_held"] < c["fault_held"]:
        reasons.append("challenger lost protected severe cases")
    if n["false_holds"] > c["false_holds"]:
        reasons.append("challenger adds false holds")
    # E8: totals can hide a swap (lose one family, gain another). Compare each group and each case.
    held = {name: {d.iso: m.hold(d.iso, d.f, budget) for d in days if d.fault}
            for name, m in (("champion", champion), ("challenger", challenger))}
    for attr, plural in (("family", "families"), ("severity", "severities")):
        groups = {getattr(d, attr) for d in days if d.fault and getattr(d, attr)}
        out[plural] = {g: {name: sum(held[name][d.iso] for d in days if d.fault and getattr(d, attr) == g)
                                for name in held} for g in sorted(groups)}
        for g, v in out[plural].items():
            if v["challenger"] < v["champion"]:
                reasons.append(f"challenger lost {attr} {g}")
    lost = sorted(d.iso for d in days if d.fault and d.protected and held["champion"][d.iso] and not held["challenger"][d.iso])
    out["protected_lost"] = lost
    reasons += [f"challenger lost protected case {iso}" for iso in lost]
    out["passed"], out["reasons"] = not reasons, reasons
    return out


def report_bytes(report: dict[str, Any]) -> bytes:
    return json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
