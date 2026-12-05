"""B8 (gap register): `ns_assessment_current` reads `batch.state`.

An assessment counts as current only while its batch is `held` and it is the newest assessment of
that batch version. `recommend` and `approve` both go through this function, so neither accepts a
non-held batch or an older assessment any more.
"""
import sys
from pathlib import Path

from alembic import op

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sqlsrc  # noqa: E402

revision = "0013"
down_revision = "0012"

UP = """
CREATE OR REPLACE FUNCTION ns_assessment_current(p_assessment bigint, p_batch uuid, p_version integer,
                                                 p_digest text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT EXISTS (
    SELECT 1 FROM assessment a
    JOIN batch b ON b.id = a.batch_id AND b.tenant_id = a.tenant_id
    JOIN model_pointer p ON p.champion_id = a.model_id AND p.domain_id = b.domain_id
    JOIN model_artifact m ON m.id = a.model_id
    WHERE a.id = p_assessment AND a.batch_id = p_batch AND a.batch_version = p_version
      AND a.candidate_digest = p_digest AND a.policy_version = m.policy_version
      AND a.feature_version = m.feature_version
      AND b.state = 'held' AND b.version = p_version AND b.candidate_digest = p_digest
      AND a.id = (SELECT max(x.id) FROM assessment x
                  WHERE x.batch_id = a.batch_id AND x.batch_version = a.batch_version));
$$;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(sqlsrc.func("0006_review_adapt", "SQL", "ns_assessment_current"))
