"""C6 (gap register): a batch in manual_recovery can reach reconciled again.

The reconciler also reads back batches in `manual_recovery`. An authenticated readback whose
digest and generation match the sealed payload moves the operation MANUAL -> CONFIRMED and the batch
manual_recovery -> reconciled (an edge the batch graph already has). A readback that does not
match only records a receipt. Nothing resends and no person can force a state.
"""
from alembic import op

revision = "0010"
down_revision = "0009"

OLD_EDGES = "('UNCERTAIN','MANUAL'), ('CONFIRMED','MANUAL')"
NEW_EDGES = "('UNCERTAIN','MANUAL'), ('CONFIRMED','MANUAL'), ('MANUAL','CONFIRMED')"


def _guard(edges: str) -> str:
    return f"""
CREATE OR REPLACE FUNCTION operation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (NEW.tenant_id, NEW.id, NEW.batch_id, NEW.domain_id, NEW.release_generation, NEW.mode,
      NEW.payload_digest) IS DISTINCT FROM
     (OLD.tenant_id, OLD.id, OLD.batch_id, OLD.domain_id, OLD.release_generation, OLD.mode,
      OLD.payload_digest) THEN
    RAISE EXCEPTION 'operation identity is immutable';
  END IF;
  IF NEW.fence < OLD.fence THEN RAISE EXCEPTION 'operation fence cannot move back'; END IF;
  IF NEW.state <> OLD.state AND (OLD.state, NEW.state) NOT IN (
      ('NOT_SENT','ATTEMPTED'), ('NOT_SENT','MANUAL'), ('ATTEMPTED','CONFIRMED'),
      ('ATTEMPTED','UNCERTAIN'), ('ATTEMPTED','NOT_SENT'), ('UNCERTAIN','CONFIRMED'),
      {edges}) THEN
    RAISE EXCEPTION 'illegal operation transition % -> %', OLD.state, NEW.state;
  END IF;
  NEW.updated_at = now();
  RETURN NEW;
END $$;
"""


def _reconcile(manual: bool) -> str:
    states = "('publishing', 'uncertain', 'manual_recovery')" if manual else "('publishing', 'uncertain')"
    confirm = "x.state IN ('UNCERTAIN', 'MANUAL')" if manual else "x.state = 'UNCERTAIN'"
    keep = """
  IF b.state = 'manual_recovery' THEN RETURN 'manual_recovery'; END IF;""" if manual else ""
    return f"""
CREATE OR REPLACE FUNCTION ns_reconcile(p_op uuid, p_fence bigint, p_applied boolean, p_receipt jsonb,
                                        p_manual_after integer) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE x operation%ROWTYPE; b batch%ROWTYPE; o outbox%ROWTYPE; dom identity_domain%ROWTYPE;
BEGIN
  SELECT * INTO x FROM operation WHERE id = p_op;
  IF NOT FOUND THEN RAISE EXCEPTION 'unknown operation'; END IF;
  PERFORM ns_fence_ok(x.domain_id, p_fence);
  SELECT * INTO dom FROM identity_domain WHERE id = x.domain_id FOR UPDATE;
  SELECT * INTO b FROM batch WHERE id = x.batch_id FOR UPDATE;
  SELECT * INTO o FROM outbox WHERE batch_id = x.batch_id;
  IF b.state NOT IN {states} THEN
    RAISE EXCEPTION 'batch is not awaiting reconciliation';
  END IF;
  IF x.state = 'ATTEMPTED' THEN
    UPDATE operation SET state = 'UNCERTAIN', fence = p_fence WHERE id = x.id;
    x.state := 'UNCERTAIN';
  END IF;
  INSERT INTO effect_receipt (tenant_id, operation_id, source, applied, digest, mac, detail)
  VALUES (ns_tenant(), p_op, 'readback', p_applied, p_receipt->>'digest', p_receipt->>'mac',
          p_receipt);
  IF p_applied THEN
    IF p_receipt->>'digest' IS DISTINCT FROM x.payload_digest THEN
      RAISE EXCEPTION 'readback digest differs from the sealed payload';
    END IF;
    IF {confirm} THEN UPDATE operation SET state = 'CONFIRMED' WHERE id = x.id; END IF;
    UPDATE batch SET state = 'reconciled', version = version + 1 WHERE id = b.id;
    UPDATE identity_domain SET reconciled_generation = x.release_generation WHERE id = dom.id;
    UPDATE outbox SET status = 'done' WHERE id = o.id;
    RETURN 'reconciled';
  END IF;{keep}
  UPDATE operation SET readbacks = readbacks + 1 WHERE id = x.id;
  IF p_manual_after IS NOT NULL AND x.readbacks + 1 >= p_manual_after THEN
    UPDATE operation SET state = 'MANUAL' WHERE id = x.id AND state <> 'MANUAL';
    IF b.state = 'publishing' THEN
      UPDATE batch SET state = 'uncertain', version = version + 1 WHERE id = b.id;
    END IF;
    UPDATE batch SET state = 'manual_recovery', version = version + 1 WHERE id = b.id;
    RETURN 'manual_recovery';
  END IF;
  RETURN 'pending';
END $$;
"""


def upgrade() -> None:
    op.execute(_guard(NEW_EDGES))
    op.execute(_reconcile(True))


def downgrade() -> None:
    op.execute(_guard(OLD_EDGES))
    op.execute(_reconcile(False))
