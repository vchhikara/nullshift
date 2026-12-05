"""E3: when to propose a new model. Two triggers, one action.

- Schedule: the newest model of the domain is at least `every` old.
- Drift: one of the last `window` assessments of the domain has `evidence["drift"]["alert"]`
  (ADR-0015) and the newest model is at least `min_interval` old.

The action is the isolated training run (`runner.launch`). It registers a candidate and nothing
else: the training login cannot move the pointer. Promotion still needs the gate and a person with
the `model_approver` role. A run that finds no new eligible days is reported and changes nothing.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import psycopg

from nullshift.control.release import tenant_tx
from nullshift.training import registry, runner

WINDOW = 5


def reason(conn: psycopg.Connection[Any], tenant: UUID, domain: UUID, every: timedelta,
           min_interval: timedelta, window: int = WINDOW, now: datetime | None = None) -> str | None:
    """`schedule`, `drift` or None. Needs the assessment login (it reads assessments)."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT max(created_at) AS at FROM model_artifact WHERE domain_id = %s", (domain,))
        last = cur.fetchone()["at"]  # type: ignore[index]
        cur.execute("SELECT coalesce((a.evidence #>> '{drift,alert}')::boolean, false) AS alert"
                    " FROM assessment a JOIN batch b ON b.id = a.batch_id WHERE b.domain_id = %s"
                    " ORDER BY a.id DESC LIMIT %s", (domain, window))
        alerts = [r["alert"] for r in cur.fetchall()]
    if last is None:
        return None  # no model yet: the first-model command is the start, not this trigger
    age = (now or datetime.now(UTC)) - last
    if age >= every:
        return "schedule"
    return "drift" if any(alerts) and age >= min_interval else None


def propose(conn: psycopg.Connection[Any], tenant: UUID, domain: UUID, spec: dict[str, Any],
            every: timedelta, min_interval: timedelta, mem_bytes: int = 8 * 2**30,
            timeout: float = 600, now: datetime | None = None) -> dict[str, Any]:
    """Start one training run when a trigger fires. `spec` is the runner spec without tenant,
    domain and anchor (the anchor defaults to the champion's artifact)."""
    why = reason(conn, tenant, domain, every, min_interval, now=now)
    if why is None:
        return {"started": False}
    spec = {**spec, "tenant": str(tenant), "domain": str(domain)}
    if "anchor_digest" not in spec:
        champ, _ = registry.champion(conn, tenant, domain)
        with tenant_tx(conn, tenant) as cur:
            cur.execute("SELECT digest FROM model_artifact WHERE id = %s", (champ,))
            spec["anchor_digest"] = cur.fetchone()["digest"]  # type: ignore[index]
    try:
        return {"started": True, "reason": why, **runner.launch(spec, mem_bytes, timeout)}
    except RuntimeError as e:
        if "no new eligible days" in str(e):
            return {"started": False, "reason": why, "skipped": "no new eligible days"}
        raise
