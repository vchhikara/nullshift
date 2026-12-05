"""Run the shadow comparison and record the gate result (OPSML-03).

Both models score the same days. The report is stored write-once and its digest goes to the
registry. A failed comparison records `shadow_failed`. Promotion stays a separate human step."""
from __future__ import annotations

from typing import Any
from uuid import UUID

import psycopg

from nullshift.artifacts import ArtifactStore
from nullshift.training import registry
from nullshift.training.shadow import Day, compare, report_bytes


def run_gate(conn: psycopg.Connection[Any], tenant: UUID, store: ArtifactStore, challenger: UUID,
             days: list[Day], budget: float = 0.01) -> dict[str, Any]:
    champion_id, _gen = registry.champion(conn, tenant, registry.model_domain(conn, tenant, challenger))
    report = compare(registry.load_model(conn, tenant, store, champion_id),
                     registry.load_model(conn, tenant, store, challenger), days, budget)
    report |= {"champion_id": str(champion_id), "challenger_id": str(challenger)}
    registry.record_gate(conn, tenant, store, challenger, bool(report["passed"]), report_bytes(report))
    return report
