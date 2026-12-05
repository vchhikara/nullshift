"""GOV-03, GOV-04, GOV-08, GOV-09: push delivery to the independent mock IGA (own process, own
ledger). Every test ends with the oracle check: no ledger effect without an approved release."""
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

from conftest import World, connect
from delfix import Rig, model_invariants, unapproved_effects
from hrfix import MockHr, org, row
from igafix import MockIga
from nullshift.control.release import Refused, approve, reject, tenant_tx
from nullshift.delivery.publisher import op_id
from nullshift.delivery.target import IgaClient, Readback


class Crash(BaseException):
    """A process crash. BaseException so no `except Exception` swallows it."""


class CrashingTarget(IgaClient):
    def __init__(self, inner: IgaClient, when: str) -> None:
        self.inner, self.when = inner, when

    def send(self, *a: Any) -> Any:  # type: ignore[override]
        if self.when == "before":
            raise Crash
        self.inner.send(*a)  # the target applied the import
        raise Crash

    def ack_proves_effect(self, *a: Any) -> bool:  # pragma: no cover
        return False


@pytest.fixture
def rig(db: str, world: World, hr: MockHr, iga: MockIga, tmp_path: Path) -> Rig:
    return Rig(db, world, hr, iga, tmp_path / "art")


def clean(rig: Rig) -> None:
    assert unapproved_effects(rig.world, rig.iga) == []
    model_invariants(rig.world, rig.iga, rig.tenant)


def expire_lease(rig: Rig) -> None:
    rig.world.admin.execute("UPDATE lease SET expires_at = now() - interval '1 second'"
                            " WHERE tenant_id = %s", (rig.tenant,))


def test_positive_control_publish_and_reconcile(rig: Rig) -> None:
    assert rig.release() == 1
    led = rig.iga.ledger()
    assert len(led["apply_log"]) == 1 and led["apply_log"][0]["created"] == 8
    assert {e["action"] for e in led["effect"]} == {"create"} and len(led["effect"]) == 8
    assert rig.pointers() == (1, 1)
    op = rig.op("state, attempts")
    assert op == ("CONFIRMED", 1)
    srcs = [r[0] for r in rig.world.admin.execute(
        "SELECT source FROM effect_receipt WHERE tenant_id=%s ORDER BY id",
        (rig.tenant,)).fetchall()]
    assert srcs == ["ack", "readback"]
    assert rig.world.row("SELECT status FROM outbox WHERE domain_id=%s", rig.domain) == ("done",)
    clean(rig)
    # a dependent delta after reconciliation: only the changed subject is touched
    rows = org(8)
    rows[3] = row("e3", "e1", dept="sales")
    assert rig.release(rows) == 2
    last = rig.iga.ledger()["effect"][8:]
    assert [(e["subject"], e["action"]) for e in last] == [("e3", "update")]
    clean(rig)


def test_nothing_published_without_approval(rig: Rig) -> None:
    rig.held()
    p, r = rig.deliver()
    assert (p.confirmed, p.uncertain, r.reconciled) == (0, 0, 0)
    assert rig.iga.ledger()["apply_log"] == [] and rig.pointers() == (0, 0)
    clean(rig)


def test_tamper_after_approve_gives_zero_effects(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    cd = rig.world.row("SELECT canonical_digest FROM batch_manifest WHERE batch_id=%s", b)[0]  # type: ignore[index]
    path = rig.store._path(rig.tenant, cd)
    path.chmod(0o644)
    path.write_bytes(path.read_bytes() + b'{"id":"evil"}\n')
    p = rig.publisher().run_once([rig.tenant])
    assert p.tamper and p.confirmed == 0 and rig.state(b) == "approved"
    assert rig.iga.ledger()["apply_log"] == []
    assert rig.world.row("SELECT count(*) FROM audit_log WHERE event='tamper_detected' AND tenant_id=%s", rig.tenant) == (1,)
    clean(rig)


def test_expired_approval_is_not_sent(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.world.admin.execute("UPDATE outbox SET expires_at = now() - interval '1 second'"
                            " WHERE tenant_id = %s", (rig.tenant,))
    p = rig.publisher().run_once([rig.tenant])
    assert p.refused == ["approval expired"] and rig.state(b) == "approved"
    assert rig.iga.ledger()["apply_log"] == []


@pytest.mark.parametrize("when", ["before", "after"])
def test_crash_around_dispatch_never_resends(rig: Rig, when: str) -> None:
    """Crash after ATTEMPTED was committed: before or after the target applied the import."""
    b, d, v = rig.held()
    rig.approve(b, d, v)
    pub = rig.publisher()
    pub.target = CrashingTarget(rig.iga.client(), when)
    with pytest.raises(Crash):
        pub.run_once([rig.tenant])
    assert rig.op("state") == ("ATTEMPTED",)
    n = 1 if when == "after" else 0
    assert len(rig.iga.ledger()["apply_log"]) == n
    expire_lease(rig)  # the crashed worker held the lease until it expired
    p = rig.publisher(holder="pub-2").run_once([rig.tenant])  # restart: same op ID, no resend
    assert p.confirmed == 0 and rig.state(b) == "uncertain"
    assert rig.op("state") == ("UNCERTAIN",)
    assert len(rig.iga.ledger()["apply_log"]) == n
    r = rig.reconciler(manual_after=1).run_once([rig.tenant])
    if when == "after":  # readback proves the effect, so it is reconciled
        assert r.reconciled == 1 and rig.pointers() == (1, 1)
    else:  # readback proves nothing was applied: explicit manual recovery, no resend
        assert r.manual == 1 and rig.state(b) == "manual_recovery" and rig.pointers() == (1, 0)
    assert len(rig.iga.ledger()["apply_log"]) == n
    clean(rig)


def test_lost_ack_after_effect_is_uncertain_then_reconciled(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.iga.faults(lost_ack=1.5)
    pub = rig.publisher()
    pub.target = rig.iga.client("push", timeout=0.4)
    p = pub.run_once([rig.tenant])
    assert (p.uncertain, p.confirmed) == (1, 0) and rig.state(b) == "uncertain"
    assert len(rig.iga.ledger()["apply_log"]) == 1  # the effect did happen
    rig.iga.faults()
    again = pub.run_once([rig.tenant])  # no blind retry
    assert (again.uncertain, again.confirmed, again.not_sent) == (0, 0, 0)
    assert len(rig.iga.ledger()["apply_log"]) == 1
    assert rig.reconciler().run_once([rig.tenant]).reconciled == 1
    assert rig.pointers() == (1, 1)
    clean(rig)


def test_202_is_not_proof_until_readback_shows_the_effect(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.iga.faults(accept_202=True)
    p = rig.publisher().run_once([rig.tenant])
    assert p.uncertain == 1 and p.confirmed == 0
    assert rig.reconciler().run_once([rig.tenant]).pending == 1  # target has not applied yet
    assert rig.pointers() == (1, 0) and rig.state(b) == "uncertain"
    assert rig.iga.tick() == 1
    assert rig.reconciler().run_once([rig.tenant]).reconciled == 1
    assert rig.pointers() == (1, 1)
    clean(rig)


def test_partial_import_goes_to_manual_recovery(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.iga.faults(partial_at=3)
    assert rig.publisher().run_once([rig.tenant]).uncertain == 1
    assert len(rig.iga.ledger()["effect"]) == 3
    rec = rig.reconciler(manual_after=2)
    assert rec.run_once([rig.tenant]).pending == 1
    assert rec.run_once([rig.tenant]).manual == 1
    assert rig.state(b) == "manual_recovery" and rig.pointers() == (1, 0)
    assert len(rig.iga.ledger()["apply_log"]) == 1  # never resent
    # a manual-recovery batch blocks the next release in this domain
    b2, d2, v2 = rig.held(org(9))
    with pytest.raises(Refused):
        rig.approve(b2, d2, v2)
    clean(rig)


def test_duplicate_requests_and_non_idempotent_target(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.deliver()
    body = rig.store.get(rig.tenant, rig.world.row(  # type: ignore[index]
        "SELECT canonical_digest FROM batch_manifest WHERE batch_id=%s", b)[0])
    oid = op_id(rig.tenant, rig.domain, "iga-1", 1)
    c = rig.iga.client("push")
    for _ in range(2):  # an idempotent target answers the duplicate without a new effect
        assert c.send(oid, rig.domain, 1, body).status == 200
    assert len(rig.iga.ledger()["apply_log"]) == 1
    rig.iga.faults(non_idempotent=True)  # a target without idempotency applies it again
    c.send(oid, rig.domain, 1, body)
    assert len(rig.iga.ledger()["apply_log"]) == 2
    clean(rig)  # same approved payload, so still no unapproved effect


def test_non_idempotent_target_still_gets_one_request(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.iga.faults(non_idempotent=True, lost_ack=1.2)
    pub = rig.publisher()
    pub.target = rig.iga.client("push", timeout=0.3)
    pub.run_once([rig.tenant])
    pub.run_once([rig.tenant])
    pub.run_once([rig.tenant])
    assert len(rig.iga.ledger()["apply_log"]) == 1


def test_not_sent_retries_are_bounded_with_jitter_then_resume(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    naps: list[float] = []
    pub = rig.publisher(max_attempts=3, backoff=0.1, sleep=naps.append)
    pub.target = IgaClient("http://127.0.0.1:9", "x", rig.iga.key, 0.5)  # nothing listens
    p = pub.run_once([rig.tenant])
    assert p.not_sent == 3 and p.confirmed == 0 and len(naps) == 3
    assert all(0.05 * 2 ** i <= n <= 0.15 * 2 ** i for i, n in enumerate(naps)) and len(set(naps)) > 1
    assert rig.op("state, attempts") == ("NOT_SENT", 3)
    assert rig.state(b) == "publishing" and rig.iga.ledger()["apply_log"] == []
    p2 = rig.publisher().run_once([rig.tenant])  # target is back: same operation ID resumes
    assert p2.confirmed == 1 and rig.op("count(*)") == (1,)
    assert rig.reconciler().run_once([rig.tenant]).reconciled == 1
    clean(rig)


def test_rejected_by_target_is_not_proof_either(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.iga.faults(reject_with=409)
    assert rig.publisher().run_once([rig.tenant]).uncertain == 1
    assert rig.iga.ledger()["apply_log"] == [] and rig.state(b) == "uncertain"


def test_unauthorized_service_is_denied_at_the_target(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    pub = rig.publisher()
    pub.target = IgaClient(rig.iga.url, "wrong", rig.iga.key, 1)
    assert pub.run_once([rig.tenant]).uncertain == 1
    led = rig.iga.ledger()
    assert led["apply_log"] == [] and [r["outcome"] for r in led["request_log"] if r["credential"] != "oracle"] == ["denied"]
    for who in ("readback", "oracle", "control"):  # other credentials cannot import (bypass)
        assert rig.iga.client(who).send(uuid.uuid4(), rig.domain, 1, b"").status == 401
    assert rig.iga.ledger()["apply_log"] == []


def test_reconciler_needs_an_authentic_readback(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.iga.faults(lost_ack=1.2)
    pub = rig.publisher()
    pub.target = rig.iga.client("push", timeout=0.3)
    pub.run_once([rig.tenant])
    rec = rig.reconciler()
    rec.target = IgaClient(rig.iga.url, rig.iga.tokens["readback"], b"wrong key", 1)
    r = rec.run_once([rig.tenant])
    assert (r.unreachable, r.reconciled) == (1, 0) and rig.pointers() == (1, 0)
    assert rig.state(b) == "uncertain"


def test_expired_or_stale_lease_cannot_commit(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    oid = op_id(rig.tenant, rig.domain, "iga-1", 1)
    with connect("ns_publisher", rig.db) as c:
        def call(sql: str, *a: Any) -> Any:
            with tenant_tx(c, rig.tenant) as cur:
                cur.execute(sql, a)  # type: ignore[call-overload]
                r = cur.fetchone()
                return next(iter(r.values())) if r else None
        t1 = call("SELECT ns_acquire_lease(%s, 'w1', 60)", rig.domain)
        assert call("SELECT ns_acquire_lease(%s, 'w2', 60)", rig.domain) is None  # one owner
        expire_lease(rig)
        t2 = call("SELECT ns_acquire_lease(%s, 'w2', 60)", rig.domain)
        assert t2 > t1  # monotonic
        with pytest.raises(psycopg.errors.RaiseException, match="stale or expired"):
            call("SELECT ns_claim_release(%s, %s, %s)", b, oid, t1)  # stale token
        assert rig.state(b) == "approved"
        call("SELECT ns_drop_lease(%s, %s)", rig.domain, t2)  # expires now
        with pytest.raises(psycopg.errors.RaiseException, match="stale or expired"):
            call("SELECT ns_claim_release(%s, %s, %s)", b, oid, t2)  # expired token
        t3 = call("SELECT ns_acquire_lease(%s, 'w1', 60)", rig.domain)
        call("SELECT ns_claim_release(%s, %s, %s)", b, oid, t3)
        call("SELECT ns_op_attempt(%s, %s)", oid, t3)
        expire_lease(rig)
        t4 = call("SELECT ns_acquire_lease(%s, 'w2', 60)", rig.domain)
        assert t4 > t3
        with pytest.raises(psycopg.errors.RaiseException, match="stale or expired"):
            call("SELECT ns_op_finish(%s, %s, 'CONFIRMED', NULL)", oid, t3)  # late result
    assert rig.op("state") == ("ATTEMPTED",)
    clean(rig)


def test_a_second_worker_on_a_live_domain_is_locked_out(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    with connect("ns_publisher", rig.db) as c, tenant_tx(c, rig.tenant) as cur:
        cur.execute("SELECT ns_acquire_lease(%s, 'other', 60)", (rig.domain,))
    p = rig.publisher().run_once([rig.tenant])
    assert p.locked == 1 and p.confirmed == 0 and rig.iga.ledger()["apply_log"] == []


def test_stale_reviewer_and_dependent_after_rejection(rig: Rig) -> None:
    b1, d1, v1 = rig.held()
    b2, d2, v2 = rig.held(org(9))  # second batch on the same base
    with connect("ns_release", rig.db) as c:
        reject(c, rig.tenant, b1, v1, d1, "r")
        with pytest.raises(Refused):
            approve(c, rig.tenant, b1, v1, d1, "late", rig.world.assessment(rig.tenant, b1, d1, v1))  # stale reviewer
        assert approve(c, rig.tenant, b2, v2, d2, "r", rig.world.assessment(rig.tenant, b2, d2, v2)) == 1
    rig.deliver()
    assert rig.pointers() == (1, 1) and len(rig.iga.ledger()["apply_log"]) == 1
    clean(rig)


def test_dependent_release_waits_while_uncertain(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.iga.faults(accept_202=True)
    rig.publisher().run_once([rig.tenant])
    b2, d2, v2 = rig.held(org(9))
    # b2 was sealed on base 0 but the domain moved: it cannot be approved over an unreconciled head
    with pytest.raises(Refused):
        rig.approve(b2, d2, v2)
    assert rig.pointers() == (1, 0)


def test_db_outage_fails_closed(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)

    def down() -> psycopg.Connection[Any]:
        raise psycopg.OperationalError("database is down")

    pub = rig.publisher()
    pub.connect = down
    with pytest.raises(psycopg.OperationalError):
        pub.run_once([rig.tenant])
    assert rig.state(b) == "approved" and rig.iga.ledger()["apply_log"] == []
    assert rig.pointers() == (1, 0)
    assert rig.publisher().run_once([rig.tenant]).confirmed == 1  # recovers when the DB is back
    clean(rig)


def test_release_role_cannot_publish_or_reconcile_directly(rig: Rig) -> None:
    b, d, v = rig.held()
    for target in ("publishing", "reconciled", "uncertain"):
        with connect("ns_release", rig.db) as c:
            try:
                with tenant_tx(c, rig.tenant) as cur:
                    cur.execute("UPDATE batch SET state=%s, version=version+1 WHERE id=%s",
                                (target, b))
                    hit = cur.rowcount
            except (psycopg.errors.InsufficientPrivilege, psycopg.errors.RaiseException,
                    psycopg.errors.CheckViolation):
                hit = 0
        assert hit == 0 and rig.state(b) == "held"
    rig.approve(b, d, v)
    with connect("ns_release", rig.db) as c, tenant_tx(c, rig.tenant) as cur:  # approved row
        cur.execute("UPDATE batch SET state='reconciled', version=version+1 WHERE id=%s", (b,))
        assert cur.rowcount == 0
    assert rig.state(b) == "approved" and rig.iga.ledger()["apply_log"] == []


def test_publisher_and_reconciler_have_no_raw_access(rig: Rig) -> None:
    b, _d, _v = rig.held()  # a candidate batch, never approved
    with connect("ns_publisher", rig.db) as c:
        for sql in ("SELECT * FROM batch", "SELECT * FROM batch_manifest",
                    "SELECT * FROM batch_part", "SELECT * FROM decision"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), tenant_tx(c, rig.tenant) as cur:
                cur.execute(sql)  # type: ignore[call-overload]
        with tenant_tx(c, rig.tenant) as cur:
            cur.execute("SELECT domain_id FROM outbox")
            assert cur.fetchall() == []  # nothing is released yet
        with pytest.raises(psycopg.errors.InsufficientPrivilege), tenant_tx(c, rig.tenant) as cur:
            cur.execute("UPDATE operation SET state='CONFIRMED'")
        with pytest.raises(psycopg.errors.InsufficientPrivilege), tenant_tx(c, rig.tenant) as cur:
            cur.execute("SELECT ns_reconcile(%s, 1, true, '{}'::jsonb, NULL)", (uuid.uuid4(),))
        with tenant_tx(c, rig.tenant) as cur:
            cur.execute("SELECT ns_acquire_lease(%s, 'w', 60) AS t", (rig.domain,))
            t = cur.fetchone()["t"]  # type: ignore[index]
        with pytest.raises(psycopg.errors.RaiseException, match="not released"), \
                tenant_tx(c, rig.tenant) as cur:
            cur.execute("SELECT ns_release_view(%s, %s)", (b, t))  # held batch: refused
    with connect("ns_reconciler", rig.db) as c:
        with pytest.raises(psycopg.errors.InsufficientPrivilege), tenant_tx(c, rig.tenant) as cur:
            cur.execute("UPDATE identity_domain SET reconciled_generation = 5")
    assert rig.pointers() == (0, 0)


def test_cross_tenant_pool_reuse_and_fence_scope(db: str, world: World, hr: MockHr,
                                                 iga: MockIga, tmp_path: Path) -> None:
    a, b = Rig(db, world, hr, iga, tmp_path / "art"), Rig(db, world, hr, iga, tmp_path / "art")
    ba, da, va = a.held()
    bb, db_, vb = b.held()
    a.approve(ba, da, va)
    b.approve(bb, db_, vb)
    with connect("ns_publisher", db) as c:  # one connection serves both tenants in turn
        with tenant_tx(c, a.tenant) as cur:
            cur.execute("SELECT ns_acquire_lease(%s, 'w', 60) AS t", (a.domain,))
            ta = cur.fetchone()["t"]  # type: ignore[index]
        with tenant_tx(c, b.tenant) as cur:
            cur.execute("SELECT count(*) AS n FROM lease")
            assert cur.fetchone()["n"] == 0  # type: ignore[index]
            with pytest.raises(psycopg.errors.RaiseException):  # A's fence under B's context
                cur.execute("SELECT ns_claim_release(%s, %s, %s)", (ba, uuid.uuid4(), ta))
    p = a.publisher().run_once([a.tenant, b.tenant])
    assert (p.confirmed, p.locked) == (1, 1)  # A is locked by the other holder, B is sent
    assert unapproved_effects(world, iga) == [] and len(iga.ledger()['apply_log']) == 1


def test_backpressure_and_tenant_fairness(db: str, world: World, hr: MockHr, iga: MockIga,
                                          tmp_path: Path) -> None:
    """A budget of one release per run: the queue overload never releases more, and the
    rotating start serves every tenant in turn."""
    rigs = [Rig(db, world, hr, iga, tmp_path / "art") for _ in range(3)]
    for r in rigs:
        b, d, v = r.held()
        r.approve(b, d, v)
    tenants = [r.tenant for r in rigs]
    pub = rigs[0].publisher(budget=1)
    served = []
    for _ in range(3):
        rep = pub.run_once(tenants)
        assert rep.confirmed == 1
        served.append(sum(len(iga.ledger()["apply_log"]) for _ in [0]))
    assert served == [1, 2, 3]
    assert pub.run_once(tenants).confirmed == 0
    for r in rigs:
        assert r.reconciler().run_once([r.tenant]).reconciled == 1
    assert unapproved_effects(world, iga) == []


def test_rotation_serves_the_next_tenant_when_the_first_has_new_work(
        db: str, world: World, hr: MockHr, iga: MockIga, tmp_path: Path) -> None:
    """After run 1 serves A, A gets a new approved batch. Run 2 must serve B, not A again.
    Without the rotating start (k = 0) run 2 would serve A and B would wait."""
    a, b = (Rig(db, world, hr, iga, tmp_path / "art") for _ in range(2))
    for r in (a, b):
        r.approve(*r.held())
    pub = a.publisher(budget=1)
    assert pub.run_once([a.tenant, b.tenant]).confirmed == 1
    assert world.row("SELECT count(*) FROM operation WHERE tenant_id=%s", a.tenant) == (1,)
    assert a.reconciler().run_once([a.tenant]).reconciled == 1
    rows = org(8)
    rows[3] = row("e3", "e1", dept="sales")
    a.approve(*a.held(rows))
    assert pub.run_once([a.tenant, b.tenant]).confirmed == 1
    assert world.row("SELECT count(*) FROM operation WHERE tenant_id=%s", b.tenant) == (1,)
    assert world.row("SELECT count(*) FROM operation WHERE tenant_id=%s", a.tenant) == (1,)


def test_an_operation_made_under_the_old_id_formula_still_completes(rig: Rig, monkeypatch: pytest.MonkeyPatch) -> None:
    """C7 upgrade path: the claim returns the stored ID, so the new formula never creates a second operation."""
    from nullshift.delivery import publisher as pubmod
    b, d, v = rig.held()
    rig.approve(b, d, v)
    legacy = uuid.uuid5(pubmod.NS, f"{rig.tenant}|iga-1|1|release")  # the formula before the domain joined it
    monkeypatch.setattr(pubmod, "op_id", lambda *a, **k: legacy)
    pub = rig.publisher(max_attempts=1)
    pub.target = IgaClient("http://127.0.0.1:9", "x", rig.iga.key, 0.5)  # nothing listens: stays NOT_SENT
    pub.run_once([rig.tenant])
    assert rig.op("id, state") == (legacy, "NOT_SENT")
    monkeypatch.undo()  # the real formula is back
    assert rig.publisher().run_once([rig.tenant]).confirmed == 1
    assert rig.op("id, count(*) OVER ()") == (legacy, 1)
    assert rig.reconciler().run_once([rig.tenant]).reconciled == 1
    clean(rig)


class _Readback:
    """A target whose readback states what a person fixed by hand."""

    def __init__(self, state: str, generation: int, digest: str) -> None:
        self.rb = Readback(state, generation, digest, "mac")

    def readback(self, domain: object) -> Readback:
        return self.rb


def _into_manual(rig: Rig) -> uuid.UUID:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.iga.faults(partial_at=3)
    assert rig.publisher().run_once([rig.tenant]).uncertain == 1
    rec = rig.reconciler(manual_after=2)
    rec.run_once([rig.tenant])
    assert rec.run_once([rig.tenant]).manual == 1
    assert rig.state(b) == "manual_recovery"
    return b


def test_manual_recovery_ends_only_on_a_matching_readback(rig: Rig) -> None:
    """C6: the reconciler keeps reading back a manual_recovery batch. A partial or wrong readback changes
    nothing. A complete readback with the sealed digest reconciles it. Nothing is resent."""
    b = _into_manual(rig)
    digest, gen = rig.op("payload_digest, release_generation")
    for rb in (_Readback("partial", gen, digest), _Readback("complete", gen, "0" * 64)):
        r = rig.reconciler(manual_after=2)
        r.target = rb  # type: ignore[assignment]
        out = r.run_once([rig.tenant])
        assert out.reconciled == 0 and rig.state(b) == "manual_recovery" and rig.pointers() == (1, 0)
    r = rig.reconciler(manual_after=2)
    r.target = _Readback("complete", gen, digest)  # type: ignore[assignment]
    assert r.run_once([rig.tenant]).reconciled == 1
    assert rig.state(b) == "reconciled" and rig.pointers() == (1, 1)
    assert rig.op("state") == ("CONFIRMED",)
    assert len(rig.iga.ledger()["apply_log"]) == 1  # never resent
    clean(rig)
