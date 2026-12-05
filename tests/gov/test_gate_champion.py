"""E9: promote refuses a model whose gate compared it with a model that is no longer the champion."""
import uuid

import psycopg
import pytest

from conftest import World, connect
from nullshift.control.release import tenant_tx


def gate(db: str, t: uuid.UUID, m: uuid.UUID, champion: uuid.UUID | None, passed: bool = True) -> None:
    with connect("ns_assessment", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_model_gate(%s, %s, %s, %s)", (m, passed, "a" * 64, champion))


def promote(db: str, t: uuid.UUID, m: uuid.UUID, gen: int) -> int:
    with connect("ns_release", db) as c, tenant_tx(c, t) as cur:
        cur.execute("SELECT ns_model_promote(%s, %s, 'mia') AS g", (m, gen))
        return int(cur.fetchone()["g"])  # type: ignore[index]


def test_promote_works_when_the_gate_named_the_current_champion(db: str, world: World) -> None:
    t = world.tenant()
    world.domain(t)
    m1, c = world.champion(t), world.model(t)
    gate(db, t, c, m1)
    assert promote(db, t, c, 1) == 2


def test_promote_refuses_a_gate_made_against_an_older_champion(db: str, world: World) -> None:
    t = world.tenant()
    world.domain(t)
    m1, a, b = world.champion(t), world.model(t), world.model(t)
    gate(db, t, a, m1)
    gate(db, t, b, m1)
    assert promote(db, t, a, 1) == 2  # b was compared with m1, and m1 is no longer champion
    with pytest.raises(psycopg.Error, match="no longer champion"):
        promote(db, t, b, 2)
    assert world.row("SELECT champion_id FROM model_pointer WHERE tenant_id=%s", t) == (a,)


def test_a_passing_gate_must_name_a_champion(db: str, world: World) -> None:
    t = world.tenant()
    world.domain(t)
    world.champion(t)
    with pytest.raises(psycopg.Error, match="must name the champion"):
        gate(db, t, world.model(t), None)
