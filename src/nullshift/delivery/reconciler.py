"""Reconciler (GOV-08). Reads back from the target. Only an authenticated readback that matches
the sealed payload digest moves a release to reconciled and advances reconciled_generation."""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import psycopg

from nullshift.control.release import tenant_tx
from nullshift.delivery.heartbeat import Heartbeat

from .target import IgaClient


@dataclass
class RecReport:
    reconciled: int = 0
    pending: int = 0
    manual: int = 0
    unreachable: int = 0
    locked: int = 0
    refused: list[str] = field(default_factory=list)


class Reconciler:
    def __init__(self, connect: Callable[[], psycopg.Connection[Any]], target: IgaClient,
                 holder: str, *, lease_ttl: int = 30, manual_after: int | None = None) -> None:
        self.connect, self.target, self.holder = connect, target, holder
        self.lease_ttl, self.manual_after = lease_ttl, manual_after

    def run_once(self, tenants: list[UUID]) -> RecReport:
        rep = RecReport()
        with self.connect() as conn:
            for t in tenants:
                with tenant_tx(conn, t) as cur:
                    cur.execute(
                        "SELECT DISTINCT ON (x.domain_id) x.id, x.domain_id, x.release_generation,"
                        " x.payload_digest FROM operation x JOIN batch b ON b.id = x.batch_id"
                        " WHERE x.state IN ('ATTEMPTED', 'CONFIRMED', 'UNCERTAIN', 'MANUAL')"
                        " AND b.state IN ('publishing', 'uncertain', 'manual_recovery')"
                        " ORDER BY x.domain_id, x.release_generation")
                    todo = cur.fetchall()
                for r in todo:
                    self._one(conn, t, r, rep)
        return rep

    def _one(self, conn: psycopg.Connection[Any], tenant: UUID, r: dict[str, Any],
             rep: RecReport) -> None:
        def call(sql: str, *a: Any) -> Any:
            with tenant_tx(conn, tenant) as cur:
                cur.execute(sql, a)
                row = cur.fetchone()
                return None if row is None else next(iter(row.values()))

        domain = r["domain_id"]
        fence = call("SELECT ns_acquire_lease(%s, %s, %s)", domain, self.holder, self.lease_ttl)
        if fence is None:
            rep.locked += 1
            return
        try:
            with Heartbeat(self.connect, tenant, domain, fence, self.lease_ttl):
                self._compare(call, domain, fence, r, rep)
        except psycopg.errors.RaiseException as e:
            rep.refused.append(str(e).splitlines()[0])
        finally:
            try:
                call("SELECT ns_drop_lease(%s, %s)", domain, fence)
            except psycopg.Error:
                conn.rollback()

    def _compare(self, call: Callable[..., Any], domain: Any, fence: int, r: dict[str, Any],
                 rep: RecReport) -> None:
        rb = self.target.readback(domain)
        if rb is None:  # unreachable or unauthentic: change nothing
            rep.unreachable += 1
            return
        applied = (rb.state == "complete" and rb.digest == r["payload_digest"]
                   and rb.generation == r["release_generation"])
        out = call("SELECT ns_reconcile(%s, %s, %s, %s::jsonb, %s)", r["id"], fence, applied,
                   json.dumps({"digest": rb.digest, "mac": rb.mac, "state": rb.state,
                               "generation": rb.generation}), self.manual_after)
        if out == "reconciled":
            rep.reconciled += 1
        elif out == "manual_recovery":
            rep.manual += 1
        else:
            rep.pending += 1
