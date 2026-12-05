"""Safety fixes from the outside gap review (docs/review/gap-register-2026-12-05.md).

C1: the decision trigger also checks that a current recommendation from a different reviewer
exists. A caller with the release login can no longer approve by calling the kernel directly.
The check uses the reviewer name that the recommendation records ("by"). The application wrapper
keeps the stricter subject-ID check.

E5: `ns_training_cap()` gives the training login the adaptation limit of its tenant. The login has
no right on the policy table itself.

E6, E7: `training_eligible` takes the assessment that the approval names, accepts only batches
that were reconciled, and returns at most one row for each calendar day of a tenant (the most
recently decided).
"""
from alembic import op

revision = "0009"
down_revision = "0008"

UP = """
CREATE OR REPLACE FUNCTION ns_decision_bind() RETURNS trigger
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
  IF NOT EXISTS (
    SELECT 1 FROM audit_log
    WHERE tenant_id = NEW.tenant_id AND event = 'review_recommend'
      AND detail->>'batch' = NEW.batch_id::text AND (detail->>'version')::int = NEW.batch_version
      AND detail->>'digest' = NEW.candidate_digest AND (detail->>'assessment')::bigint = NEW.assessment_id
      AND detail->>'verdict' = 'approve' AND detail->>'by' <> NEW.reviewer
      AND at > now() - interval '1 hour') THEN
    RAISE EXCEPTION 'decision: no current recommendation from a different reviewer';
  END IF;
  RETURN NEW;
END $$;

CREATE FUNCTION ns_training_cap() RETURNS numeric
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT coalesce((SELECT max_adapt_fraction FROM training_policy WHERE tenant_id = ns_cur_tenant()), 0.3)
$$;
REVOKE ALL ON FUNCTION ns_training_cap() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_training_cap() TO ns_training;

CREATE OR REPLACE VIEW training_eligible AS
SELECT DISTINCT ON (b.tenant_id, a.evidence ->> 'date')
       b.tenant_id, b.id AS batch_id, a.id AS assessment_id, a.evidence -> 'features' AS features,
       a.evidence ->> 'date' AS day
FROM batch b
JOIN decision d ON d.tenant_id = b.tenant_id AND d.batch_id = b.id AND d.verdict = 'approve'
JOIN assessment a ON a.tenant_id = b.tenant_id AND a.id = d.assessment_id
JOIN LATERAL (SELECT l.* FROM training_label l
              WHERE l.tenant_id = b.tenant_id AND l.batch_id = b.id
              ORDER BY l.id DESC LIMIT 1) l ON true
LEFT JOIN training_policy p ON p.tenant_id = b.tenant_id
WHERE b.state = 'reconciled'
  AND l.status = 'verified_clean'
  AND l.verifier <> d.reviewer
  AND now() - d.decided_at >= coalesce(p.label_delay, interval '7 days')
ORDER BY b.tenant_id, a.evidence ->> 'date', d.decided_at DESC, b.id;
"""

DOWN = """
DROP FUNCTION ns_training_cap();

CREATE OR REPLACE VIEW training_eligible AS
SELECT b.tenant_id, b.id AS batch_id, a.id AS assessment_id, a.evidence -> 'features' AS features,
       a.evidence ->> 'date' AS day
FROM batch b
JOIN decision d ON d.tenant_id = b.tenant_id AND d.batch_id = b.id AND d.verdict = 'approve'
JOIN LATERAL (SELECT l.* FROM training_label l
              WHERE l.tenant_id = b.tenant_id AND l.batch_id = b.id
              ORDER BY l.id DESC LIMIT 1) l ON true
JOIN LATERAL (SELECT x.* FROM assessment x
              WHERE x.tenant_id = b.tenant_id AND x.batch_id = b.id
              ORDER BY x.id DESC LIMIT 1) a ON true
LEFT JOIN training_policy p ON p.tenant_id = b.tenant_id
WHERE b.state IN ('approved', 'publishing', 'reconciled')
  AND l.status = 'verified_clean'
  AND l.verifier <> d.reviewer
  AND now() - d.decided_at >= coalesce(p.label_delay, interval '7 days');

CREATE OR REPLACE FUNCTION ns_decision_bind() RETURNS trigger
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
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
