"""C4 (gap register, ADR-0012 points 8 to 11): a revoke-only stop of a release.

`ns_revoker` (a login made by pg.sh) may only call `ns_release_stop`. The stop is
one append-only row. Triggers refuse every step that starts a send for a stopped batch.
"""
from alembic import op

revision = "0015"
down_revision = "0014"

UP = """
CREATE TABLE release_stop (
  tenant_id uuid NOT NULL,
  batch_id uuid NOT NULL,
  actor text NOT NULL,
  reason text NOT NULL CHECK (length(reason) > 0),
  at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, batch_id),
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id)
);
ALTER TABLE release_stop ENABLE ROW LEVEL SECURITY;
ALTER TABLE release_stop FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON release_stop
  USING (tenant_id = nullif(current_setting('app.tenant', true), '')::uuid);
CREATE TRIGGER release_stop_append_only BEFORE UPDATE OR DELETE ON release_stop
  FOR EACH ROW EXECUTE FUNCTION append_only_guard();
GRANT SELECT ON release_stop TO ns_release, ns_publisher, ns_reconciler, ns_gateway;

CREATE FUNCTION ns_release_stop(p_batch uuid, p_reason text, p_actor text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE b batch%ROWTYPE;
BEGIN
  SELECT * INTO b FROM batch WHERE id = p_batch FOR UPDATE;
  IF NOT FOUND OR b.state NOT IN ('approved', 'publishing', 'uncertain') THEN
    RAISE EXCEPTION 'stop: batch is not a release in flight';
  END IF;
  INSERT INTO release_stop (tenant_id, batch_id, actor, reason)
  VALUES (b.tenant_id, p_batch, p_actor, p_reason);
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (b.tenant_id, p_actor, 'release_stop',
          jsonb_build_object('batch', p_batch, 'reason', p_reason, 'class', 'revocation'));
END $$;
REVOKE ALL ON FUNCTION ns_release_stop(uuid, text, text) FROM PUBLIC;
-- The login `ns_revoker` is created by scripts/pg/pg.sh (the migration login cannot create roles).
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ns_revoker') THEN
    GRANT EXECUTE ON FUNCTION ns_release_stop(uuid, text, text) TO ns_revoker;
  ELSE
    RAISE NOTICE 'role ns_revoker does not exist: nobody can call ns_release_stop yet';
  END IF;
END $$;

-- No send may start for a stopped batch: first exposure (push claim and pull activation) and every attempt.
CREATE FUNCTION stop_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE b uuid; starts boolean;
BEGIN
  IF TG_TABLE_NAME = 'batch' THEN
    b := NEW.id; starts := OLD.state = 'approved' AND NEW.state = 'publishing';
  ELSE
    b := NEW.batch_id; starts := OLD.state = 'NOT_SENT' AND NEW.state = 'ATTEMPTED';
  END IF;
  IF starts AND EXISTS (SELECT 1 FROM release_stop WHERE tenant_id = NEW.tenant_id AND batch_id = b) THEN
    RAISE EXCEPTION 'release is stopped';
  END IF;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION stop_guard() FROM PUBLIC;
CREATE TRIGGER stop_guard BEFORE UPDATE ON batch FOR EACH ROW EXECUTE FUNCTION stop_guard();
CREATE TRIGGER stop_guard BEFORE UPDATE ON operation FOR EACH ROW EXECUTE FUNCTION stop_guard();
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("""
DROP TRIGGER stop_guard ON batch;
DROP TRIGGER stop_guard ON operation;
DROP FUNCTION stop_guard(), ns_release_stop(uuid, text, text);
DROP TABLE release_stop;
""")
