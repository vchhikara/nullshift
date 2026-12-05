"""A1, A2, A4 (gap register, ADR-0015): saved scoring state per identity domain.

`scoring_state` holds one digest per advance. The bytes live in the artifact store. A row is
added only for a batch that `training_eligible` accepts (reconciled, labelled verified clean by
another person, label delay passed), or once as the warm-up of a domain that has no state.
The new row must name the current latest state as its previous one, so two advances cannot fork.
"""
from alembic import op

revision = "0017"
down_revision = "0016"

SQL = """
CREATE TABLE scoring_state (
  tenant_id uuid NOT NULL,
  id bigint GENERATED ALWAYS AS IDENTITY,
  domain_id uuid NOT NULL,
  batch_id uuid,
  state_digest text NOT NULL CHECK (state_digest ~ '^[0-9a-f]{64}$'),
  prev_digest text,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, domain_id) REFERENCES identity_domain (tenant_id, id),
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id)
);
CREATE UNIQUE INDEX scoring_state_batch ON scoring_state (tenant_id, batch_id) WHERE batch_id IS NOT NULL;
CREATE TRIGGER scoring_state_append_only BEFORE UPDATE OR DELETE ON scoring_state
  FOR EACH ROW EXECUTE FUNCTION append_only_guard();
ALTER TABLE scoring_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE scoring_state FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON scoring_state
  USING (tenant_id = nullif(current_setting('app.tenant', true), '')::uuid);

CREATE FUNCTION ns_scoring_state_add(p_domain uuid, p_batch uuid, p_state text, p_prev text) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE latest text; new_id bigint;
BEGIN
  PERFORM 1 FROM identity_domain WHERE id = p_domain FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'scoring_state: unknown domain'; END IF;
  SELECT state_digest INTO latest FROM scoring_state WHERE domain_id = p_domain ORDER BY id DESC LIMIT 1;
  IF latest IS DISTINCT FROM p_prev THEN RAISE EXCEPTION 'scoring_state: stale previous state'; END IF;
  IF p_batch IS NULL THEN
    IF latest IS NOT NULL THEN RAISE EXCEPTION 'scoring_state: warm-up only for a domain without state'; END IF;
  ELSIF NOT EXISTS (SELECT 1 FROM training_eligible e JOIN batch b ON b.id = e.batch_id
                    WHERE e.batch_id = p_batch AND e.tenant_id = ns_cur_tenant()
                      AND b.domain_id = p_domain AND b.state = 'reconciled') THEN
    RAISE EXCEPTION 'scoring_state: batch is not reconciled and verified clean';
  END IF;
  INSERT INTO scoring_state (tenant_id, domain_id, batch_id, state_digest, prev_digest)
  VALUES (ns_cur_tenant(), p_domain, p_batch, p_state, p_prev) RETURNING id INTO new_id;
  RETURN new_id;
END $$;
REVOKE ALL ON FUNCTION ns_scoring_state_add(uuid, uuid, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_scoring_state_add(uuid, uuid, text, text) TO ns_assessment;
GRANT SELECT ON scoring_state TO ns_assessment;
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    op.execute("DROP FUNCTION ns_scoring_state_add(uuid, uuid, text, text); DROP TABLE scoring_state;")
