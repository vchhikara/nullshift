"""Fault family on a fault label and on a rejected batch, and a read function for the selection report.

`training_label.fault_family` and `decision.fault_family` hold a short snake_case family name
(for example `privileged_exposure`). Only a `verified_fault` label and a `reject` decision may carry one.
The family never reaches the detector: it is used only to compare models per family (OPSML-03).
`ns_selection_report_latest()` returns the newest `selection_report` audit event of the tenant.
The caller (`nullshift.training.selection`) checks the model_approver role before it calls it.
"""
from alembic import op

revision = "0019"
down_revision = "0018"

SQL = """
ALTER TABLE training_label ADD COLUMN fault_family text
  CHECK (fault_family IS NULL OR (status = 'verified_fault' AND fault_family ~ '^[a-z][a-z0-9_]{0,39}$'));
ALTER TABLE decision ADD COLUMN fault_family text
  CHECK (fault_family IS NULL OR (verdict = 'reject' AND fault_family ~ '^[a-z][a-z0-9_]{0,39}$'));

DROP FUNCTION ns_label_add(uuid, text, text, text, text);
CREATE FUNCTION ns_label_add(p_batch uuid, p_status text, p_method text, p_verifier text,
                             p_verifier_subject text DEFAULT NULL, p_family text DEFAULT NULL) RETURNS bigint
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  INSERT INTO training_label (tenant_id, batch_id, status, method, verifier, verifier_subject, fault_family)
  VALUES (ns_cur_tenant(), p_batch, p_status, p_method, p_verifier, p_verifier_subject, p_family)
  RETURNING id;
$$;
REVOKE ALL ON FUNCTION ns_label_add(uuid, text, text, text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_label_add(uuid, text, text, text, text, text) TO ns_release;

CREATE FUNCTION ns_selection_report_latest() RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT detail FROM audit_log WHERE tenant_id = ns_cur_tenant() AND event = 'selection_report'
  ORDER BY id DESC LIMIT 1;
$$;
REVOKE ALL ON FUNCTION ns_selection_report_latest() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_selection_report_latest() TO ns_release;
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    op.execute("DROP FUNCTION ns_selection_report_latest()")
    op.execute("DROP FUNCTION ns_label_add(uuid, text, text, text, text, text)")
    op.execute("""CREATE FUNCTION ns_label_add(p_batch uuid, p_status text, p_method text, p_verifier text,
                             p_verifier_subject text DEFAULT NULL) RETURNS bigint
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  INSERT INTO training_label (tenant_id, batch_id, status, method, verifier, verifier_subject)
  VALUES (ns_cur_tenant(), p_batch, p_status, p_method, p_verifier, p_verifier_subject)
  RETURNING id;
$$""")
    op.execute("REVOKE ALL ON FUNCTION ns_label_add(uuid, text, text, text, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION ns_label_add(uuid, text, text, text, text) TO ns_release")
    op.execute("ALTER TABLE decision DROP COLUMN fault_family")
    op.execute("ALTER TABLE training_label DROP COLUMN fault_family")
