"""A worker can extend its own live lease (GOV-04, liveness).

Before this, a send that took longer than the lease time (30 s) lost its lease. The database then
refused the confirmation. That was safe, but a large batch could never finish. The new function
extends the lease only for the holder of the current fencing token, and only while the lease has
not expired. An expired lease is never revived: the next worker takes it with a higher token.
"""
from alembic import op

revision = "0008"
down_revision = "0007"

SIG = "ns_renew_lease(uuid, bigint, integer)"
SIG_NAMED = "ns_renew_lease(p_domain uuid, p_fence bigint, p_ttl integer)"


def upgrade() -> None:
    op.execute(f"""
CREATE FUNCTION {SIG_NAMED} RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  IF p_ttl NOT BETWEEN 1 AND 300 THEN RAISE EXCEPTION 'lease time must be 1 to 300 seconds'; END IF;
  UPDATE lease SET expires_at = clock_timestamp() + make_interval(secs => p_ttl)
  WHERE tenant_id = ns_tenant() AND domain_id = p_domain AND token = p_fence
    AND expires_at > clock_timestamp();
  RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION {SIG} FROM PUBLIC;
GRANT EXECUTE ON FUNCTION {SIG} TO ns_publisher, ns_reconciler;
""")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION {SIG}")
