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
    out["passed"], out["reasons"] = not reasons, reasons
    return out


def report_bytes(report: dict[str, Any]) -> bytes:
    return json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
