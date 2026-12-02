-- PostgreSQL conceptual migration template; NOT executed or production complete.
-- All UUIDs assigned by application; tenant scope from authenticated service context.
-- RLS/grants/service identities, triggers, signature/quorum validation, migrations,
-- lease/reconciliation transactions and external audit retention must be implemented/tested.
BEGIN;
CREATE TABLE tenant (tenant_id uuid PRIMARY KEY, name text NOT NULL);
CREATE TABLE source_stream (
 tenant_id uuid NOT NULL REFERENCES tenant, source_id text NOT NULL,
 reconciled_seq bigint NOT NULL DEFAULT 0 CHECK (reconciled_seq>=0),
 base_version text NOT NULL, fence bigint NOT NULL DEFAULT 0,
 PRIMARY KEY(tenant_id,source_id)
);
CREATE TABLE artifact (
 tenant_id uuid NOT NULL REFERENCES tenant, artifact_id uuid NOT NULL,
 object_key text NOT NULL, sha256 text NOT NULL CHECK(sha256 ~ '^[0-9a-f]{64}$'),
 byte_size bigint NOT NULL CHECK(byte_size>=0), created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,artifact_id)
);
CREATE TABLE batch (
 tenant_id uuid NOT NULL, batch_id uuid NOT NULL, source_id text NOT NULL,
 source_seq bigint NOT NULL CHECK(source_seq>0), artifact_id uuid NOT NULL,
 canonical_sha256 text NOT NULL CHECK(canonical_sha256 ~ '^[0-9a-f]{64}$'),
 base_version text NOT NULL, mapping_version text NOT NULL, state text NOT NULL CHECK(state IN
 ('RECEIVING','HOLD_INCOMPLETE','STAGED','INVALID','VALIDATED','HOLD','ASSESSED_PASS','QUARANTINED','APPROVED_PENDING_RELEASE','REJECTED','RELEASE_AUTHORIZED','APPLYING','APPLIED','PARTIAL','UNKNOWN','REMEDIATION','RESOLVED')),
 row_version bigint NOT NULL DEFAULT 0, submitted_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,batch_id), UNIQUE(tenant_id,source_id,source_seq),
 FOREIGN KEY(tenant_id,source_id) REFERENCES source_stream, FOREIGN KEY(tenant_id,artifact_id) REFERENCES artifact
);
CREATE TABLE model_version (
 tenant_id uuid NOT NULL REFERENCES tenant, model_id text NOT NULL, version text NOT NULL,
 artifact_id uuid NOT NULL, dataset_sha256 text NOT NULL, feature_schema_sha256 text NOT NULL,
 train_cutoff timestamptz NOT NULL, calibration_ref text NOT NULL, approved_at timestamptz, expires_at timestamptz,
 PRIMARY KEY(tenant_id,model_id,version), FOREIGN KEY(tenant_id,artifact_id) REFERENCES artifact
);
CREATE TABLE assessment (
 tenant_id uuid NOT NULL, assessment_id uuid NOT NULL, batch_id uuid NOT NULL,
 batch_sha256 text NOT NULL, base_version text NOT NULL, model_id text NOT NULL, model_version text NOT NULL,
 policy_version text NOT NULL, target_base_version text NOT NULL, assessment_sha256 text NOT NULL,
 anomaly_rank numeric CHECK(anomaly_rank BETWEEN 0 AND 1), evidence_quality text NOT NULL,
 impact jsonb NOT NULL, reasons jsonb NOT NULL, signature text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,assessment_id), UNIQUE(tenant_id,assessment_id,batch_id), FOREIGN KEY(tenant_id,batch_id) REFERENCES batch,
 FOREIGN KEY(tenant_id,model_id,model_version) REFERENCES model_version
);
CREATE TABLE review (
 tenant_id uuid NOT NULL, review_id uuid NOT NULL, assessment_id uuid NOT NULL,
 actor_principal text NOT NULL, role_at_review text NOT NULL, decision text NOT NULL CHECK(decision IN ('APPROVE','REJECT','REQUEST_EVIDENCE')),
 plan_sha256 text NOT NULL, reason text NOT NULL, evidence_ref text NOT NULL,
 expires_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,review_id), UNIQUE(tenant_id,assessment_id,actor_principal),
 FOREIGN KEY(tenant_id,assessment_id) REFERENCES assessment
);
CREATE TABLE release_plan (
 tenant_id uuid NOT NULL, plan_id uuid NOT NULL, batch_id uuid NOT NULL, assessment_id uuid NOT NULL,
 plan_sha256 text NOT NULL, authorized_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL,
 PRIMARY KEY(tenant_id,plan_id), UNIQUE(tenant_id,batch_id,plan_sha256),
 FOREIGN KEY(tenant_id,assessment_id,batch_id) REFERENCES assessment(tenant_id,assessment_id,batch_id)
);
CREATE TABLE operation_ledger (
 tenant_id uuid NOT NULL, plan_id uuid NOT NULL, op_id uuid NOT NULL,
 idempotency_key text NOT NULL, target_ref text NOT NULL, expected_target_version text,
 intended_effect jsonb NOT NULL, state text NOT NULL CHECK(state IN ('PENDING','ATTEMPTED','ACKED','FAILED','UNKNOWN','RECONCILED')),
 receipt jsonb, updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,plan_id,op_id), UNIQUE(tenant_id,idempotency_key), FOREIGN KEY(tenant_id,plan_id) REFERENCES release_plan
);
CREATE TABLE outbox (
 tenant_id uuid NOT NULL, outbox_id uuid NOT NULL, plan_id uuid NOT NULL,
 status text NOT NULL CHECK(status IN ('PENDING','LEASED','ACKED','HELD')), available_at timestamptz NOT NULL DEFAULT now(),
 lease_until timestamptz, fence bigint NOT NULL DEFAULT 0, attempts integer NOT NULL DEFAULT 0 CHECK(attempts>=0),
 PRIMARY KEY(tenant_id,outbox_id), UNIQUE(tenant_id,plan_id), FOREIGN KEY(tenant_id,plan_id) REFERENCES release_plan
);
CREATE INDEX outbox_pending ON outbox(available_at) WHERE status='PENDING';
CREATE TABLE audit_event (
 tenant_id uuid NOT NULL REFERENCES tenant, event_id uuid NOT NULL, batch_id uuid,
 actor text NOT NULL, action text NOT NULL, correlation_id text NOT NULL, detail jsonb NOT NULL,
 prev_sha256 text, entry_sha256 text NOT NULL, occurred_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,event_id), FOREIGN KEY(tenant_id,batch_id) REFERENCES batch
);
CREATE TABLE verified_label (
 tenant_id uuid NOT NULL, label_id uuid NOT NULL, batch_id uuid NOT NULL, event_ref text,
 label text NOT NULL CHECK(label IN ('UNKNOWN','VALID','FAULT','DISPUTED')),
 verified_by text NOT NULL, evidence_ref text NOT NULL, verified_at timestamptz NOT NULL,
 training_eligible boolean NOT NULL DEFAULT false, PRIMARY KEY(tenant_id,label_id), FOREIGN KEY(tenant_id,batch_id) REFERENCES batch,
 CHECK(NOT training_eligible OR label='VALID')
);
-- Demonstration of default-deny RLS. Only trusted server transaction sets tenant_id
-- from verified identity; clients must never be given SQL access. DB roles/grants must
-- separate ingestion/scoring/reviewer/authority/dispatcher/audit; RLS alone is insufficient.
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['tenant','source_stream','artifact','batch','model_version','assessment','review','release_plan','operation_ledger','outbox','audit_event','verified_label'] LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (tenant_id = nullif(current_setting(''nullshift.tenant_id'',true),'''')::uuid) WITH CHECK (tenant_id = nullif(current_setting(''nullshift.tenant_id'',true),'''')::uuid)',t);
 END LOOP;
END $$;
COMMIT;
-- Authority transaction pseudocode: lock source row SELECT ... FOR UPDATE;
-- check seq/base/version and signed plan+assessment+quorum+expiry; insert release_plan,
-- operation_ledger, outbox and audit; CAS batch state; commit. Never grant dispatcher
-- arbitrary batch write or permit update/delete of immutable artifact/assessment/audit.
-- Complete constraints on partial release, immutable rows and role grants are pending.
