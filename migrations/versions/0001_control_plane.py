"""Control plane: tenants, domains, batches, decisions, outbox, audit, roles, RLS.

Runtime roles (created by scripts/pg/pg.sh) never own tables and never bypass RLS.
"""
from alembic import op

revision = "0001"
down_revision = None

TABLES = ["tenant", "identity_domain", "batch", "decision", "outbox", "audit_log"]
TENANT_COL = {"tenant": "id"}  # every other table uses tenant_id

STATES = (
    "receiving", "sealed", "assessing", "held", "approved", "rejected", "superseded",
    "publishing", "reconciled", "uncertain", "manual_recovery",
)

# Legal state transitions (GOV-01). The trigger enforces them for every role.
TRANSITIONS = [
    ("receiving", "sealed"), ("sealed", "assessing"), ("assessing", "held"),
    ("held", "approved"), ("held", "rejected"), ("held", "superseded"),
    ("approved", "publishing"), ("publishing", "reconciled"), ("publishing", "uncertain"),
    ("uncertain", "reconciled"), ("uncertain", "manual_recovery"),
    ("manual_recovery", "reconciled"),
]


def upgrade() -> None:
    states = ", ".join(f"'{s}'" for s in STATES)
    pairs = ", ".join(f"('{a}','{b}')" for a, b in TRANSITIONS)
    op.execute(f"""
CREATE TABLE tenant (id uuid PRIMARY KEY, name text NOT NULL);

CREATE TABLE identity_domain (
  tenant_id uuid NOT NULL REFERENCES tenant(id),
  id uuid NOT NULL,
  approved_generation integer NOT NULL DEFAULT 0 CHECK (approved_generation >= 0),
  reconciled_generation integer NOT NULL DEFAULT 0 CHECK (reconciled_generation >= 0),
  PRIMARY KEY (tenant_id, id),
  CHECK (reconciled_generation <= approved_generation)
);

CREATE TABLE batch (
  tenant_id uuid NOT NULL,
  id uuid NOT NULL,
  domain_id uuid NOT NULL,
  base_generation integer NOT NULL CHECK (base_generation >= 0),
  candidate_digest text NOT NULL CHECK (candidate_digest ~ '^[0-9a-f]{{64}}$'),
  state text NOT NULL CHECK (state IN ({states})),
  version integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, domain_id) REFERENCES identity_domain (tenant_id, id)
);

CREATE TABLE decision (
  tenant_id uuid NOT NULL,
  id bigint GENERATED ALWAYS AS IDENTITY,
  batch_id uuid NOT NULL,
  verdict text NOT NULL CHECK (verdict IN ('approve', 'reject', 'supersede')),
  reviewer text NOT NULL,
  batch_version integer NOT NULL,
  candidate_digest text NOT NULL,
  decided_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, batch_id),
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id)
);

CREATE TABLE outbox (
  tenant_id uuid NOT NULL,
  id bigint GENERATED ALWAYS AS IDENTITY,
  batch_id uuid NOT NULL,
  domain_id uuid NOT NULL,
  candidate_digest text NOT NULL,
  release_generation integer NOT NULL,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'dispatching', 'done')),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, batch_id),
  UNIQUE (tenant_id, domain_id, release_generation),  -- one release per generation, even if code is wrong
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id),
  FOREIGN KEY (tenant_id, domain_id) REFERENCES identity_domain (tenant_id, id)
);

CREATE TABLE audit_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenant(id),
  actor text NOT NULL,
  event text NOT NULL,
  detail jsonb NOT NULL DEFAULT '{{}}',
  at timestamptz NOT NULL DEFAULT now()
);

-- Batch rows: identity fields never change, version moves by one, only legal transitions.
CREATE FUNCTION batch_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (NEW.tenant_id, NEW.id, NEW.domain_id, NEW.base_generation, NEW.candidate_digest)
     IS DISTINCT FROM
     (OLD.tenant_id, OLD.id, OLD.domain_id, OLD.base_generation, OLD.candidate_digest) THEN
    RAISE EXCEPTION 'batch identity fields are immutable';
  END IF;
  IF NEW.version <> OLD.version + 1 THEN
    RAISE EXCEPTION 'batch version must advance by one';
  END IF;
  IF (OLD.state, NEW.state) NOT IN ({pairs}) THEN
    RAISE EXCEPTION 'illegal batch transition % -> %', OLD.state, NEW.state;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER batch_guard BEFORE UPDATE ON batch FOR EACH ROW EXECUTE FUNCTION batch_guard();

-- Domain pointers: approved moves forward by one, reconciled never moves back.
CREATE FUNCTION domain_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (NEW.tenant_id, NEW.id) IS DISTINCT FROM (OLD.tenant_id, OLD.id) THEN
    RAISE EXCEPTION 'domain key is immutable';
  END IF;
  IF NEW.approved_generation NOT IN (OLD.approved_generation, OLD.approved_generation + 1) THEN
    RAISE EXCEPTION 'approved generation must stay or advance by one';
  END IF;
  IF NEW.reconciled_generation < OLD.reconciled_generation THEN
    RAISE EXCEPTION 'reconciled generation cannot move back';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER domain_guard BEFORE UPDATE ON identity_domain
  FOR EACH ROW EXECUTE FUNCTION domain_guard();

-- Decisions and audit rows are append-only for every role, the owner included.
CREATE FUNCTION forbid_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
END $$;
CREATE TRIGGER decision_append_only BEFORE UPDATE OR DELETE ON decision
  FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER audit_append_only BEFORE UPDATE OR DELETE ON audit_log
  FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
""")

    for t in TABLES:
        col = TENANT_COL.get(t, "tenant_id")
        op.execute(f"""
ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {t} FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON {t}
  USING ({col} = nullif(current_setting('app.tenant', true), '')::uuid);
""")

    # Ingestion may only create batches in the first state.
    op.execute("""
CREATE POLICY ingestion_receiving_only ON batch AS RESTRICTIVE FOR INSERT TO ns_ingestion
  WITH CHECK (state = 'receiving' AND version = 0);

GRANT SELECT ON tenant TO ns_ingestion, ns_assessment, ns_release, ns_reconciler;
GRANT SELECT ON identity_domain TO ns_ingestion, ns_assessment, ns_release, ns_reconciler;
GRANT SELECT ON batch TO ns_ingestion, ns_assessment, ns_release, ns_reconciler;
GRANT INSERT ON batch TO ns_ingestion;
GRANT SELECT ON decision TO ns_assessment, ns_release;
GRANT SELECT ON outbox TO ns_release, ns_publisher, ns_reconciler;
GRANT INSERT ON audit_log TO ns_ingestion, ns_assessment, ns_release, ns_reconciler;

GRANT UPDATE (state, version) ON batch TO ns_release;
GRANT UPDATE (approved_generation) ON identity_domain TO ns_release;
GRANT INSERT ON decision, outbox TO ns_release;

GRANT UPDATE (status) ON outbox TO ns_publisher;
GRANT UPDATE (reconciled_generation) ON identity_domain TO ns_reconciler;
""")


def downgrade() -> None:
    op.execute("""
DROP TABLE audit_log, outbox, decision, batch, identity_domain, tenant;
DROP FUNCTION batch_guard(), domain_guard(), forbid_mutation();
""")
