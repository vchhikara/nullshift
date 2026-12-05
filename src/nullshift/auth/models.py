"""Authorized model and label actions (OPSML-02, OPSML-03). Model approval is not batch approval:
the `model_approver` role cannot approve a batch, and the `approver` role cannot promote a model.
Tenant, name and roles come from a verified token only. The database checks the rest."""
from __future__ import annotations

from typing import Any
from uuid import UUID

import psycopg

from nullshift.control.release import tenant_tx

from .release import Forbidden, _scope
from .tokens import Principal


def _need(p: Principal, role: str) -> None:
    if role not in p.roles:
        raise Forbidden(f"role {role} is required")


def bootstrap(conn: psycopg.Connection[Any], p: Principal, model: UUID) -> int:
    _need(p, "model_approver")
    with tenant_tx(conn, p.tenant) as cur:
        cur.execute("SELECT ns_model_bootstrap(%s, %s) AS g", (model, p.name))
        return int(cur.fetchone()["g"])  # type: ignore[index]


def promote(conn: psycopg.Connection[Any], p: Principal, model: UUID, expected_gen: int) -> int:
    _need(p, "model_approver")
    with tenant_tx(conn, p.tenant) as cur:
        cur.execute("SELECT ns_model_promote(%s, %s, %s) AS g", (model, expected_gen, p.name))
        return int(cur.fetchone()["g"])  # type: ignore[index]


def rollback(conn: psycopg.Connection[Any], p: Principal, model: UUID, expected_gen: int) -> int:
    _need(p, "model_approver")
    with tenant_tx(conn, p.tenant) as cur:
        cur.execute("SELECT ns_model_rollback(%s, %s, %s) AS g", (model, expected_gen, p.name))
        return int(cur.fetchone()["g"])  # type: ignore[index]


def freeze(conn: psycopg.Connection[Any], p: Principal, on: bool, domain: UUID | None = None) -> None:
    _need(p, "model_approver")
    with tenant_tx(conn, p.tenant) as cur:
        cur.execute("SELECT ns_model_freeze(%s, %s, %s)", (on, p.name, domain))


def label(conn: psycopg.Connection[Any], p: Principal, batch: UUID, status: str,
          method: str = "human_check", family: str | None = None) -> int:
    """A person records an independent correctness label. Domain scope applies. `family` names the
    fault family of a verified_fault label (the database refuses it on any other status)."""
    with tenant_tx(conn, p.tenant) as cur:
        _scope(p, cur, batch, "verifier" in p.roles)
        cur.execute("SELECT ns_label_add(%s, %s, %s, %s, %s, %s) AS id",
                    (batch, status, method, p.name, p.subject, family))
        return int(cur.fetchone()["id"])  # type: ignore[index]
