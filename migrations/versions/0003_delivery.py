"""Delivery: leases with fencing, operations, receipts, pull activation (ADR-0011). Additive.

Publisher, reconciler and gateway have no direct write right on release tables. They call the
SECURITY DEFINER functions below. The functions run as ns_owner, which stays under forced row
security, so the tenant scope (app.tenant) still applies inside them.
"""
from alembic import op

revision = "0003"
down_revision = "0002"

TABLES = ["lease", "operation", "effect_receipt", "generation_activation", "reader_lease"]
# (function signature, roles that may call it)
PUB = ["ns_publisher"]
REC = ["ns_reconciler"]
GW = ["ns_gateway"]
FUNCS = {
    "ns_acquire_lease(uuid, text, integer)": PUB + REC,
    "ns_drop_lease(uuid, bigint)": PUB + REC,
    "ns_release_view(uuid, bigint)": PUB,
    "ns_claim_release(uuid, uuid, bigint)": PUB,
    "ns_op_attempt(uuid, bigint)": PUB,
    "ns_op_finish(uuid, bigint, text, jsonb)": PUB,
    "ns_reconcile(uuid, bigint, boolean, jsonb, integer)": REC,
    "ns_audit(text, jsonb)": PUB + REC + GW,
    "ns_gw_next(uuid)": GW,
    "ns_gw_view(uuid)": GW,
    "ns_gw_activate(uuid, text, text)": GW,
    "ns_gw_open_reader(uuid, integer)": GW,
    "ns_gw_reader(uuid)": GW,
    "ns_gw_close_reader(uuid)": GW,
}

SQL_TABLES = """
CREATE OR REPLACE FUNCTION manifest_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE b batch%ROWTYPE;
BEGIN
  IF encode(sha256(convert_to(NEW.manifest_text, 'UTF8')), 'hex')
     IS DISTINCT FROM NEW.manifest_digest THEN
    RAISE EXCEPTION 'manifest text does not match its digest';
  END IF;
  SELECT * INTO b FROM batch WHERE tenant_id = NEW.tenant_id AND id = NEW.batch_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'manifest has no batch row';
  END IF;
  IF b.candidate_digest IS DISTINCT FROM NEW.manifest_digest
     OR b.domain_id IS DISTINCT FROM NEW.domain_id
     OR b.base_generation IS DISTINCT FROM NEW.base_generation THEN
    RAISE EXCEPTION 'manifest does not match the batch row';
  END IF;
  RETURN NEW;
END $$;

ALTER TABLE outbox ADD COLUMN expires_at timestamptz NOT NULL DEFAULT now() + interval '7 days';

CREATE TABLE lease (
  tenant_id uuid NOT NULL,
  domain_id uuid NOT NULL,
  holder text NOT NULL,
  token bigint NOT NULL CHECK (token >= 1),
  expires_at timestamptz NOT NULL,
  PRIMARY KEY (tenant_id, domain_id),
  FOREIGN KEY (tenant_id, domain_id) REFERENCES identity_domain (tenant_id, id)
);

CREATE TABLE operation (
  tenant_id uuid NOT NULL,
  id uuid NOT NULL,
  batch_id uuid NOT NULL,
  domain_id uuid NOT NULL,
  release_generation integer NOT NULL,
  mode text NOT NULL CHECK (mode IN ('push', 'pull')),
  payload_digest text NOT NULL CHECK (payload_digest ~ '^[0-9a-f]{64}$'),
  state text NOT NULL CHECK (state IN
    ('NOT_SENT', 'ATTEMPTED', 'CONFIRMED', 'UNCERTAIN', 'MANUAL')),
  attempts integer NOT NULL DEFAULT 0,
  readbacks integer NOT NULL DEFAULT 0,
  fence bigint NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, batch_id),
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id),
  FOREIGN KEY (tenant_id, domain_id) REFERENCES identity_domain (tenant_id, id)
);

CREATE TABLE effect_receipt (
  tenant_id uuid NOT NULL,
  id bigint GENERATED ALWAYS AS IDENTITY,
  operation_id uuid NOT NULL,
  source text NOT NULL CHECK (source IN ('ack', 'readback')),
  applied boolean NOT NULL,
  digest text,
  mac text NOT NULL,
  detail jsonb NOT NULL DEFAULT '{}',
  at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, operation_id) REFERENCES operation (tenant_id, id)
);

CREATE TABLE generation_activation (
  tenant_id uuid NOT NULL,
  domain_id uuid NOT NULL,
  release_generation integer NOT NULL,
  batch_id uuid NOT NULL,
  manifest_digest text NOT NULL,
  canonical_digest text NOT NULL,
  row_count integer NOT NULL,
  state text NOT NULL CHECK (state IN ('active', 'retained')),
  activated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, domain_id, release_generation),
  UNIQUE (tenant_id, batch_id),
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id),
  FOREIGN KEY (tenant_id, domain_id) REFERENCES identity_domain (tenant_id, id)
);

CREATE TABLE reader_lease (
  tenant_id uuid NOT NULL,
  id uuid NOT NULL,
  domain_id uuid NOT NULL,
  release_generation integer NOT NULL,
  expires_at timestamptz NOT NULL,
  closed_at timestamptz,
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, domain_id, release_generation)
    REFERENCES generation_activation (tenant_id, domain_id, release_generation)
);

CREATE FUNCTION lease_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'lease rows are never deleted'; END IF;
  IF NEW.token < OLD.token THEN RAISE EXCEPTION 'fencing token cannot move back'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER lease_guard BEFORE UPDATE OR DELETE ON lease
  FOR EACH ROW EXECUTE FUNCTION lease_guard();

-- Operation records: identity never changes. Only the legal attempt-state edges exist.
-- UNCERTAIN has no edge back to ATTEMPTED or NOT_SENT: no blind retry (GOV-08).
CREATE FUNCTION operation_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (NEW.tenant_id, NEW.id, NEW.batch_id, NEW.domain_id, NEW.release_generation, NEW.mode,
      NEW.payload_digest) IS DISTINCT FROM
     (OLD.tenant_id, OLD.id, OLD.batch_id, OLD.domain_id, OLD.release_generation, OLD.mode,
      OLD.payload_digest) THEN
    RAISE EXCEPTION 'operation identity is immutable';
  END IF;
  IF NEW.fence < OLD.fence THEN RAISE EXCEPTION 'operation fence cannot move back'; END IF;
  IF NEW.state <> OLD.state AND (OLD.state, NEW.state) NOT IN (
      ('NOT_SENT','ATTEMPTED'), ('NOT_SENT','MANUAL'), ('ATTEMPTED','CONFIRMED'),
      ('ATTEMPTED','UNCERTAIN'), ('ATTEMPTED','NOT_SENT'), ('UNCERTAIN','CONFIRMED'),
      ('UNCERTAIN','MANUAL'), ('CONFIRMED','MANUAL')) THEN
    RAISE EXCEPTION 'illegal operation transition % -> %', OLD.state, NEW.state;
  END IF;
  NEW.updated_at = now();
  RETURN NEW;
END $$;
CREATE TRIGGER operation_guard BEFORE UPDATE ON operation
  FOR EACH ROW EXECUTE FUNCTION operation_guard();
CREATE TRIGGER operation_no_delete BEFORE DELETE ON operation
  FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER receipt_append_only BEFORE UPDATE OR DELETE ON effect_receipt
  FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER activation_no_delete BEFORE DELETE ON generation_activation
  FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
"""

SQL_FUNCS = r"""
CREATE FUNCTION ns_tenant() RETURNS uuid LANGUAGE plpgsql STABLE AS $$
DECLARE t uuid := nullif(current_setting('app.tenant', true), '')::uuid;
BEGIN
  IF t IS NULL THEN RAISE EXCEPTION 'no tenant context'; END IF;
  RETURN t;
END $$;

-- The fencing check. Runs in SQL so a stale or expired worker cannot commit (GOV-04).
CREATE FUNCTION ns_fence_ok(p_domain uuid, p_fence bigint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM 1 FROM lease WHERE tenant_id = ns_tenant() AND domain_id = p_domain
    AND token = p_fence AND expires_at > clock_timestamp();
  IF NOT FOUND THEN RAISE EXCEPTION 'stale or expired fencing token'; END IF;
END $$;

CREATE FUNCTION ns_acquire_lease(p_domain uuid, p_holder text, p_ttl integer) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE t bigint;
BEGIN
  INSERT INTO lease AS l (tenant_id, domain_id, holder, token, expires_at)
  VALUES (ns_tenant(), p_domain, p_holder, 1, clock_timestamp() + make_interval(secs => p_ttl))
  ON CONFLICT (tenant_id, domain_id) DO UPDATE
    SET holder = EXCLUDED.holder, token = l.token + 1, expires_at = EXCLUDED.expires_at
    WHERE l.expires_at <= clock_timestamp() OR l.holder = EXCLUDED.holder
  RETURNING token INTO t;
  RETURN t;  -- NULL: another live holder owns the domain
END $$;

CREATE FUNCTION ns_drop_lease(p_domain uuid, p_fence bigint) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  UPDATE lease SET expires_at = clock_timestamp()
  WHERE tenant_id = ns_tenant() AND domain_id = p_domain AND token = p_fence;
$$;

CREATE FUNCTION ns_audit(p_event text, p_detail jsonb) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (ns_tenant(), session_user, p_event, p_detail);
$$;

-- Manifest and part list, only for a batch that has an outbox row (approved-only view).
CREATE FUNCTION ns_view(p_batch uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE b batch%ROWTYPE; m batch_manifest%ROWTYPE;
BEGIN
  SELECT * INTO b FROM batch WHERE id = p_batch;
  IF NOT FOUND OR b.state NOT IN ('approved', 'publishing', 'uncertain')
     OR NOT EXISTS (SELECT 1 FROM outbox WHERE batch_id = p_batch) THEN
    RAISE EXCEPTION 'batch is not released';
  END IF;
  SELECT * INTO m FROM batch_manifest WHERE batch_id = p_batch;
  RETURN jsonb_build_object('candidate_digest', b.candidate_digest,
    'manifest_text', m.manifest_text, 'manifest_digest', m.manifest_digest,
    'parts', (SELECT coalesce(jsonb_agg(jsonb_build_object('seq', seq, 'digest', digest)
                                        ORDER BY seq), '[]') FROM batch_part
              WHERE batch_id = p_batch));
END $$;

CREATE FUNCTION ns_release_view(p_batch uuid, p_fence bigint) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE d uuid;
BEGIN
  SELECT domain_id INTO d FROM batch WHERE id = p_batch;
  PERFORM ns_fence_ok(d, p_fence);
  RETURN ns_view(p_batch);
END $$;

-- Local step is one transaction. approved -> publishing is a compare-and-set.
CREATE FUNCTION ns_claim_release(p_batch uuid, p_op uuid, p_fence bigint) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE b batch%ROWTYPE; dom identity_domain%ROWTYPE; o outbox%ROWTYPE; x operation%ROWTYPE;
  dg uuid;
BEGIN
  SELECT domain_id INTO dg FROM batch WHERE id = p_batch;
  PERFORM ns_fence_ok(dg, p_fence);
  SELECT * INTO dom FROM identity_domain WHERE id = dg FOR UPDATE;
  SELECT * INTO b FROM batch WHERE id = p_batch FOR UPDATE;
  SELECT * INTO o FROM outbox WHERE batch_id = p_batch;
  IF NOT FOUND THEN RAISE EXCEPTION 'no outbox row for this batch'; END IF;
  IF b.state = 'approved' THEN
    IF o.status <> 'pending' THEN RAISE EXCEPTION 'outbox row is not pending'; END IF;
    IF o.expires_at <= now() THEN RAISE EXCEPTION 'approval expired'; END IF;
    IF dom.approved_generation <> o.release_generation THEN
      RAISE EXCEPTION 'release is superseded';
    END IF;
    UPDATE batch SET state = 'publishing', version = version + 1 WHERE id = p_batch;
    UPDATE outbox SET status = 'dispatching' WHERE id = o.id;
    INSERT INTO operation (tenant_id, id, batch_id, domain_id, release_generation, mode,
                           payload_digest, state, fence)
    SELECT b.tenant_id, p_op, b.id, b.domain_id, o.release_generation, 'push',
           m.canonical_digest, 'NOT_SENT', p_fence FROM batch_manifest m WHERE m.batch_id = b.id;
  ELSIF b.state NOT IN ('publishing', 'uncertain') THEN
    RAISE EXCEPTION 'batch is not releasable';
  END IF;
  SELECT * INTO x FROM operation WHERE batch_id = p_batch;
  IF NOT FOUND THEN RAISE EXCEPTION 'no operation for this batch'; END IF;
  IF x.mode <> 'push' THEN RAISE EXCEPTION 'batch is delivered by pull'; END IF;
  IF x.state = 'ATTEMPTED' THEN  -- a crashed worker left it: the outcome is unknown
    UPDATE operation SET state = 'UNCERTAIN', fence = p_fence WHERE id = x.id;
    UPDATE batch SET state = 'uncertain', version = version + 1
      WHERE id = p_batch AND state = 'publishing';
    x.state := 'UNCERTAIN';
  END IF;
  RETURN jsonb_build_object('op', x.id, 'state', x.state, 'payload_digest', x.payload_digest,
    'generation', x.release_generation, 'attempts', x.attempts);
END $$;

CREATE FUNCTION ns_op_attempt(p_op uuid, p_fence bigint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE d uuid;
BEGIN
  SELECT domain_id INTO d FROM operation WHERE id = p_op;
  PERFORM ns_fence_ok(d, p_fence);
  UPDATE operation SET state = 'ATTEMPTED', attempts = attempts + 1, fence = p_fence
    WHERE id = p_op AND state = 'NOT_SENT';
  IF NOT FOUND THEN RAISE EXCEPTION 'operation is not sendable'; END IF;
END $$;

CREATE FUNCTION ns_op_finish(p_op uuid, p_fence bigint, p_state text, p_receipt jsonb)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE x operation%ROWTYPE;
BEGIN
  SELECT * INTO x FROM operation WHERE id = p_op;
  PERFORM ns_fence_ok(x.domain_id, p_fence);
  IF p_state NOT IN ('CONFIRMED', 'UNCERTAIN', 'NOT_SENT') THEN
    RAISE EXCEPTION 'bad outcome %', p_state;
  END IF;
  UPDATE operation SET state = p_state WHERE id = p_op AND state = 'ATTEMPTED';
  IF NOT FOUND THEN RAISE EXCEPTION 'operation was not in ATTEMPTED'; END IF;
  IF p_state = 'UNCERTAIN' THEN
    UPDATE batch SET state = 'uncertain', version = version + 1
      WHERE id = x.batch_id AND state = 'publishing';
  END IF;
  IF p_receipt IS NOT NULL THEN
    INSERT INTO effect_receipt (tenant_id, operation_id, source, applied, digest, mac, detail)
    VALUES (ns_tenant(), p_op, 'ack', true, p_receipt->>'digest', p_receipt->>'mac', p_receipt);
  END IF;
END $$;

-- The only way to reconcile. Needs readback evidence. Digest must equal the sealed payload.
CREATE FUNCTION ns_reconcile(p_op uuid, p_fence bigint, p_applied boolean, p_receipt jsonb,
                             p_manual_after integer) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE x operation%ROWTYPE; b batch%ROWTYPE; o outbox%ROWTYPE; dom identity_domain%ROWTYPE;
BEGIN
  SELECT * INTO x FROM operation WHERE id = p_op;
  IF NOT FOUND THEN RAISE EXCEPTION 'unknown operation'; END IF;
  PERFORM ns_fence_ok(x.domain_id, p_fence);
  SELECT * INTO dom FROM identity_domain WHERE id = x.domain_id FOR UPDATE;
  SELECT * INTO b FROM batch WHERE id = x.batch_id FOR UPDATE;
  SELECT * INTO o FROM outbox WHERE batch_id = x.batch_id;
  IF b.state NOT IN ('publishing', 'uncertain') THEN
    RAISE EXCEPTION 'batch is not awaiting reconciliation';
  END IF;
  IF x.state = 'ATTEMPTED' THEN
    UPDATE operation SET state = 'UNCERTAIN', fence = p_fence WHERE id = x.id;
    x.state := 'UNCERTAIN';
  END IF;
  INSERT INTO effect_receipt (tenant_id, operation_id, source, applied, digest, mac, detail)
  VALUES (ns_tenant(), p_op, 'readback', p_applied, p_receipt->>'digest', p_receipt->>'mac',
          p_receipt);
  IF p_applied THEN
    IF p_receipt->>'digest' IS DISTINCT FROM x.payload_digest THEN
      RAISE EXCEPTION 'readback digest differs from the sealed payload';
    END IF;
    IF x.state = 'UNCERTAIN' THEN UPDATE operation SET state = 'CONFIRMED' WHERE id = x.id; END IF;
    UPDATE batch SET state = 'reconciled', version = version + 1 WHERE id = b.id;
    UPDATE identity_domain SET reconciled_generation = x.release_generation WHERE id = dom.id;
    UPDATE outbox SET status = 'done' WHERE id = o.id;
    RETURN 'reconciled';
  END IF;
  UPDATE operation SET readbacks = readbacks + 1 WHERE id = x.id;
  IF p_manual_after IS NOT NULL AND x.readbacks + 1 >= p_manual_after THEN
    UPDATE operation SET state = 'MANUAL' WHERE id = x.id AND state <> 'MANUAL';
    IF b.state = 'publishing' THEN
      UPDATE batch SET state = 'uncertain', version = version + 1 WHERE id = b.id;
    END IF;
    UPDATE batch SET state = 'manual_recovery', version = version + 1 WHERE id = b.id;
    RETURN 'manual_recovery';
  END IF;
  RETURN 'pending';
END $$;

-- Pull gateway. next: the release that waits for first exposure, if any.
CREATE FUNCTION ns_gw_next(p_domain uuid) RETURNS uuid
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT o.batch_id FROM outbox o JOIN batch b ON b.id = o.batch_id
  WHERE o.domain_id = p_domain AND o.status = 'pending' AND b.state = 'approved'
  ORDER BY o.release_generation LIMIT 1;
$$;

CREATE FUNCTION ns_gw_view(p_batch uuid) RETURNS jsonb
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$ SELECT ns_view(p_batch); $$;

-- Activation fence: recheck state, expiry and supersession, then expose (approved -> publishing).
CREATE FUNCTION ns_gw_activate(p_batch uuid, p_op text, p_digest text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE b batch%ROWTYPE; dom identity_domain%ROWTYPE; o outbox%ROWTYPE; m batch_manifest%ROWTYPE;
BEGIN
  SELECT * INTO b FROM batch WHERE id = p_batch;
  SELECT * INTO dom FROM identity_domain WHERE id = b.domain_id FOR UPDATE;
  SELECT * INTO b FROM batch WHERE id = p_batch FOR UPDATE;
  SELECT * INTO o FROM outbox WHERE batch_id = p_batch;
  SELECT * INTO m FROM batch_manifest WHERE batch_id = p_batch;
  IF b.state <> 'approved' OR o.status <> 'pending' THEN
    RAISE EXCEPTION 'release is not waiting for first exposure';
  END IF;
  IF o.expires_at <= now() THEN RAISE EXCEPTION 'approval expired'; END IF;
  IF dom.approved_generation <> o.release_generation THEN
    RAISE EXCEPTION 'release is superseded';
  END IF;
  -- the bytes the gateway verified must be the bytes the row will serve
  IF m.canonical_digest IS DISTINCT FROM p_digest THEN
    RAISE EXCEPTION 'verified payload digest differs from the manifest row';
  END IF;
  UPDATE batch SET state = 'publishing', version = version + 1 WHERE id = b.id;
  UPDATE outbox SET status = 'dispatching' WHERE id = o.id;
  UPDATE generation_activation SET state = 'retained'
    WHERE domain_id = b.domain_id AND state = 'active';
  INSERT INTO generation_activation (tenant_id, domain_id, release_generation, batch_id,
    manifest_digest, canonical_digest, row_count, state)
  VALUES (b.tenant_id, b.domain_id, o.release_generation, b.id, m.manifest_digest,
          m.canonical_digest, m.row_count, 'active');
  INSERT INTO operation (tenant_id, id, batch_id, domain_id, release_generation, mode,
                         payload_digest, state, fence)
  VALUES (b.tenant_id, p_op::uuid, b.id, b.domain_id, o.release_generation, 'pull',
          m.canonical_digest, 'UNCERTAIN', 0);  -- exposed: the import outcome is unknown
  RETURN jsonb_build_object('generation', o.release_generation,
    'canonical_digest', m.canonical_digest, 'manifest_digest', m.manifest_digest,
    'row_count', m.row_count);
END $$;

CREATE FUNCTION ns_gw_open_reader(p_domain uuid, p_ttl integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE a generation_activation%ROWTYPE; l uuid := gen_random_uuid();
BEGIN
  SELECT * INTO a FROM generation_activation WHERE domain_id = p_domain AND state = 'active';
  IF NOT FOUND THEN RAISE EXCEPTION 'no active generation'; END IF;
  INSERT INTO reader_lease (tenant_id, id, domain_id, release_generation, expires_at)
  VALUES (a.tenant_id, l, p_domain, a.release_generation,
          clock_timestamp() + make_interval(secs => p_ttl));
  RETURN jsonb_build_object('lease', l, 'generation', a.release_generation,
    'canonical_digest', a.canonical_digest, 'row_count', a.row_count,
    'domain', p_domain, 'batch', a.batch_id);
END $$;

-- A reader may keep reading its pinned generation while its lease is open, even if a newer
-- generation is active (retention of the previous generation).
CREATE FUNCTION ns_gw_reader(p_lease uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE r reader_lease%ROWTYPE; a generation_activation%ROWTYPE;
BEGIN
  SELECT * INTO r FROM reader_lease WHERE id = p_lease;
  IF NOT FOUND OR r.closed_at IS NOT NULL OR r.expires_at <= clock_timestamp() THEN
    RAISE EXCEPTION 'reader lease is closed or expired';
  END IF;
  SELECT * INTO a FROM generation_activation
    WHERE domain_id = r.domain_id AND release_generation = r.release_generation;
  RETURN jsonb_build_object('generation', a.release_generation, 'batch', a.batch_id,
    'domain', a.domain_id, 'canonical_digest', a.canonical_digest, 'row_count', a.row_count);
END $$;

CREATE FUNCTION ns_gw_close_reader(p_lease uuid) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  UPDATE reader_lease SET closed_at = clock_timestamp() WHERE id = p_lease AND closed_at IS NULL;
$$;
"""


def upgrade() -> None:
    op.execute(SQL_TABLES)
    for t in TABLES:
        op.execute(f"""
ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {t} FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON {t}
  USING (tenant_id = nullif(current_setting('app.tenant', true), '')::uuid);
""")
    op.execute(SQL_FUNCS)
    op.execute("""
-- Direct write rights from migration 0001 are replaced by the functions above.
REVOKE UPDATE ON outbox FROM ns_publisher;
REVOKE UPDATE ON identity_domain FROM ns_reconciler;
REVOKE EXECUTE ON FUNCTION ns_tenant(), ns_fence_ok(uuid, bigint), ns_view(uuid) FROM PUBLIC;

-- The release role may only decide a held batch. It cannot move a batch to publishing or
-- reconciled (direct publication bypass).
CREATE POLICY release_decides_held_only ON batch AS RESTRICTIVE FOR UPDATE TO ns_release
  USING (state = 'held') WITH CHECK (state IN ('approved', 'rejected', 'superseded'));

GRANT SELECT ON operation, effect_receipt, lease TO ns_publisher, ns_reconciler;
GRANT SELECT ON operation, effect_receipt TO ns_release;
GRANT SELECT ON generation_activation TO ns_gateway;
GRANT SELECT ON outbox TO ns_reconciler;
""")
    for sig, roles in FUNCS.items():
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {', '.join(roles)}")


def downgrade() -> None:
    op.execute("""
DROP POLICY release_decides_held_only ON batch;
DROP FUNCTION ns_gw_close_reader(uuid), ns_gw_reader(uuid), ns_gw_open_reader(uuid, integer),
  ns_gw_activate(uuid, text, text), ns_gw_view(uuid), ns_gw_next(uuid),
  ns_reconcile(uuid, bigint, boolean, jsonb, integer), ns_op_finish(uuid, bigint, text, jsonb),
  ns_op_attempt(uuid, bigint), ns_claim_release(uuid, uuid, bigint),
  ns_release_view(uuid, bigint), ns_view(uuid), ns_audit(text, jsonb),
  ns_drop_lease(uuid, bigint), ns_acquire_lease(uuid, text, integer),
  ns_fence_ok(uuid, bigint), ns_tenant();
DROP TABLE reader_lease, generation_activation, effect_receipt, operation, lease;
DROP FUNCTION lease_guard(), operation_guard();
-- Put back the stricter-by-null version of manifest_guard that migration 0002 created.
CREATE OR REPLACE FUNCTION manifest_guard() RETURNS trigger LANGUAGE plpgsql AS $fn$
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
END $fn$;
ALTER TABLE outbox DROP COLUMN expires_at;
GRANT UPDATE (status) ON outbox TO ns_publisher;
GRANT UPDATE (reconciled_generation) ON identity_domain TO ns_reconciler;
""")
