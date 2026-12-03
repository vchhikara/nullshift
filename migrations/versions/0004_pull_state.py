"""A pulled batch is `uncertain` as soon as it is exposed, like its operation (OpMatchesState)."""
from alembic import op

revision = "0004"
down_revision = "0003"

NEW = r"""
CREATE OR REPLACE FUNCTION ns_gw_activate(p_batch uuid, p_op text, p_digest text) RETURNS jsonb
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
  -- the import outcome is unknown from now on: batch and operation agree (model OpMatchesState)
  UPDATE batch SET state = 'uncertain', version = version + 1 WHERE id = b.id;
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
"""
OLD = r"""
CREATE OR REPLACE FUNCTION ns_gw_activate(p_batch uuid, p_op text, p_digest text) RETURNS jsonb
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
"""


def upgrade() -> None:
    op.execute(NEW)


def downgrade() -> None:
    op.execute(OLD)
