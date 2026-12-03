"""A batch approval names its assessment and the model that was champion at commit time.

The trigger locks the tenant model pointer `FOR SHARE`. Promote, rollback and freeze lock it
`FOR UPDATE`, so a promotion cannot commit between the check and the decision commit.
"""
from alembic import op

revision = "0007"
down_revision = "0006"

SQL = """
ALTER TABLE decision ADD COLUMN assessment_id bigint;
ALTER TABLE decision ADD FOREIGN KEY (tenant_id, assessment_id) REFERENCES assessment (tenant_id, id);
-- NOT VALID: decisions made before this migration have no assessment. New rows must have one.
ALTER TABLE decision ADD CONSTRAINT approve_names_assessment
  CHECK (verdict <> 'approve' OR assessment_id IS NOT NULL) NOT VALID;

CREATE FUNCTION ns_decision_bind() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE champion uuid; a assessment%ROWTYPE; m model_artifact%ROWTYPE;
BEGIN
  IF NEW.verdict <> 'approve' THEN RETURN NEW; END IF;
  SELECT champion_id INTO champion FROM model_pointer WHERE tenant_id = NEW.tenant_id FOR SHARE;
  IF NOT FOUND THEN RAISE EXCEPTION 'decision: no champion model'; END IF;
  SELECT * INTO a FROM assessment WHERE tenant_id = NEW.tenant_id AND id = NEW.assessment_id;
  IF NOT FOUND OR a.batch_id <> NEW.batch_id OR a.batch_version <> NEW.batch_version
     OR a.candidate_digest <> NEW.candidate_digest OR a.model_id <> champion THEN
    RAISE EXCEPTION 'decision: assessment does not match the batch or the current champion model';
  END IF;
  SELECT * INTO m FROM model_artifact WHERE tenant_id = NEW.tenant_id AND id = champion;
  IF a.feature_version <> m.feature_version OR a.policy_version <> m.policy_version THEN
    RAISE EXCEPTION 'decision: assessment feature or policy version differs from the champion';
  END IF;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION ns_decision_bind() FROM PUBLIC;
CREATE TRIGGER decision_bind BEFORE INSERT ON decision
  FOR EACH ROW EXECUTE FUNCTION ns_decision_bind();
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    op.execute("""
DROP TRIGGER decision_bind ON decision;
DROP FUNCTION ns_decision_bind();
ALTER TABLE decision DROP CONSTRAINT approve_names_assessment;
ALTER TABLE decision DROP COLUMN assessment_id;
""")
