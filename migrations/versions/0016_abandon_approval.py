"""C5 (gap register, ADR-0016): abandon an approval that never reached the target.

Three things change together: the outbox key becomes a partial unique index that ignores abandoned
rows, `domain_guard` lets the approved pointer go back by one only for an abandoned outbox row, and
the batch graph gets the edge approved -> abandoned. Only `ns_release_abandon` does the move.
"""
import sys
from pathlib import Path

from alembic import op

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sqlsrc  # noqa: E402

revision = "0016"
down_revision = "0015"

STATES = sqlsrc.mod("0001_control_plane").STATES
TRANSITIONS = sqlsrc.mod("0001_control_plane").TRANSITIONS


def _guard(transitions: list[tuple[str, str]]) -> str:
    pairs = ", ".join(f"('{a}','{b}')" for a, b in transitions)
    return f"""
CREATE OR REPLACE FUNCTION batch_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (NEW.tenant_id, NEW.id, NEW.domain_id, NEW.base_generation, NEW.candidate_digest)
     IS DISTINCT FROM
     (OLD.tenant_id, OLD.id, OLD.domain_id, OLD.base_generation, OLD.candidate_digest) THEN
    RAISE EXCEPTION 'batch identity fields are immutable';
  END IF;
  IF NEW.version <> OLD.version + 1 THEN
    RAISE EXCEPTION 'batch version must advance by one';
  END IF;
  IF (OLD.state, NEW.state) NOT IN ({pairs}) THEN
    RAISE EXCEPTION 'illegal batch transition % -> %', OLD.state, NEW.state;
  END IF;
  RETURN NEW;
END $$;
"""


def _states(states: tuple[str, ...]) -> str:
    return "state IN (" + ", ".join(f"'{s}'" for s in states) + ")"


UP = f"""
ALTER TABLE batch DROP CONSTRAINT batch_state_check;
ALTER TABLE batch ADD CONSTRAINT batch_state_check CHECK ({_states((*STATES, "abandoned"))});
ALTER TABLE outbox DROP CONSTRAINT outbox_status_check;
ALTER TABLE outbox ADD CONSTRAINT outbox_status_check
  CHECK (status IN ('pending', 'dispatching', 'done', 'abandoned'));
ALTER TABLE outbox DROP CONSTRAINT outbox_tenant_id_domain_id_release_generation_key;
CREATE UNIQUE INDEX outbox_one_release_per_generation
  ON outbox (tenant_id, domain_id, release_generation) WHERE status <> 'abandoned';

CREATE OR REPLACE FUNCTION domain_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (NEW.tenant_id, NEW.id) IS DISTINCT FROM (OLD.tenant_id, OLD.id) THEN
    RAISE EXCEPTION 'domain key is immutable';
  END IF;
  IF NEW.approved_generation = OLD.approved_generation - 1 THEN
    -- back by one: only for an abandoned release of exactly the old generation (ADR-0016)
    IF NOT EXISTS (SELECT 1 FROM outbox WHERE tenant_id = OLD.tenant_id AND domain_id = OLD.id
                   AND release_generation = OLD.approved_generation AND status = 'abandoned') THEN
      RAISE EXCEPTION 'approved generation moves back only for an abandoned release';
    END IF;
  ELSIF NEW.approved_generation NOT IN (OLD.approved_generation, OLD.approved_generation + 1) THEN
    RAISE EXCEPTION 'approved generation must stay or advance by one';
  END IF;
  IF NEW.reconciled_generation < OLD.reconciled_generation THEN
    RAISE EXCEPTION 'reconciled generation cannot move back';
  END IF;
  RETURN NEW;
END $$;

CREATE FUNCTION ns_release_abandon(p_batch uuid, p_actor text) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE b batch%ROWTYPE; dom identity_domain%ROWTYPE; o outbox%ROWTYPE; stopped boolean;
BEGIN
  SELECT * INTO b FROM batch WHERE id = p_batch;
  IF NOT FOUND THEN RAISE EXCEPTION 'abandon: unknown batch'; END IF;
  SELECT * INTO dom FROM identity_domain WHERE id = b.domain_id FOR UPDATE;
  SELECT * INTO b FROM batch WHERE id = p_batch FOR UPDATE;
  SELECT * INTO o FROM outbox WHERE batch_id = p_batch;
  IF b.state <> 'approved' OR NOT FOUND OR o.status <> 'pending' THEN
    RAISE EXCEPTION 'abandon: the release is not waiting for first exposure';
  END IF;
  IF EXISTS (SELECT 1 FROM operation WHERE batch_id = p_batch)
     OR EXISTS (SELECT 1 FROM generation_activation WHERE batch_id = p_batch) THEN
    RAISE EXCEPTION 'abandon: the release was exposed';
  END IF;
  IF dom.approved_generation <> o.release_generation THEN
    RAISE EXCEPTION 'abandon: this is not the newest release of the domain';
  END IF;
  stopped := EXISTS (SELECT 1 FROM release_stop WHERE batch_id = p_batch);
  IF NOT stopped AND o.expires_at > now() THEN
    RAISE EXCEPTION 'abandon: the approval has not expired and is not stopped';
  END IF;
  UPDATE outbox SET status = 'abandoned' WHERE id = o.id;
  UPDATE batch SET state = 'abandoned', version = version + 1 WHERE id = p_batch;
  UPDATE identity_domain SET approved_generation = o.release_generation - 1 WHERE id = dom.id;
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (b.tenant_id, p_actor, 'release_abandon',
          jsonb_build_object('batch', p_batch, 'generation', o.release_generation,
                             'why', CASE WHEN stopped THEN 'stopped' ELSE 'expired' END));
  RETURN o.release_generation - 1;
END $$;
REVOKE ALL ON FUNCTION ns_release_abandon(uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_release_abandon(uuid, text) TO ns_release;
"""


def upgrade() -> None:
    op.execute(UP)
    op.execute(_guard([*TRANSITIONS, ("approved", "abandoned")]))


def downgrade() -> None:
    op.execute(_guard(TRANSITIONS))
    op.execute("DROP FUNCTION ns_release_abandon(uuid, text)")
    op.execute("""
CREATE OR REPLACE FUNCTION domain_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (NEW.tenant_id, NEW.id) IS DISTINCT FROM (OLD.tenant_id, OLD.id) THEN
    RAISE EXCEPTION 'domain key is immutable';
  END IF;
  IF NEW.approved_generation NOT IN (OLD.approved_generation, OLD.approved_generation + 1) THEN
    RAISE EXCEPTION 'approved generation must stay or advance by one';
  END IF;
  IF NEW.reconciled_generation < OLD.reconciled_generation THEN
    RAISE EXCEPTION 'reconciled generation cannot move back';
  END IF;
  RETURN NEW;
END $$;
DROP INDEX outbox_one_release_per_generation;
ALTER TABLE outbox ADD CONSTRAINT outbox_tenant_id_domain_id_release_generation_key
  UNIQUE (tenant_id, domain_id, release_generation);
ALTER TABLE outbox DROP CONSTRAINT outbox_status_check;
ALTER TABLE outbox ADD CONSTRAINT outbox_status_check CHECK (status IN ('pending', 'dispatching', 'done'));
ALTER TABLE batch DROP CONSTRAINT batch_state_check;
""" + f"ALTER TABLE batch ADD CONSTRAINT batch_state_check CHECK ({_states(STATES)});")
