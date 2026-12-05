"""B8: an assessment is current only while its batch is held and it is the newest one of the batch."""
import uuid

import pytest

from conftest import World, connect
from nullshift.auth import release as authz
from nullshift.control.release import tenant_tx
from secfix import Idp

idp = Idp()


def current(db: str, t: uuid.UUID, a: int, b: uuid.UUID, digest: str) -> bool:
    with connect("ns_release", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_assessment_current(%s, %s, 0, %s) AS ok", (a, b, digest))
        return bool(cur.fetchone()["ok"])  # type: ignore[index]


def test_a_held_batch_with_its_newest_assessment_is_current(db: str, world: World) -> None:
    t = world.tenant()
    b, digest = world.batch(t, world.domain(t))
    assert current(db, t, world.assessment(t, b, digest, recommend=False), b, digest)


@pytest.mark.parametrize("state", ["approved", "rejected", "superseded"])
def test_a_batch_that_is_not_held_has_no_current_assessment(db: str, world: World, state: str) -> None:
    t = world.tenant()
    b, digest = world.batch(t, world.domain(t), state=state)
    assert not current(db, t, world.assessment(t, b, digest, recommend=False), b, digest)


def test_an_older_assessment_of_the_same_batch_is_not_current(db: str, world: World) -> None:
    t = world.tenant()
    b, digest = world.batch(t, world.domain(t))
    old = world.assessment(t, b, digest, recommend=False)
    new = world.assessment(t, b, digest, recommend=False)
    assert not current(db, t, old, b, digest)
    assert current(db, t, new, b, digest)


def test_recommend_refuses_a_batch_that_is_not_held(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d, state="rejected")
    a = world.assessment(t, b, digest, recommend=False)
    p = idp.verifier().verify(idp.token("rita", t, [d], ["reviewer"]))
    with connect("ns_release", db) as c, pytest.raises(authz.Forbidden, match="stale"):
        authz.recommend(c, p, b, 0, digest, a)
    assert world.row("SELECT count(*) FROM audit_log WHERE event='review_recommend' AND tenant_id=%s", t) == (0,)
