"""C2 (gap register): label verification and release separation both compare subject IDs.

`decision.reviewer_subject` and `training_label.verifier_subject` hold the token subject. The
recommendation row in `audit_log` already has the subject as actor and now also in `by_subject`.
Training eligibility and the decision trigger compare subjects. Old rows have no subject and
fall back to the name (`coalesce`). A new row written without a subject gets the name as subject.
"""
import sys
from pathlib import Path

from alembic import op

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sqlsrc  # noqa: E402

revision = "0012"
down_revision = "0011"

UP = """
ALTER TABLE decision ADD COLUMN reviewer_subject text;
ALTER TABLE training_label ADD COLUMN verifier_subject text;

CREATE FUNCTION subject_default() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_TABLE_NAME = 'decision' THEN NEW.reviewer_subject := coalesce(NEW.reviewer_subject, NEW.reviewer);
  ELSE NEW.verifier_subject := coalesce(NEW.verifier_subject, NEW.verifier); END IF;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION subject_default() FROM PUBLIC;
CREATE TRIGGER a_subject_default BEFORE INSERT ON decision FOR EACH ROW EXECUTE FUNCTION subject_default();
CREATE TRIGGER a_subject_default BEFORE INSERT ON training_label FOR EACH ROW EXECUTE FUNCTION subject_default();

DROP FUNCTION ns_label_add(uuid, text, text, text);
CREATE FUNCTION ns_label_add(p_batch uuid, p_status text, p_method text, p_verifier text,
                             p_verifier_subject text DEFAULT NULL) RETURNS bigint
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  INSERT INTO training_label (tenant_id, batch_id, status, method, verifier, verifier_subject)
  VALUES (ns_cur_tenant(), p_batch, p_status, p_method, p_verifier, p_verifier_subject)
  RETURNING id;
$$;
REVOKE ALL ON FUNCTION ns_label_add(uuid, text, text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_label_add(uuid, text, text, text, text) TO ns_release;

CREATE OR REPLACE VIEW training_eligible AS
SELECT DISTINCT ON (b.tenant_id, b.domain_id, a.evidence ->> 'date')
       b.tenant_id, b.id AS batch_id, a.id AS assessment_id, a.evidence -> 'features' AS features,
       a.evidence ->> 'date' AS day, b.domain_id
FROM batch b
JOIN decision d ON d.tenant_id = b.tenant_id AND d.batch_id = b.id AND d.verdict = 'approve'
JOIN assessment a ON a.tenant_id = b.tenant_id AND a.id = d.assessment_id
JOIN LATERAL (SELECT l.id, l.status, l.verifier, l.verifier_subject FROM training_label l
              WHERE l.tenant_id = b.tenant_id AND l.batch_id = b.id
              ORDER BY l.id DESC LIMIT 1) l ON true
LEFT JOIN training_policy p ON p.tenant_id = b.tenant_id
WHERE b.state = 'reconciled'
  AND l.status = 'verified_clean'
  AND coalesce(l.verifier_subject, l.verifier) <> coalesce(d.reviewer_subject, d.reviewer)
  AND now() - d.decided_at >= coalesce(p.label_delay, interval '7 days')
ORDER BY b.tenant_id, b.domain_id, a.evidence ->> 'date', d.decided_at DESC, b.id;
"""


def _bind() -> str:
    s = sqlsrc.func("0011_model_per_domain", "UP", "ns_decision_bind")
    old = "detail->>'verdict' = 'approve' AND detail->>'by' <> NEW.reviewer"
    assert old in s
    return s.replace(old, "detail->>'verdict' = 'approve'\n"
                     "      AND coalesce(detail->>'by_subject', detail->>'by')"
                     " <> coalesce(NEW.reviewer_subject, NEW.reviewer)")


def upgrade() -> None:
    op.execute(UP)
    op.execute(_bind())


def downgrade() -> None:
    op.execute(sqlsrc.func("0011_model_per_domain", "UP", "ns_decision_bind"))
    # `l.*` would copy the new column into the view again: name the old columns
    op.execute(sqlsrc.view("0011_model_per_domain", "UP", "training_eligible")
               .replace("SELECT l.*", "SELECT l.tenant_id, l.id, l.batch_id, l.status, l.method,"
                        " l.verifier, l.verified_at"))
    op.execute("DROP FUNCTION ns_label_add(uuid, text, text, text, text)")
    op.execute(sqlsrc.func("0006_review_adapt", "SQL", "ns_label_add").replace("OR REPLACE ", ""))
    op.execute("REVOKE ALL ON FUNCTION ns_label_add(uuid, text, text, text) FROM PUBLIC;"
               "GRANT EXECUTE ON FUNCTION ns_label_add(uuid, text, text, text) TO ns_release")
    op.execute("""
DROP TRIGGER a_subject_default ON decision;
DROP TRIGGER a_subject_default ON training_label;
DROP FUNCTION subject_default();
ALTER TABLE decision DROP COLUMN reviewer_subject;
ALTER TABLE training_label DROP COLUMN verifier_subject;
""")
