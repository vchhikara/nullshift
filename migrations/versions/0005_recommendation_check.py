"""The release login may ask whether a current recommendation exists, but cannot read the audit log."""
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.execute("""
CREATE FUNCTION ns_has_recommendation(p_batch uuid, p_version integer, p_digest text,
                                      p_not_by text, p_max_age integer) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT EXISTS (SELECT 1 FROM audit_log
    WHERE event = 'review_recommend' AND actor <> p_not_by
      AND detail->>'batch' = p_batch::text AND (detail->>'version')::int = p_version
      AND detail->>'digest' = p_digest AND detail->>'verdict' = 'approve'
      AND at > now() - make_interval(secs => p_max_age));
$$;
REVOKE ALL ON FUNCTION ns_has_recommendation(uuid, integer, text, text, integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_has_recommendation(uuid, integer, text, text, integer) TO ns_release;
""")


def downgrade() -> None:
    op.execute("DROP FUNCTION ns_has_recommendation(uuid, integer, text, text, integer)")
