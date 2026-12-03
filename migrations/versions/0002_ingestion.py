"""Ingestion: sources, sealed manifests, parts. Additive. Migration 0001 stays unchanged."""
from alembic import op

revision = "0002"
down_revision = "0001"

TABLES = ["source", "batch_manifest", "batch_part"]


def upgrade() -> None:
    op.execute("""
CREATE TABLE source (
  tenant_id uuid NOT NULL,
  id uuid NOT NULL,
  domain_id uuid NOT NULL,
  external_id text NOT NULL,
  contract_version integer NOT NULL DEFAULT 1,
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, domain_id, external_id),
  FOREIGN KEY (tenant_id, domain_id) REFERENCES identity_domain (tenant_id, id)
);

CREATE TABLE batch_manifest (
  tenant_id uuid NOT NULL,
  batch_id uuid NOT NULL,
  domain_id uuid NOT NULL,
  source_id uuid NOT NULL,
  kind text NOT NULL CHECK (kind IN ('snapshot', 'delta')),
  source_generation integer NOT NULL CHECK (source_generation >= 1),
  from_generation integer,
  as_of timestamptz NOT NULL,
  base_generation integer NOT NULL CHECK (base_generation >= 0),
  raw_digest text NOT NULL CHECK (raw_digest ~ '^[0-9a-f]{64}$'),
  canonical_digest text NOT NULL CHECK (canonical_digest ~ '^[0-9a-f]{64}$'),
  diff_digest text NOT NULL CHECK (diff_digest ~ '^[0-9a-f]{64}$'),
  manifest_digest text NOT NULL CHECK (manifest_digest ~ '^[0-9a-f]{64}$'),
  manifest_text text NOT NULL,
  part_count integer NOT NULL CHECK (part_count >= 1),
  row_count integer NOT NULL CHECK (row_count >= 0),
  blocking_violations integer NOT NULL CHECK (blocking_violations >= 0),
  warnings integer NOT NULL CHECK (warnings >= 0),
  ingested_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, batch_id),
  UNIQUE (tenant_id, domain_id, source_id, source_generation),
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id),
  FOREIGN KEY (tenant_id, source_id) REFERENCES source (tenant_id, id),
  FOREIGN KEY (tenant_id, domain_id) REFERENCES identity_domain (tenant_id, id)
);

CREATE TABLE batch_part (
  tenant_id uuid NOT NULL,
  batch_id uuid NOT NULL,
  seq integer NOT NULL CHECK (seq >= 0),
  digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
  row_count integer NOT NULL CHECK (row_count >= 0),
  size_bytes integer NOT NULL CHECK (size_bytes >= 0),
  PRIMARY KEY (tenant_id, batch_id, seq),
  UNIQUE (tenant_id, batch_id, digest),
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id)
);

-- The manifest row must hash to its own digest, and that digest is the batch's candidate digest.
CREATE FUNCTION manifest_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE b batch%ROWTYPE;
BEGIN
  IF encode(sha256(convert_to(NEW.manifest_text, 'UTF8')), 'hex') <> NEW.manifest_digest THEN
    RAISE EXCEPTION 'manifest text does not match its digest';
  END IF;
  SELECT * INTO b FROM batch WHERE tenant_id = NEW.tenant_id AND id = NEW.batch_id;
  IF b.candidate_digest <> NEW.manifest_digest
     OR b.domain_id <> NEW.domain_id OR b.base_generation <> NEW.base_generation THEN
    RAISE EXCEPTION 'manifest does not match the batch row';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER manifest_guard BEFORE INSERT ON batch_manifest
  FOR EACH ROW EXECUTE FUNCTION manifest_guard();
CREATE TRIGGER manifest_append_only BEFORE UPDATE OR DELETE ON batch_manifest
  FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER part_append_only BEFORE UPDATE OR DELETE ON batch_part
  FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
""")
    for t in TABLES:
        op.execute(f"""
ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {t} FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON {t}
  USING (tenant_id = nullif(current_setting('app.tenant', true), '')::uuid);
""")
    op.execute("""
-- Ingestion seals. Assessment holds. Each role may move a batch only along its own edge.
CREATE POLICY ingestion_seal_only ON batch AS RESTRICTIVE FOR UPDATE TO ns_ingestion
  USING (state = 'receiving') WITH CHECK (state = 'sealed');
CREATE POLICY assessment_hold_only ON batch AS RESTRICTIVE FOR UPDATE TO ns_assessment
  USING (state IN ('sealed', 'assessing')) WITH CHECK (state IN ('assessing', 'held'));
GRANT UPDATE (state, version) ON batch TO ns_ingestion, ns_assessment;

GRANT SELECT ON source TO ns_ingestion, ns_assessment, ns_release, ns_reconciler;
GRANT SELECT, INSERT ON batch_manifest, batch_part TO ns_ingestion;
GRANT SELECT ON batch_manifest, batch_part TO ns_assessment, ns_release, ns_reconciler;
GRANT SELECT ON outbox TO ns_ingestion;  -- finds the batch released at the base generation
""")


def downgrade() -> None:
    op.execute("""
DROP TABLE batch_part, batch_manifest, source;
DROP FUNCTION manifest_guard();
DROP POLICY ingestion_seal_only ON batch;
DROP POLICY assessment_hold_only ON batch;
REVOKE UPDATE (state, version) ON batch FROM ns_ingestion, ns_assessment;
REVOKE SELECT ON outbox FROM ns_ingestion;
""")
