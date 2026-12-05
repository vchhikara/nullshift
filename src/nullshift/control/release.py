"""Release kernel: approve, reject and supersede a held batch.

Safety rules (ADR-0004):
- Lock order is always domain row first, then batch row.
- Approve needs: state held, matching version, matching digest, and a domain whose approved and
  reconciled generation both equal the batch base generation.
- Decision, state change, domain pointer, outbox row and audit row commit in one transaction.
- No network call and no model call run inside the transaction.

The reviewer name is a plain string here. Callers with a user go through `nullshift.auth.release`,
which takes the name, tenant and role from a verified token.
"""
from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row


class Refused(Exception):
    """The release authority refused the action. State is unchanged."""


@contextmanager
def tenant_tx(conn: psycopg.Connection[Any], tenant: UUID) -> Iterator[psycopg.Cursor[DictRow]]:
    """One transaction with the tenant set for its lifetime only (`set_config(..., true)`)."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT set_config('app.tenant', %s, true)", (str(tenant),))
        yield cur


def _lock(cur: psycopg.Cursor[DictRow], batch_id: UUID) -> tuple[DictRow, DictRow]:
    cur.execute("SELECT domain_id FROM batch WHERE id = %s", (batch_id,))
    row = cur.fetchone()
    if row is None:
        raise Refused("unknown batch")
    cur.execute("SELECT * FROM identity_domain WHERE id = %s FOR UPDATE", (row["domain_id"],))
    domain = cur.fetchone()
    cur.execute("SELECT * FROM batch WHERE id = %s FOR UPDATE", (batch_id,))
    batch = cur.fetchone()
    if domain is None or batch is None:  # row policy hides a batch that is not held
        raise Refused("stale: batch is not held")
    return batch, domain


def _check_held(batch: DictRow, version: int, digest: str) -> None:
    if batch["state"] != "held" or batch["version"] != version:
        raise Refused("stale: batch is not held at that version")
    if batch["candidate_digest"] != digest:
        raise Refused("digest does not match the reviewed payload")


def _decide(cur: psycopg.Cursor[DictRow], batch: DictRow, new_state: str, verdict: str,
            reviewer: str, assessment: int | None = None, subject: str | None = None,
            family: str | None = None) -> None:
    cur.execute(
        "UPDATE batch SET state = %s, version = version + 1 WHERE id = %s AND version = %s",
        (new_state, batch["id"], batch["version"]),
    )
    if cur.rowcount != 1:
        raise Refused("stale: batch changed")
    cur.execute(
        "INSERT INTO decision (tenant_id, batch_id, verdict, reviewer, batch_version,"
        " candidate_digest, assessment_id, reviewer_subject, fault_family)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (batch["tenant_id"], batch["id"], verdict, reviewer, batch["version"],
         batch["candidate_digest"], assessment, subject, family),
    )
    cur.execute(
        "INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s, %s, %s, %s)",
        (batch["tenant_id"], reviewer, verdict,
         json.dumps({"batch": str(batch["id"]), "version": batch["version"]})),
    )


def approve(conn: psycopg.Connection[Any], tenant: UUID, batch_id: UUID, version: int,
            digest: str, reviewer: str, assessment: int, subject: str | None = None) -> int:
    """Authorize the exact payload. Return the new approved generation.

    The decision trigger (migration 0007) checks that the assessment names the champion model at
    commit time, with the model pointer locked.
    """
    try:
        return _approve(conn, tenant, batch_id, version, digest, reviewer, assessment, subject)
    except psycopg.errors.RaiseException as e:
        raise Refused(str(e)) from e


def _approve(conn: psycopg.Connection[Any], tenant: UUID, batch_id: UUID, version: int,
             digest: str, reviewer: str, assessment: int, subject: str | None) -> int:
    with tenant_tx(conn, tenant) as cur:
        batch, domain = _lock(cur, batch_id)
        _check_held(batch, version, digest)
        cur.execute("SELECT manifest_digest, blocking_violations FROM batch_manifest"
                    " WHERE batch_id = %s", (batch_id,))
        manifest = cur.fetchone()
        if manifest is None or manifest["manifest_digest"] != digest:
            raise Refused("no sealed manifest matches this digest")
        if manifest["blocking_violations"] > 0:  # deterministic rule, no score involved (GOV-06)
            raise Refused("batch has blocking integrity violations")
        base = batch["base_generation"]
        if domain["approved_generation"] != base or domain["reconciled_generation"] != base:
            raise Refused("base generation is not the reconciled approved generation")
        cur.execute(
            "UPDATE identity_domain SET approved_generation = %s WHERE id = %s",
            (base + 1, domain["id"]),
        )
        _decide(cur, batch, "approved", "approve", reviewer, assessment, subject)
        cur.execute(
            "INSERT INTO outbox (tenant_id, batch_id, domain_id, candidate_digest,"
            " release_generation) VALUES (%s, %s, %s, %s, %s)",
            (batch["tenant_id"], batch["id"], domain["id"], batch["candidate_digest"], base + 1),
        )
        return int(base + 1)


def reject(conn: psycopg.Connection[Any], tenant: UUID, batch_id: UUID, version: int,
           digest: str, reviewer: str, family: str | None = None) -> None:
    with tenant_tx(conn, tenant) as cur:
        batch, _ = _lock(cur, batch_id)
        _check_held(batch, version, digest)
        _decide(cur, batch, "rejected", "reject", reviewer, family=family)


def supersede(conn: psycopg.Connection[Any], tenant: UUID, batch_id: UUID, version: int,
              digest: str, reviewer: str) -> None:
    with tenant_tx(conn, tenant) as cur:
        batch, _ = _lock(cur, batch_id)
        _check_held(batch, version, digest)
        _decide(cur, batch, "superseded", "supersede", reviewer)
