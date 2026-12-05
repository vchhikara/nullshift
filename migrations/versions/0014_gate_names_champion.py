"""E9 (gap register): promote checks the champion named in the gate report.

`ns_model_gate` stores the champion the shadow comparison ran against (`gate_champion`). A passing
gate must name one. `ns_model_promote` refuses when that champion is not the champion now, because
the model was compared with a model that is no longer in service. Rows without a gate digest
(fixtures that never ran a gate) are not checked.
"""
import sys
from pathlib import Path

from alembic import op

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sqlsrc  # noqa: E402

revision = "0014"
down_revision = "0013"

UP = """
ALTER TABLE model_artifact ADD COLUMN gate_champion uuid;

DROP FUNCTION ns_model_gate(uuid, boolean, text);
CREATE FUNCTION ns_model_gate(p_model uuid, p_passed boolean, p_gate_digest text,
                              p_champion uuid DEFAULT NULL) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  IF p_passed AND p_champion IS NULL THEN RAISE EXCEPTION 'gate: the report must name the champion'; END IF;
  UPDATE model_artifact SET state = CASE WHEN p_passed THEN 'shadow_passed' ELSE 'shadow_failed' END,
                            gate_digest = p_gate_digest, gate_champion = p_champion
  WHERE id = p_model AND state = 'candidate';
  IF NOT FOUND THEN RAISE EXCEPTION 'model is not a candidate'; END IF;
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (ns_cur_tenant(), session_user, 'model_gate',
          jsonb_build_object('model', p_model, 'passed', p_passed, 'gate', p_gate_digest,
                             'champion', p_champion));
END $$;
REVOKE ALL ON FUNCTION ns_model_gate(uuid, boolean, text, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_model_gate(uuid, boolean, text, uuid) TO ns_assessment;
"""


def _promote() -> str:
    s = sqlsrc.func("0011_model_per_domain", "UP", "ns_model_promote")
    old = "  IF m.proposer = p_actor THEN RAISE EXCEPTION 'proposer cannot promote'; END IF;\n"
    assert old in s
    return s.replace(old, old + "  IF m.gate_digest IS NOT NULL AND m.gate_champion IS DISTINCT FROM ptr.champion_id THEN\n"
                     "    RAISE EXCEPTION 'the gate compared this model with a model that is no longer champion';\n"
                     "  END IF;\n")


def upgrade() -> None:
    op.execute(UP)
    op.execute(_promote())


def downgrade() -> None:
    op.execute(sqlsrc.func("0011_model_per_domain", "UP", "ns_model_promote"))
    op.execute("DROP FUNCTION ns_model_gate(uuid, boolean, text, uuid)")
    op.execute(sqlsrc.func("0006_review_adapt", "SQL", "ns_model_gate").replace("OR REPLACE ", ""))
    op.execute("REVOKE ALL ON FUNCTION ns_model_gate(uuid, boolean, text) FROM PUBLIC;"
               "GRANT EXECUTE ON FUNCTION ns_model_gate(uuid, boolean, text) TO ns_assessment")
    op.execute("ALTER TABLE model_artifact DROP COLUMN gate_champion")
