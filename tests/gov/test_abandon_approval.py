"""C5 (ADR-0016): an approval that never reached the target is abandoned, and the domain moves on.

The outbox key, the domain approved pointer and `domain_guard` change together. A new approval at
the same generation works. An exposed release is never abandoned."""
import uuid

import psycopg
import pytest

from conftest import World, connect
from nullshift.control.release import approve, tenant_tx


def approved(db: str, world: World, t: uuid.UUID | None = None, d: uuid.UUID | None = None,
             base: int = 0) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    t = t or world.tenant()
    d = d or world.domain(t)
    b, digest = world.batch(t, d, base=base)
    a = world.assessment(t, b, digest)
    with connect("ns_release", db) as c:
        approve(c, t, b, 0, digest, "alan", a, "sub-2")
    return t, d, b


def expire(world: World, b: uuid.UUID) -> None:
    world.admin.execute("UPDATE outbox SET expires_at = now() - interval '1 second' WHERE batch_id=%s", (b,))


def abandon(db: str, t: uuid.UUID, b: uuid.UUID) -> int:
    with connect("ns_release", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_release_abandon(%s, 'rita') AS g", (b,))
        return int(cur.fetchone()["g"])  # type: ignore[index]


def test_an_expired_approval_is_abandoned_and_a_new_approval_at_the_same_generation_works(db: str, world: World) -> None:
    t, d, b = approved(db, world)
    expire(world, b)
    assert abandon(db, t, b) == 0
    assert world.row("SELECT approved_generation, reconciled_generation FROM identity_domain WHERE id=%s", d) == (0, 0)
    assert world.row("SELECT state FROM batch WHERE id=%s", b) == ("abandoned",)
    assert world.row("SELECT status, release_generation FROM outbox WHERE batch_id=%s", b) == ("abandoned", 1)
    assert world.row("SELECT detail->>'why' FROM audit_log WHERE event='release_abandon' AND tenant_id=%s", t) == ("expired",)
    _t, _d, b2 = approved(db, world, t, d)  # same base 0, same generation 1: no key collision
    assert world.row("SELECT approved_generation FROM identity_domain WHERE id=%s", d) == (1,)
    assert world.row("SELECT count(*) FROM outbox WHERE domain_id=%s AND release_generation=1", d) == (2,)
    assert world.row("SELECT status FROM outbox WHERE batch_id=%s", b2) == ("pending",)


def test_a_live_approval_is_refused_until_it_is_stopped(db: str, world: World) -> None:
    t, d, b = approved(db, world)
    with pytest.raises(psycopg.Error, match="has not expired and is not stopped"):
        abandon(db, t, b)
    with connect("ns_revoker", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_release_stop(%s, 'wrong payload', 'sam')", (b,))
    assert abandon(db, t, b) == 0
    assert world.row("SELECT detail->>'why' FROM audit_log WHERE event='release_abandon' AND tenant_id=%s", t) == ("stopped",)
    assert world.row("SELECT approved_generation FROM identity_domain WHERE id=%s", d) == (0,)


def test_an_exposed_release_is_never_abandoned(db: str, world: World) -> None:
    t, d, b = approved(db, world)
    with connect("ns_publisher", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_acquire_lease(%s, 'pub', 60) AS f", (d,))
        fence = cur.fetchone()["f"]  # type: ignore[index]
        cur.execute("SELECT ns_claim_release(%s, %s, %s)", (b, uuid.uuid4(), fence))
    expire(world, b)
    with pytest.raises(psycopg.Error, match="not waiting for first exposure"):
        abandon(db, t, b)
    assert world.row("SELECT approved_generation FROM identity_domain WHERE id=%s", d) == (1,)


def test_only_the_newest_release_and_only_an_approved_batch_can_be_abandoned(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t, approved=1, reconciled=1)
    held, _ = world.batch(t, d, base=1)
    with pytest.raises(psycopg.Error, match="not waiting for first exposure"):
        abandon(db, t, held)


def test_the_pointer_cannot_move_back_without_an_abandoned_release(db: str, world: World) -> None:
    _t, d, _b = approved(db, world)
    with pytest.raises(psycopg.Error, match="only for an abandoned release"):
        world.admin.execute("UPDATE identity_domain SET approved_generation = 0 WHERE id=%s", (d,))


def test_two_live_releases_still_cannot_share_a_generation(db: str, world: World) -> None:
    t, d, _b = approved(db, world)
    other, digest = world.batch(t, d, base=0)
    with pytest.raises(psycopg.errors.UniqueViolation):
        world.admin.execute(
            "INSERT INTO outbox (tenant_id, batch_id, domain_id, candidate_digest, release_generation)"
            " VALUES (%s,%s,%s,%s,1)", (t, other, d, digest))


def test_only_the_release_login_may_abandon(db: str, world: World) -> None:
    _t, _d, b = approved(db, world)
    expire(world, b)
    for role in ("ns_publisher", "ns_revoker", "ns_reconciler", "ns_assessment"):
        with connect(role, db) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("SELECT ns_release_abandon(%s, 'x')", (b,))
