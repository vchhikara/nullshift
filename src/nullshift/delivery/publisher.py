"""Outbox publisher (GOV-03, GOV-04, GOV-08). One lease per domain, head of line per domain,
bounded work per run, round-robin across tenants.

Order of one release: lease -> verify sealed bytes -> claim (approved -> publishing) ->
ATTEMPTED committed -> send exactly the verified bytes -> record the outcome.
Only a request that provably never left the host is retried. Anything else is UNCERTAIN and the
reconciler decides with a readback. The publisher never reads a batch row.
"""
from __future__ import annotations

import hashlib
import json
import random
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid5

import psycopg

from nullshift.artifacts import ArtifactStore
from nullshift.control.release import tenant_tx
from nullshift.delivery.heartbeat import Heartbeat
from nullshift.ingest.verify import TamperDetected, verify_sealed

from .target import Ambiguous, IgaClient, NotSent

NS = UUID("6f1c2d3e-0000-4000-8000-4e756c6c5368")  # fixed namespace for operation IDs


def op_id(tenant: UUID, domain: UUID, target: str, release_generation: int, action: str = "release") -> UUID:
    """Deterministic, so a restarted worker reuses the same operation ID. The domain is part of it:
    generations count per domain, so two domains of one tenant can share a target and a generation."""
    return uuid5(NS, f"{tenant}|{domain}|{target}|{release_generation}|{action}")


@dataclass
class Report:
    confirmed: int = 0
    uncertain: int = 0
    not_sent: int = 0
    locked: int = 0
    refused: list[str] = field(default_factory=list)
    tamper: list[str] = field(default_factory=list)
    skipped: int = 0


class Publisher:
    def __init__(self, connect: Callable[[], psycopg.Connection[Any]], store: ArtifactStore,
                 target: IgaClient, name: str, holder: str, *, lease_ttl: int = 30,
                 max_attempts: int = 3, backoff: float = 0.05, budget: int = 10,
                 sleep: Callable[[float], None] = time.sleep,
                 rng: random.Random | None = None) -> None:
        self.connect, self.store, self.target = connect, store, target
        self.name, self.holder, self.lease_ttl = name, holder, lease_ttl
        self.max_attempts, self.backoff, self.budget = max_attempts, backoff, budget
        self.sleep, self.rng = sleep, rng or random.Random()
        self._turn = 0

    def _work(self, conn: psycopg.Connection[Any], tenant: UUID) -> list[tuple[UUID, UUID, int]]:
        """Head of line per domain: the oldest release that has not been sent."""
        with tenant_tx(conn, tenant) as cur:
            cur.execute(
                "SELECT DISTINCT ON (o.domain_id) o.domain_id, o.batch_id, o.release_generation"
                " FROM outbox o LEFT JOIN operation x ON x.batch_id = o.batch_id"
                " WHERE o.status = 'pending' OR x.state IN ('NOT_SENT', 'ATTEMPTED')"
                " ORDER BY o.domain_id, o.release_generation")
            return [(r["domain_id"], r["batch_id"], r["release_generation"])
                    for r in cur.fetchall()]

    def run_once(self, tenants: list[UUID]) -> Report:
        rep = Report()
        with self.connect() as conn:
            queues = {t: deque(self._work(conn, t)) for t in tenants}
            done = 0
            k = self._turn % max(len(tenants), 1)  # rotate the start so no tenant starves
            order = tenants[k:] + tenants[:k]
            while done < self.budget and any(queues.values()):
                for t in order:  # tenant fairness: one item per tenant per round
                    if queues[t] and done < self.budget:
                        done += 1
                        self._one(conn, t, *queues[t].popleft(), rep)
            rep.skipped = sum(len(q) for q in queues.values())
            self._turn += done
        return rep

    def _fn(self, conn: psycopg.Connection[Any], tenant: UUID, sql: str, *args: Any) -> Any:
        with tenant_tx(conn, tenant) as cur:
            cur.execute(sql, args)
            row = cur.fetchone()
            return None if row is None else next(iter(row.values()))

    def _one(self, conn: psycopg.Connection[Any], tenant: UUID, domain: UUID, batch: UUID,
             gen: int, rep: Report) -> None:
        fence = self._fn(conn, tenant, "SELECT ns_acquire_lease(%s, %s, %s)", domain,
                         self.holder, self.lease_ttl)
        if fence is None:
            rep.locked += 1
            return
        try:
            with Heartbeat(self.connect, tenant, domain, fence, self.lease_ttl):
                self._release(conn, tenant, domain, batch, gen, fence, rep)
        except TamperDetected as e:
            rep.tamper.append(str(e))
            self._fn(conn, tenant, "SELECT ns_audit('tamper_detected', %s::jsonb)",
                     json.dumps({"batch": str(batch), "reason": str(e)}))
        except psycopg.errors.RaiseException as e:  # refused by the database (fence, expiry...)
            rep.refused.append(str(e).splitlines()[0])
        finally:
            try:
                self._fn(conn, tenant, "SELECT ns_drop_lease(%s, %s)", domain, fence)
            except psycopg.Error:
                conn.rollback()

    def _release(self, conn: psycopg.Connection[Any], tenant: UUID, domain: UUID, batch: UUID,
                 gen: int, fence: int, rep: Report) -> None:
        body = verify_sealed(conn, self.store, tenant, batch, fence=fence)
        oid = op_id(tenant, domain, self.name, gen)
        info = self._fn(conn, tenant, "SELECT ns_claim_release(%s, %s, %s)", batch, oid, fence)
        oid = UUID(str(info["op"]))  # an operation made under an older formula keeps its stored ID
        if info["state"] != "NOT_SENT":  # UNCERTAIN, CONFIRMED...: never send again
            rep.uncertain += info["state"] == "UNCERTAIN"
            return
        if hashlib.sha256(body).hexdigest() != info["payload_digest"]:
            raise TamperDetected("verified bytes differ from the sealed payload digest")
        for attempt in range(self.max_attempts):
            self._fn(conn, tenant, "SELECT ns_op_attempt(%s, %s)", oid, fence)  # committed
            try:
                ack = self.target.send(oid, domain, gen, body)
            except NotSent:
                self._fn(conn, tenant, "SELECT ns_op_finish(%s, %s, 'NOT_SENT', NULL)", oid, fence)
                rep.not_sent += 1
                self.sleep(self.backoff * (2 ** attempt) * (0.5 + self.rng.random()))
                continue
            except Ambiguous:
                self._fn(conn, tenant, "SELECT ns_op_finish(%s, %s, 'UNCERTAIN', NULL)", oid, fence)
                rep.uncertain += 1
                return
            if self.target.ack_proves_effect(ack, oid, domain, gen, info["payload_digest"]):
                self._fn(conn, tenant, "SELECT ns_op_finish(%s, %s, 'CONFIRMED', %s::jsonb)",
                         oid, fence, json.dumps(ack.body))
                rep.confirmed += 1
            else:  # 202, 5xx, 4xx, bad receipt: not proof. Readback decides.
                self._fn(conn, tenant, "SELECT ns_op_finish(%s, %s, 'UNCERTAIN', NULL)", oid, fence)
                rep.uncertain += 1
            return
