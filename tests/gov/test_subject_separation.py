"""C2: label verification and release separation compare subject IDs, never names.
One subject with two names (a renamed account) is still one person."""
import json
import uuid

import pytest

from conftest import World, connect
from nullshift.control.release import Refused, approve, tenant_tx


def recommend(world: World, t: uuid.UUID, b: uuid.UUID, digest: str, a: int, name: str, subject: str) -> None:
    world.admin.execute(
        "INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s, %s, 'review_recommend', %s::jsonb)",
        (t, subject, json.dumps({"batch": str(b), "version": 0, "digest": digest, "assessment": a,
                                 "verdict": "approve", "by": name, "by_subject": subject})))


def held(world: World) -> tuple[uuid.UUID, uuid.UUID, str, int]:
    t = world.tenant()
    b, digest = world.batch(t, world.domain(t))
    return t, b, digest, world.assessment(t, b, digest, recommend=False)


def test_the_same_subject_with_two_names_cannot_recommend_and_approve(db: str, world: World) -> None:
    t, b, digest, a = held(world)
    recommend(world, t, b, digest, a, "rita-old-name", "sub-1")
    with connect("ns_release", db) as c, pytest.raises(Refused, match="no current recommendation"):
        approve(c, t, b, 0, digest, "rita-new-name", a, "sub-1")
    assert world.row("SELECT count(*) FROM decision WHERE batch_id=%s", b) == (0,)


def test_a_different_subject_may_approve(db: str, world: World) -> None:
    t, b, digest, a = held(world)
    recommend(world, t, b, digest, a, "rita", "sub-1")
    with connect("ns_release", db) as c:
        assert approve(c, t, b, 0, digest, "alan", a, "sub-2") == 1
    assert world.row("SELECT reviewer, reviewer_subject FROM decision WHERE batch_id=%s", b) == ("alan", "sub-2")


def reconciled(db: str, world: World, subject: str) -> tuple[uuid.UUID, uuid.UUID]:
    t = world.tenant()
    b, digest = world.batch(t, world.domain(t), state="reconciled")
    world.champion(t)
    ev = json.dumps({"features": {"x": 1.0}, "date": "2026-01-01"})
    a = world.assessment(t, b, digest, evidence=ev)
    with connect("ns_release", db) as c, tenant_tx(c, t) as cur:
        cur.execute(
            "INSERT INTO decision (tenant_id, batch_id, verdict, reviewer, batch_version, candidate_digest,"
            " assessment_id, reviewer_subject) VALUES (%s,%s,'approve','alan',0,%s,%s,%s)",
            (t, b, digest, a, subject))
    world.admin.execute("INSERT INTO training_policy (tenant_id, label_delay) VALUES (%s, '0 seconds')", (t,))
    return t, b


def label(db: str, t: uuid.UUID, b: uuid.UUID, name: str, subject: str) -> None:
    with connect("ns_release", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_label_add(%s, 'verified_clean', 'human_check', %s, %s)", (b, name, subject))


def eligible(db: str, t: uuid.UUID, b: uuid.UUID) -> bool:
    with connect("ns_training", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT count(*) AS n FROM training_eligible WHERE batch_id = %s", (b,))
        return cur.fetchone()["n"] == 1  # type: ignore[index]


def test_a_label_by_the_approving_subject_under_another_name_is_not_eligible(db: str, world: World) -> None:
    t, b = reconciled(db, world, "sub-1")
    label(db, t, b, "alan-renamed", "sub-1")
    assert not eligible(db, t, b)


def test_a_label_by_another_subject_is_eligible(db: str, world: World) -> None:
    t, b = reconciled(db, world, "sub-1")
    label(db, t, b, "alan", "sub-2")  # the same name does not matter, the subject differs
    assert eligible(db, t, b)
