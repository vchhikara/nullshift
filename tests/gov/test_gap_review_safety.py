"""Gap register C1 and C7 (migration 0009): the decision trigger needs a current recommendation from
another reviewer, and a push operation ID includes the domain. Real PostgreSQL."""
import json
import uuid

import pytest

from conftest import World, connect
from nullshift.control.release import Refused, approve
from nullshift.delivery import publisher
from nullshift.delivery.publisher import op_id


def recommend(world: World, t: uuid.UUID, b: uuid.UUID, digest: str, a: int, *, by: str = "rita",
              verdict: str = "approve", age: str = "0 seconds", version: int = 0) -> None:
    world.admin.execute(
        "INSERT INTO audit_log (tenant_id, actor, event, detail, at) VALUES (%s, 'sub', 'review_recommend',"
        " %s::jsonb, now() - %s::interval)",
        (t, json.dumps({"batch": str(b), "version": version, "digest": digest, "assessment": a,
                        "verdict": verdict, "by": by}), age))


def setup(world: World) -> tuple[uuid.UUID, uuid.UUID, str, int]:
    t = world.tenant()
    d = world.domain(t)
    b, digest = world.batch(t, d)
    return t, b, digest, world.assessment(t, b, digest, recommend=False)


def attempt(db: str, t: uuid.UUID, b: uuid.UUID, digest: str, a: int, reviewer: str = "alan") -> None:
    with connect("ns_release", db) as c:
        approve(c, t, b, 0, digest, reviewer, a)


def test_kernel_approve_without_a_recommendation_is_refused_by_the_database(db: str, world: World) -> None:
    t, b, digest, a = setup(world)
    with pytest.raises(Refused, match="no current recommendation"):
        attempt(db, t, b, digest, a)
    assert world.row("SELECT count(*) FROM decision WHERE batch_id=%s", b) == (0,)


@pytest.mark.parametrize("kw", [
    {"by": "alan"},  # the approver recommended it themself
    {"verdict": "reject"},
    {"age": "2 hours"},
    {"version": 1},
])
def test_a_recommendation_that_does_not_count_is_refused(db: str, world: World, kw: dict[str, object]) -> None:
    t, b, digest, a = setup(world)
    recommend(world, t, b, digest, a, **kw)  # type: ignore[arg-type]
    with pytest.raises(Refused, match="no current recommendation"):
        attempt(db, t, b, digest, a)


def test_a_recommendation_for_another_assessment_is_refused(db: str, world: World) -> None:
    t, b, digest, a = setup(world)
    recommend(world, t, b, digest, a + 999)
    with pytest.raises(Refused, match="no current recommendation"):
        attempt(db, t, b, digest, a)


def test_a_current_recommendation_from_another_reviewer_lets_the_approval_through(db: str, world: World) -> None:
    t, b, digest, a = setup(world)
    recommend(world, t, b, digest, a)
    attempt(db, t, b, digest, a)
    assert world.row("SELECT count(*) FROM decision WHERE batch_id=%s", b) == (1,)


def test_the_operation_id_depends_on_the_domain() -> None:
    t, d1, d2 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    assert op_id(t, d1, "iga-1", 1) != op_id(t, d2, "iga-1", 1)
    assert op_id(t, d1, "iga-1", 1) == op_id(t, d1, "iga-1", 1)
    assert publisher.op_id is op_id
