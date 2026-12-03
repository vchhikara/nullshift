"""Delivery test rig: tenant, domain, store, real publisher and reconciler, independent oracle."""
import uuid
from pathlib import Path
from typing import Any

from conftest import World, connect
from hrfix import MockHr, org
from igafix import MockIga
from nullshift.artifacts import FileArtifactStore
from nullshift.control.release import approve
from nullshift.delivery.publisher import Publisher, Report
from nullshift.delivery.reconciler import Reconciler, RecReport
from nullshift.ingest.seal import hold_for_review, seal


class Rig:
    def __init__(self, db: str, world: World, hr: MockHr, iga: MockIga, root: Path,
                 holder: str = "pub-1") -> None:
        self.db, self.world, self.hr, self.iga, self.holder = db, world, hr, iga, holder
        self.tenant = world.tenant()
        self.domain = world.domain(self.tenant)
        self.source = world.source(self.tenant, self.domain)
        self.store = FileArtifactStore(root)

    def held(self, rows: list[dict[str, Any]] | None = None) -> tuple[uuid.UUID, str, int]:
        """Publish rows at the source, seal them and hold the batch. Return batch, digest, version."""
        self.hr.publish(rows or org(8), page_size=3)
        f = self.hr.client().fetch("snapshot")
        with connect("ns_ingestion", self.db) as c:
            s = seal(c, self.store, self.tenant, self.domain, self.source, "hr-1", f)
        with connect("ns_assessment", self.db) as c:
            v = hold_for_review(c, self.tenant, s.batch_id)
        return s.batch_id, s.manifest_digest, v

    def approve(self, batch: uuid.UUID, digest: str, version: int, reviewer: str = "rev") -> int:
        with connect("ns_release", self.db) as c:
            a = self.world.assessment(self.tenant, batch, digest, version)
            return approve(c, self.tenant, batch, version, digest, reviewer, a)

    def publisher(self, holder: str | None = None, store: Any = None, **kw: Any) -> Publisher:
        kw.setdefault("sleep", lambda _s: None)
        return Publisher(lambda: connect("ns_publisher", self.db), store or self.store,
                         self.iga.client("push"), "iga-1", holder or self.holder, **kw)

    def reconciler(self, **kw: Any) -> Reconciler:
        return Reconciler(lambda: connect("ns_reconciler", self.db),
                          self.iga.client("readback"), "rec-1", **kw)

    def deliver(self) -> tuple[Report, RecReport]:
        p = self.publisher().run_once([self.tenant])
        return p, self.reconciler().run_once([self.tenant])

    def release(self, rows: list[dict[str, Any]] | None = None) -> int:
        """Hold, approve, publish and reconcile one batch through the real components."""
        b, d, v = self.held(rows)
        g = self.approve(b, d, v)
        p, r = self.deliver()
        assert (p.confirmed, r.reconciled) == (1, 1), (p, r)
        return g

    def state(self, batch: uuid.UUID) -> str:
        return str(self.world.row("SELECT state FROM batch WHERE id=%s", batch)[0])  # type: ignore[index]

    def op(self, cols: str) -> tuple[Any, ...]:
        r = self.world.row(f"SELECT {cols} FROM operation WHERE tenant_id=%s", self.tenant)
        assert r is not None
        return r

    def pointers(self) -> tuple[int, int]:
        r = self.world.row("SELECT approved_generation, reconciled_generation FROM identity_domain"
                           " WHERE id=%s", self.domain)
        return (r[0], r[1])  # type: ignore[index]


def unapproved_effects(world: World, iga: MockIga) -> list[dict[str, Any]]:
    """Oracle: every applied import in the target ledger must match an approved release (a
    decision row, the sealed canonical digest, the release generation). Return those that do not."""
    bad = []
    for a in iga.ledger()["apply_log"]:
        ok = world.row(
            "SELECT 1 FROM batch_manifest m JOIN decision d ON d.batch_id = m.batch_id"
            " AND d.verdict = 'approve' JOIN outbox o ON o.batch_id = m.batch_id"
            " WHERE m.canonical_digest = %s AND m.domain_id = %s AND o.release_generation = %s"
            " AND d.decided_at <= to_timestamp(%s)",
            a["digest"], uuid.UUID(a["domain"]), a["generation"], a["ts"])
        if not ok:
            bad.append(a)
    return bad


def model_invariants(world: World, iga: MockIga, tenant: uuid.UUID) -> None:
    q = world.admin.execute
    # model invariants (formal/ReleaseKernel.tla), checked on the real rows
    assert q("SELECT o.id FROM operation o JOIN batch b ON b.id = o.batch_id WHERE o.tenant_id = %s AND NOT"
             " (o.state IN ('NOT_SENT', 'ATTEMPTED')"
             " OR (o.state = 'CONFIRMED' AND b.state IN ('publishing', 'reconciled'))"
             " OR (o.state = 'UNCERTAIN' AND b.state = 'uncertain')"
             " OR (o.state = 'MANUAL' AND b.state = 'manual_recovery'))", (tenant,)).fetchall() == []
    assert q("SELECT b.id FROM batch b WHERE b.tenant_id = %s AND b.state = 'reconciled' AND NOT EXISTS (SELECT 1"
             " FROM effect_receipt r JOIN operation o ON o.id = r.operation_id AND"
             " o.tenant_id = r.tenant_id WHERE o.batch_id = b.id AND r.applied)", (tenant,)).fetchall() == []
    sent = {a["op_id"] for a in iga.ledger()["request_log"] if a["op_id"]}
    not_sent = {str(r[0]) for r in q("SELECT id FROM operation WHERE state = 'NOT_SENT' AND tenant_id = %s", (tenant,))}
    assert not_sent & sent == set()  # NOT_SENT means nothing reached the target
