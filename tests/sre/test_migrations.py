"""SRE-04: every migration goes up and down. A round trip leaves the same schema, on a fresh database and
on one that holds data. Downgrades that drop a column keep every row. Uses its own database."""
import hashlib
import os
import uuid
from collections.abc import Iterator

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from conftest import PORT, ROOT, SECRETS, World, dsn

CFG = Config(str(ROOT / "alembic.ini"))
REVISIONS = [r.revision for r in reversed(list(ScriptDirectory.from_config(CFG).walk_revisions()))]

FINGERPRINT = """
SELECT 'col ' || table_name || '.' || column_name || ' ' || data_type || ' ' || is_nullable || ' '
       || coalesce(column_default, '') FROM information_schema.columns WHERE table_schema = 'public'
UNION ALL SELECT 'con ' || conrelid::regclass || ' ' || conname || ' ' || pg_get_constraintdef(oid)
       || ' ' || convalidated::text FROM pg_constraint WHERE connamespace = 'public'::regnamespace
UNION ALL SELECT 'idx ' || indexdef FROM pg_indexes WHERE schemaname = 'public'
UNION ALL SELECT 'pol ' || tablename || ' ' || policyname || ' ' || permissive::text || ' ' || roles::text || ' '
       || cmd || ' ' || coalesce(qual, '') || ' ' || coalesce(with_check, '') FROM pg_policies
UNION ALL SELECT 'trg ' || pg_get_triggerdef(oid) FROM pg_trigger WHERE NOT tgisinternal
UNION ALL SELECT 'fn ' || pg_get_functiondef(p.oid) || coalesce(p.proacl::text, '')
       FROM pg_proc p WHERE pronamespace = 'public'::regnamespace
UNION ALL SELECT 'rel ' || relname || ' ' || relkind::text || ' ' || relrowsecurity::text || ' ' || relforcerowsecurity::text
       || ' ' || coalesce(relacl::text, '') FROM pg_class WHERE relnamespace = 'public'::regnamespace
       AND relkind IN ('r', 'v', 'S')
UNION ALL SELECT 'col_acl ' || c.relname || '.' || a.attname || ' ' || a.attacl::text
       FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
       WHERE c.relnamespace = 'public'::regnamespace AND a.attacl IS NOT NULL
UNION ALL SELECT 'view ' || viewname || ' ' || definition FROM pg_views WHERE schemaname = 'public'
"""


@pytest.fixture
def own_db() -> Iterator[str]:
    name = "ns_m_" + uuid.uuid4().hex[:10]
    with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as adm:
        adm.execute(f'CREATE DATABASE "{name}" OWNER ns_owner')
        pw = (SECRETS / "ns_owner").read_text().strip()
        old = os.environ.get("NS_DB_URL")
        os.environ["NS_DB_URL"] = f"postgresql+psycopg://ns_owner:{pw}@127.0.0.1:{PORT}/{name}"
        yield name
        if old is None:
            os.environ.pop("NS_DB_URL", None)
        else:
            os.environ["NS_DB_URL"] = old
        adm.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def fingerprint(db: str) -> tuple[str, int]:
    with psycopg.connect(dsn("nsadmin", db)) as c:
        rows = sorted(r[0] for r in c.execute(FINGERPRINT) if "alembic_version" not in r[0])  # type: ignore[arg-type]
    return hashlib.sha256("\n".join(rows).encode()).hexdigest(), len(rows)


def version(db: str) -> str | None:
    with psycopg.connect(dsn("nsadmin", db)) as c:
        r = c.execute("SELECT version_num FROM alembic_version").fetchone()
    return r[0] if r else None


def test_the_revision_chain_is_linear_and_complete() -> None:
    assert REVISIONS[0] == "0001" and REVISIONS == sorted(REVISIONS)
    assert len(REVISIONS) == len(set(REVISIONS)) >= 8
    assert len(ScriptDirectory.from_config(CFG).get_heads()) == 1


def test_fresh_database_round_trips_one_step_at_a_time(own_db: str) -> None:
    command.upgrade(CFG, "head")
    head = fingerprint(own_db)
    assert head[1] > 200
    seen: dict[str, tuple[str, int]] = {}
    for rev, below in zip(reversed(REVISIONS), [*reversed(REVISIONS[:-1]), "base"], strict=True):
        seen[rev] = fingerprint(own_db)
        command.downgrade(CFG, "-1")
        assert version(own_db) == (None if below == "base" else below), (rev, below)
    assert fingerprint(own_db)[1] == 0, "base holds no table, function or policy of ours"
    for rev in REVISIONS:  # up again, one step at a time: each step gives the schema seen on the way down
        command.upgrade(CFG, "+1")
        assert fingerprint(own_db) == seen[rev], f"schema after {rev} differs from the first time"
    assert fingerprint(own_db) == head


def test_a_database_with_data_survives_the_last_steps_down_and_up(own_db: str) -> None:
    command.upgrade(CFG, "head")
    w = World(own_db)
    t = w.tenant()
    d = w.domain(t)
    b, digest = w.batch(t, d)
    w.assessment(t, b, digest, 0)
    before = fingerprint(own_db)
    counts = "SELECT (SELECT count(*) FROM tenant), (SELECT count(*) FROM batch), (SELECT count(*) FROM assessment)"
    assert w.row(counts) == (1, 1, 1)
    # 0006 creates the assessment table, so its downgrade drops that table with its rows (by design).
    # The later steps drop only functions, constraints and columns, and must keep every row.
    steps = [r for r in REVISIONS if r >= "0007"]
    for _ in steps:
        command.downgrade(CFG, "-1")
        assert w.row(counts) == (1, 1, 1), "downgrade lost rows"
    assert version(own_db) == REVISIONS[REVISIONS.index(steps[0]) - 1]
    command.upgrade(CFG, "head")
    assert w.row(counts) == (1, 1, 1)
    assert fingerprint(own_db) == before
