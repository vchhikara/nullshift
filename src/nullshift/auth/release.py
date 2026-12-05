"""Authorized release actions (GOV-07). Each call needs a verified `Principal`.

Rules, all checked on the server side:
- The token tenant is the only tenant used. A batch of another tenant is invisible.
- The token must list the batch's domain (scope).
- `reviewer` role: record a recommendation, or reject.
- `approver` role: approve. A recommendation to approve from a different subject must exist for
  the same version and digest, and must not be older than `max_age` seconds (stale approval).
- Nobody approves on their own recommendation (self-approval).
- Both calls name an assessment. The database refuses them unless the assessment is for this batch
  version and digest and its model is still the champion (M4 decision, migration 0006).
"""
from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import psycopg

from nullshift.control import release as kernel
from nullshift.control.release import Refused, tenant_tx

from .tokens import Principal


class Forbidden(Refused):
    """The principal may not do this."""


def _scope(p: Principal, cur: Any, batch_id: UUID, role_ok: bool) -> None:
    if not role_ok:
        raise Forbidden("role does not allow this action")
    cur.execute("SELECT domain_id FROM batch WHERE id = %s", (batch_id,))
    row = cur.fetchone()  # row security already limits this to the token tenant
    if row is None or row["domain_id"] not in p.domains:
        raise Forbidden("batch is outside the token scope")


def _current(cur: Any, assessment: int, batch_id: UUID, version: int, digest: str) -> None:
    cur.execute("SELECT ns_assessment_current(%s, %s, %s, %s) AS ok",
                (assessment, batch_id, version, digest))
    if not cur.fetchone()["ok"]:
        raise Forbidden("assessment is stale: it does not match this batch version, digest or model")


def recommend(conn: psycopg.Connection[Any], p: Principal, batch_id: UUID, version: int,
              digest: str, assessment: int, verdict: str = "approve") -> None:
    if verdict not in ("approve", "reject"):
        raise ValueError(verdict)
    with tenant_tx(conn, p.tenant) as cur:
        _scope(p, cur, batch_id, "reviewer" in p.roles)
        _current(cur, assessment, batch_id, version, digest)
        cur.execute("INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s,%s,%s,%s)",
                    (p.tenant, p.subject, "review_recommend", json.dumps(
                        {"batch": str(batch_id), "version": version, "digest": digest,
                         "assessment": assessment, "verdict": verdict, "by": p.name,
                         "by_subject": p.subject})))


def approve(conn: psycopg.Connection[Any], p: Principal, batch_id: UUID, version: int,
            digest: str, assessment: int, max_age: int = 3600) -> int:
    with tenant_tx(conn, p.tenant) as cur:
        _scope(p, cur, batch_id, "approver" in p.roles)
        _current(cur, assessment, batch_id, version, digest)
        cur.execute("SELECT ns_review_ok(%s, %s, %s, %s, %s, %s) AS ok",
                    (assessment, batch_id, version, digest, p.subject, max_age))
        if not cur.fetchone()["ok"]:  # type: ignore[index]
            raise Forbidden("no current recommendation from a different reviewer")
    return kernel.approve(conn, p.tenant, batch_id, version, digest, p.name, assessment, p.subject)


def reject(conn: psycopg.Connection[Any], p: Principal, batch_id: UUID, version: int,
           digest: str, family: str | None = None) -> None:
    with tenant_tx(conn, p.tenant) as cur:
        _scope(p, cur, batch_id, bool(p.roles & {"reviewer", "approver"}))
    kernel.reject(conn, p.tenant, batch_id, version, digest, p.name, family)
