"""Per-family model selection report. It reads the output of `shadow.compare` and states, for each fault
family, which model held more fault days. It is advice. It never promotes: a promotion still needs the
`model_approver` role and `auth.models.promote`, and a batch still needs its reviewer and approver.
Only `model_approver` may write or read the report. Each report is one `selection_report` audit event.
Fault labels are used here and never train the detector."""
from __future__ import annotations

import json
from typing import Any

import psycopg

from nullshift.auth.models import _need
from nullshift.auth.tokens import Principal
from nullshift.control.release import tenant_tx
from nullshift.training.shadow import Day

SOURCES = ("synthetic", "live")  # where the fault labels came from: the twin, or verified_fault labels


def build(report: dict[str, Any], days: list[Day], source: str) -> dict[str, Any]:
    if source not in SOURCES:
        raise ValueError(f"source must be one of {SOURCES}")
    total: dict[str, int] = {}
    for d in days:
        if d.fault and d.family:
            total[d.family] = total.get(d.family, 0) + 1
    fams = {f: {"fault_days": total.get(f, 0), "champion_held": v["champion"], "challenger_held": v["challenger"],
                "choice": "challenger" if v["challenger"] > v["champion"] else "champion"}  # a tie keeps the champion
            for f, v in report.get("families", {}).items()}
    return {"evidence_source": source, "budget": report["budget"],
            "normal_days": report["champion"]["normal_days"], "fault_days": report["champion"]["fault_days"],
            "families": fams, "gate_passed": report["passed"], "gate_reasons": report["reasons"],
            "note": "advice only: a promotion still needs the model_approver, and each batch its reviewer and approver"}


def record(conn: psycopg.Connection[Any], p: Principal, sel: dict[str, Any]) -> None:
    _need(p, "model_approver")
    with tenant_tx(conn, p.tenant) as cur:
        cur.execute("INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s, %s, %s, %s)",
                    (p.tenant, p.subject, "selection_report", json.dumps({**sel, "by": p.name})))


def latest(conn: psycopg.Connection[Any], p: Principal) -> dict[str, Any] | None:
    _need(p, "model_approver")
    with tenant_tx(conn, p.tenant) as cur:
        cur.execute("SELECT ns_selection_report_latest() AS r")
        return cur.fetchone()["r"]  # type: ignore[index,no-any-return]
