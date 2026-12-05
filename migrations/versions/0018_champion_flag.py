"""E11 (gap register): a label that changes after a promotion flags the champion.

`champion_flag` holds one row per (champion, pointer generation, batch) whose clean label was
withdrawn after the promotion while its day sits in the champion's training rows. The row is
append-only. It is open while the pointer still names that champion at that generation. A new
promotion or a rollback closes it without any update. An alert reads the open rows.
"""
from alembic import op

revision = "0018"
down_revision = "0017"

SQL = """
CREATE TABLE champion_flag (
  tenant_id uuid NOT NULL,
  id bigint GENERATED ALWAYS AS IDENTITY,
  domain_id uuid NOT NULL,
  champion_id uuid NOT NULL,
  generation integer NOT NULL,
  batch_id uuid NOT NULL,
  day text NOT NULL,
  new_status text NOT NULL,
  action text NOT NULL DEFAULT 'refit_or_rollback' CHECK (action = 'refit_or_rollback'),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, domain_id, champion_id, generation, batch_id),
  FOREIGN KEY (tenant_id, domain_id) REFERENCES identity_domain (tenant_id, id),
  FOREIGN KEY (tenant_id, champion_id) REFERENCES model_artifact (tenant_id, id),
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id)
);
CREATE TRIGGER champion_flag_append_only BEFORE UPDATE OR DELETE ON champion_flag
  FOR EACH ROW EXECUTE FUNCTION append_only_guard();
ALTER TABLE champion_flag ENABLE ROW LEVEL SECURITY;
ALTER TABLE champion_flag FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON champion_flag
  USING (tenant_id = nullif(current_setting('app.tenant', true), '')::uuid);
GRANT SELECT, INSERT ON champion_flag TO ns_assessment;
GRANT SELECT ON champion_flag TO ns_release;
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    op.execute("DROP TABLE champion_flag")
