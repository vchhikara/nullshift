"""C4 (ADR-0012 points 8 to 11): a login with only the `ns_revoker` rights stops a release.

The stop is revoke-only: the login cannot approve, decide, change a batch or read one. A stopped
release cannot be claimed, activated or attempted, and nothing undoes the stop."""
import uuid

import psycopg
import pytest

from conftest import World, connect
from nullshift.control.release import approve, tenant_tx


def approved(db: str, world: World) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, str]:
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d)
    a = world.assessment(t, b, digest)
    with connect("ns_release", db) as c:
        approve(c, t, b, 0, digest, "alan", a, "sub-2")
    return t, d, b, digest


def stop(db: str, t: uuid.UUID, b: uuid.UUID, reason: str = "leaver, wrong payload") -> None:
    with connect("ns_revoker", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_release_stop(%s, %s, 'sam')", (b, reason))


def claim(db: str, t: uuid.UUID, d: uuid.UUID, b: uuid.UUID) -> dict[str, object]:
    with connect("ns_publisher", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_acquire_lease(%s, 'pub', 60) AS f", (d,))
        fence = cur.fetchone()["f"]  # type: ignore[index]
        cur.execute("SELECT ns_claim_release(%s, %s, %s) AS r", (b, uuid.uuid4(), fence))
        return dict(cur.fetchone()["r"])  # type: ignore[index]


def test_an_unstopped_release_can_be_claimed(db: str, world: World) -> None:
    t, d, b, _ = approved(db, world)
    assert claim(db, t, d, b)["state"] == "NOT_SENT"


def test_a_stopped_release_cannot_be_claimed(db: str, world: World) -> None:
    t, d, b, _ = approved(db, world)
    stop(db, t, b)
    with pytest.raises(psycopg.Error, match="release is stopped"):
        claim(db, t, d, b)
    assert world.row("SELECT state FROM batch WHERE id=%s", b) == ("approved",)
    assert world.row("SELECT count(*) FROM operation WHERE batch_id=%s", b) == (0,)


def test_a_stop_after_the_claim_blocks_the_attempt(db: str, world: World) -> None:
    t, d, b, _ = approved(db, world)
    op = claim(db, t, d, b)["op"]
    stop(db, t, b)
    with connect("ns_publisher", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_acquire_lease(%s, 'pub', 60) AS f", (d,))
        fence = cur.fetchone()["f"]  # type: ignore[index]
        with pytest.raises(psycopg.Error, match="release is stopped"):
            cur.execute("SELECT ns_op_attempt(%s, %s)", (op, fence))
    assert world.row("SELECT state FROM operation WHERE batch_id=%s", b) == ("NOT_SENT",)


def test_the_stop_is_recorded_and_cannot_be_undone(db: str, world: World) -> None:
    t, _d, b, _ = approved(db, world)
    stop(db, t, b)
    assert world.row("SELECT actor, reason FROM release_stop WHERE batch_id=%s", b) == ("sam", "leaver, wrong payload")
    assert world.row("SELECT detail->>'class' FROM audit_log WHERE event='release_stop' AND tenant_id=%s", t) == ("revocation",)
    for sql in ("DELETE FROM release_stop", "UPDATE release_stop SET reason = 'x'"):
        with pytest.raises(psycopg.Error, match="append-only"):
            world.admin.execute(sql)


def test_the_revoker_login_has_no_approval_or_write_rights(db: str, world: World) -> None:
    t, _d, b, digest = approved(db, world)
    held_t = world.tenant()
    held, _ = world.batch(held_t, world.domain(held_t))
    with connect("ns_revoker", db) as c:
        for sql in ("SELECT count(*) FROM batch", "SELECT count(*) FROM decision",
                    "UPDATE batch SET state = 'rejected'", "UPDATE identity_domain SET approved_generation = 9",
                    ("INSERT INTO decision (tenant_id, batch_id, verdict, reviewer, batch_version, candidate_digest)"
                     " VALUES (gen_random_uuid(), gen_random_uuid(), 'reject', 'x', 0, 'x')"),
                    "SELECT ns_model_promote(gen_random_uuid(), 1, 'x')",
                    "SELECT ns_claim_release(gen_random_uuid(), gen_random_uuid(), 1)"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                c.execute(sql)
            c.rollback()
        with tenant_tx(c, held_t) as cur, pytest.raises(psycopg.Error, match="not a release in flight"):
            cur.execute("SELECT ns_release_stop(%s, 'why', 'sam')", (held,))
    assert world.row("SELECT state FROM batch WHERE id=%s", b) == ("approved",)
    with connect("ns_revoker", db) as c, pytest.raises(psycopg.Error):
        approve(c, t, b, 0, digest, "sam", 1)  # the kernel path needs rights the login does not have
