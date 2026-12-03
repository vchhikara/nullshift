"""Review and safe adaptation: assessments, training eligibility, model registry and pointer.

New login `ns_training` (created by `scripts/pg/pg.sh roles`): it reads the view
`training_eligible` and registers candidate models. It has no right on batch, decision, outbox,
audit_log or the model pointer.
"""
from alembic import op

revision = "0006"
down_revision = "0005"

TABLES = ["model_artifact", "model_pointer", "model_event", "assessment", "training_policy",
          "training_label"]

SQL = """
CREATE TABLE model_artifact (
  tenant_id uuid NOT NULL REFERENCES tenant(id),
  id uuid NOT NULL,
  digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
  feature_version text NOT NULL,
  policy_version text NOT NULL,
  proposer text NOT NULL,
  state text NOT NULL DEFAULT 'candidate'
    CHECK (state IN ('candidate', 'shadow_passed', 'shadow_failed', 'champion', 'retired')),
  gate_digest text,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, digest)
);

CREATE TABLE model_pointer (
  tenant_id uuid PRIMARY KEY REFERENCES tenant(id),
  champion_id uuid NOT NULL,
  generation integer NOT NULL CHECK (generation >= 1),
  frozen boolean NOT NULL DEFAULT false,
  FOREIGN KEY (tenant_id, champion_id) REFERENCES model_artifact (tenant_id, id)
);

CREATE TABLE model_event (
  tenant_id uuid NOT NULL REFERENCES tenant(id),
  id bigint GENERATED ALWAYS AS IDENTITY,
  kind text NOT NULL CHECK (kind IN ('bootstrap', 'promote', 'rollback', 'freeze', 'unfreeze')),
  model_id uuid NOT NULL,
  from_model uuid,
  generation integer NOT NULL,
  actor text NOT NULL,
  at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, model_id) REFERENCES model_artifact (tenant_id, id)
);

-- What a reviewer saw: features, expected, reasons, impact. Bound to batch version, digest, model.
CREATE TABLE assessment (
  tenant_id uuid NOT NULL,
  id bigint GENERATED ALWAYS AS IDENTITY,
  batch_id uuid NOT NULL,
  batch_version integer NOT NULL,
  candidate_digest text NOT NULL,
  model_id uuid NOT NULL,
  feature_version text NOT NULL,
  policy_version text NOT NULL,
  evidence jsonb NOT NULL,
  evidence_digest text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id),
  FOREIGN KEY (tenant_id, model_id) REFERENCES model_artifact (tenant_id, id)
);

CREATE TABLE training_policy (
  tenant_id uuid PRIMARY KEY REFERENCES tenant(id),
  label_delay interval NOT NULL DEFAULT '7 days',
  max_adapt_fraction numeric NOT NULL DEFAULT 0.3 CHECK (max_adapt_fraction BETWEEN 0 AND 1)
);

-- Independent correctness labels. `method` never names a model: a model cannot label its own data.
CREATE TABLE training_label (
  tenant_id uuid NOT NULL,
  id bigint GENERATED ALWAYS AS IDENTITY,
  batch_id uuid NOT NULL,
  status text NOT NULL CHECK (status IN ('verified_clean', 'verified_fault', 'unverified')),
  method text NOT NULL CHECK (method IN ('human_check', 'audit_sample')),
  verifier text NOT NULL,
  verified_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, batch_id) REFERENCES batch (tenant_id, id)
);

CREATE FUNCTION append_only_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
CREATE TRIGGER assessment_append_only BEFORE UPDATE OR DELETE ON assessment
  FOR EACH ROW EXECUTE FUNCTION append_only_guard();
CREATE TRIGGER label_append_only BEFORE UPDATE OR DELETE ON training_label
  FOR EACH ROW EXECUTE FUNCTION append_only_guard();
CREATE TRIGGER model_event_append_only BEFORE UPDATE OR DELETE ON model_event
  FOR EACH ROW EXECUTE FUNCTION append_only_guard();

-- A registered model never changes its content. Only state and gate evidence move.
CREATE FUNCTION model_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'model_artifact rows are never deleted'; END IF;
  IF (NEW.tenant_id, NEW.id, NEW.digest, NEW.feature_version, NEW.policy_version, NEW.proposer)
     IS DISTINCT FROM
     (OLD.tenant_id, OLD.id, OLD.digest, OLD.feature_version, OLD.policy_version, OLD.proposer) THEN
    RAISE EXCEPTION 'model identity fields are immutable';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER model_guard BEFORE UPDATE OR DELETE ON model_artifact
  FOR EACH ROW EXECUTE FUNCTION model_guard();

-- Training reads only this view. Eligibility is decided here, not in Python:
-- approved batch, latest label verified clean by a person other than the approver,
-- and the label delay since the decision has passed.
CREATE VIEW training_eligible AS
SELECT b.tenant_id, b.id AS batch_id, a.id AS assessment_id, a.evidence -> 'features' AS features,
       a.evidence ->> 'date' AS day
FROM batch b
JOIN decision d ON d.tenant_id = b.tenant_id AND d.batch_id = b.id AND d.verdict = 'approve'
JOIN LATERAL (SELECT l.* FROM training_label l
              WHERE l.tenant_id = b.tenant_id AND l.batch_id = b.id
              ORDER BY l.id DESC LIMIT 1) l ON true
JOIN LATERAL (SELECT x.* FROM assessment x
              WHERE x.tenant_id = b.tenant_id AND x.batch_id = b.id
              ORDER BY x.id DESC LIMIT 1) a ON true
LEFT JOIN training_policy p ON p.tenant_id = b.tenant_id
WHERE b.state IN ('approved', 'publishing', 'reconciled')
  AND l.status = 'verified_clean'
  AND l.verifier <> d.reviewer
  AND now() - d.decided_at >= coalesce(p.label_delay, interval '7 days');

CREATE FUNCTION ns_cur_tenant() RETURNS uuid LANGUAGE sql STABLE AS
  $$ SELECT nullif(current_setting('app.tenant', true), '')::uuid $$;

-- Store what the reviewer will see. The batch must be held, at the stated version and digest,
-- and the model must be the champion now.
CREATE FUNCTION ns_assessment_add(p_batch uuid, p_version integer, p_digest text, p_model uuid,
                                  p_evidence jsonb) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE b batch%ROWTYPE; m model_artifact%ROWTYPE; ptr model_pointer%ROWTYPE; new_id bigint;
BEGIN
  SELECT * INTO b FROM batch WHERE id = p_batch;
  IF NOT FOUND OR b.state <> 'held' OR b.version <> p_version OR b.candidate_digest <> p_digest THEN
    RAISE EXCEPTION 'assessment: batch is not held at this version and digest';
  END IF;
  SELECT * INTO ptr FROM model_pointer;
  IF NOT FOUND OR ptr.champion_id <> p_model THEN
    RAISE EXCEPTION 'assessment: model is not the champion';
  END IF;
  SELECT * INTO m FROM model_artifact WHERE id = p_model;
  INSERT INTO assessment (tenant_id, batch_id, batch_version, candidate_digest, model_id,
                          feature_version, policy_version, evidence, evidence_digest)
  VALUES (ns_cur_tenant(), p_batch, p_version, p_digest, p_model, m.feature_version,
          m.policy_version, p_evidence,
          encode(sha256(convert_to(p_evidence::text, 'UTF8')), 'hex'))
  RETURNING id INTO new_id;
  RETURN new_id;
END $$;

-- True only when the assessment is for this batch version and digest and its model is still the
-- champion (a promotion or rollback after the reviewer looked makes this false).
CREATE FUNCTION ns_assessment_current(p_assessment bigint, p_batch uuid, p_version integer,
                                      p_digest text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT EXISTS (
    SELECT 1 FROM assessment a
    JOIN model_pointer p ON p.champion_id = a.model_id
    JOIN model_artifact m ON m.id = a.model_id
    WHERE a.id = p_assessment AND a.batch_id = p_batch AND a.batch_version = p_version
      AND a.candidate_digest = p_digest AND a.policy_version = m.policy_version
      AND a.feature_version = m.feature_version);
$$;

-- Approve needs a recommendation from another subject for the same assessment and a current model.
CREATE FUNCTION ns_review_ok(p_assessment bigint, p_batch uuid, p_version integer, p_digest text,
                             p_not_by text, p_max_age integer) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT ns_assessment_current(p_assessment, p_batch, p_version, p_digest) AND EXISTS (
    SELECT 1 FROM audit_log
    WHERE event = 'review_recommend' AND actor <> p_not_by
      AND detail->>'batch' = p_batch::text AND (detail->>'version')::int = p_version
      AND detail->>'digest' = p_digest AND (detail->>'assessment')::bigint = p_assessment
      AND detail->>'verdict' = 'approve'
      AND at > now() - make_interval(secs => p_max_age));
$$;

-- History of one batch for the reviewer screen: decisions and audit rows that name the batch.
CREATE FUNCTION ns_batch_history(p_batch uuid) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT coalesce(jsonb_agg(x ORDER BY x->>'at'), '[]'::jsonb) FROM (
    SELECT jsonb_build_object('at', at, 'actor', actor, 'event', event,
                              'detail', detail - 'digest') AS x
      FROM audit_log WHERE detail->>'batch' = p_batch::text
    UNION ALL
    SELECT jsonb_build_object('at', decided_at, 'actor', reviewer, 'event', 'decision_' || verdict,
                              'detail', jsonb_build_object('version', batch_version))
      FROM decision WHERE batch_id = p_batch) s;
$$;

-- Model registry. Register a candidate (training login). Content is bound to its digest.
CREATE FUNCTION ns_model_register(p_digest text, p_feature text, p_policy text, p_proposer text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE new_id uuid := gen_random_uuid();
BEGIN
  INSERT INTO model_artifact (tenant_id, id, digest, feature_version, policy_version, proposer)
  VALUES (ns_cur_tenant(), new_id, p_digest, p_feature, p_policy, p_proposer);
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (ns_cur_tenant(), session_user, 'model_register',
          jsonb_build_object('model', new_id, 'digest', p_digest, 'proposer', p_proposer));
  RETURN new_id;
END $$;

-- First champion of a tenant. Only when no pointer exists.
CREATE FUNCTION ns_model_bootstrap(p_model uuid, p_actor text) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM model_pointer) THEN RAISE EXCEPTION 'pointer already exists'; END IF;
  UPDATE model_artifact SET state = 'champion' WHERE id = p_model AND state = 'candidate';
  IF NOT FOUND THEN RAISE EXCEPTION 'model is not a candidate'; END IF;
  INSERT INTO model_pointer (tenant_id, champion_id, generation) VALUES (ns_cur_tenant(), p_model, 1);
  INSERT INTO model_event (tenant_id, kind, model_id, generation, actor)
  VALUES (ns_cur_tenant(), 'bootstrap', p_model, 1, p_actor);
  RETURN 1;
END $$;

-- Record the shadow comparison result. The gate digest is the hash of the stored report.
CREATE FUNCTION ns_model_gate(p_model uuid, p_passed boolean, p_gate_digest text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  UPDATE model_artifact SET state = CASE WHEN p_passed THEN 'shadow_passed' ELSE 'shadow_failed' END,
                            gate_digest = p_gate_digest
  WHERE id = p_model AND state = 'candidate';
  IF NOT FOUND THEN RAISE EXCEPTION 'model is not a candidate'; END IF;
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (ns_cur_tenant(), session_user, 'model_gate',
          jsonb_build_object('model', p_model, 'passed', p_passed, 'gate', p_gate_digest));
END $$;

-- Promote: the model passed the gate, the actor is not its proposer, the pointer is not frozen,
-- and the caller saw the current pointer generation (compare and swap).
CREATE FUNCTION ns_model_promote(p_model uuid, p_expected_gen integer, p_actor text) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE ptr model_pointer%ROWTYPE; m model_artifact%ROWTYPE; cur model_artifact%ROWTYPE;
BEGIN
  SELECT * INTO ptr FROM model_pointer FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'no pointer'; END IF;
  IF ptr.frozen THEN RAISE EXCEPTION 'model pointer is frozen'; END IF;
  IF ptr.generation <> p_expected_gen THEN RAISE EXCEPTION 'stale pointer generation'; END IF;
  SELECT * INTO m FROM model_artifact WHERE id = p_model;
  IF NOT FOUND OR m.state <> 'shadow_passed' THEN RAISE EXCEPTION 'model has not passed the gate'; END IF;
  IF m.proposer = p_actor THEN RAISE EXCEPTION 'proposer cannot promote'; END IF;
  SELECT * INTO cur FROM model_artifact WHERE id = ptr.champion_id;
  IF m.feature_version <> cur.feature_version THEN RAISE EXCEPTION 'feature version differs'; END IF;
  UPDATE model_artifact SET state = 'retired' WHERE id = ptr.champion_id;
  UPDATE model_artifact SET state = 'champion' WHERE id = p_model;
  UPDATE model_pointer SET champion_id = p_model, generation = ptr.generation + 1;
  INSERT INTO model_event (tenant_id, kind, model_id, from_model, generation, actor)
  VALUES (ns_cur_tenant(), 'promote', p_model, ptr.champion_id, ptr.generation + 1, p_actor);
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (ns_cur_tenant(), p_actor, 'model_promote',
          jsonb_build_object('model', p_model, 'from', ptr.champion_id, 'generation', ptr.generation + 1));
  RETURN ptr.generation + 1;
END $$;

-- Roll back to a model that was champion before and has the same feature version.
CREATE FUNCTION ns_model_rollback(p_model uuid, p_expected_gen integer, p_actor text) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE ptr model_pointer%ROWTYPE; m model_artifact%ROWTYPE; cur model_artifact%ROWTYPE;
BEGIN
  SELECT * INTO ptr FROM model_pointer FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'no pointer'; END IF;
  IF ptr.generation <> p_expected_gen THEN RAISE EXCEPTION 'stale pointer generation'; END IF;
  IF ptr.champion_id = p_model THEN RAISE EXCEPTION 'model is already champion'; END IF;
  IF NOT EXISTS (SELECT 1 FROM model_event WHERE model_id = p_model AND kind IN ('bootstrap', 'promote')) THEN
    RAISE EXCEPTION 'model was never champion';
  END IF;
  SELECT * INTO m FROM model_artifact WHERE id = p_model;
  SELECT * INTO cur FROM model_artifact WHERE id = ptr.champion_id;
  IF m.feature_version <> cur.feature_version THEN RAISE EXCEPTION 'feature version differs'; END IF;
  UPDATE model_artifact SET state = 'retired' WHERE id = ptr.champion_id;
  UPDATE model_artifact SET state = 'champion' WHERE id = p_model;
  UPDATE model_pointer SET champion_id = p_model, generation = ptr.generation + 1;
  INSERT INTO model_event (tenant_id, kind, model_id, from_model, generation, actor)
  VALUES (ns_cur_tenant(), 'rollback', p_model, ptr.champion_id, ptr.generation + 1, p_actor);
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (ns_cur_tenant(), p_actor, 'model_rollback',
          jsonb_build_object('model', p_model, 'from', ptr.champion_id, 'generation', ptr.generation + 1));
  RETURN ptr.generation + 1;
END $$;

-- Freeze stops promotion (not rollback, which is the way out of a bad champion).
CREATE FUNCTION ns_model_freeze(p_on boolean, p_actor text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE ptr model_pointer%ROWTYPE;
BEGIN
  UPDATE model_pointer SET frozen = p_on RETURNING * INTO ptr;
  IF NOT FOUND THEN RAISE EXCEPTION 'no pointer'; END IF;
  INSERT INTO model_event (tenant_id, kind, model_id, generation, actor)
  VALUES (ns_cur_tenant(), CASE WHEN p_on THEN 'freeze' ELSE 'unfreeze' END, ptr.champion_id,
          ptr.generation, p_actor);
END $$;

-- Add a label. The service passes the verified person. The table checks status and method.
CREATE FUNCTION ns_label_add(p_batch uuid, p_status text, p_method text, p_verifier text) RETURNS bigint
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  INSERT INTO training_label (tenant_id, batch_id, status, method, verifier)
  VALUES (ns_cur_tenant(), p_batch, p_status, p_method, p_verifier)
  RETURNING id;
$$;
"""

FUNCS = {
    "ns_assessment_add(uuid, integer, text, uuid, jsonb)": ["ns_assessment"],
    "ns_assessment_current(bigint, uuid, integer, text)": ["ns_release", "ns_assessment"],
    "ns_review_ok(bigint, uuid, integer, text, text, integer)": ["ns_release"],
    "ns_batch_history(uuid)": ["ns_release"],
    "ns_model_register(text, text, text, text)": ["ns_training"],
    "ns_model_bootstrap(uuid, text)": ["ns_release"],
    "ns_model_gate(uuid, boolean, text)": ["ns_assessment"],
    "ns_model_promote(uuid, integer, text)": ["ns_release"],
    "ns_model_rollback(uuid, integer, text)": ["ns_release"],
    "ns_model_freeze(boolean, text)": ["ns_release"],
    "ns_label_add(uuid, text, text, text)": ["ns_release"],
}


def upgrade() -> None:
    op.execute(SQL)
    for t in TABLES:
        op.execute(f"""
ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {t} FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON {t}
  USING (tenant_id = nullif(current_setting('app.tenant', true), '')::uuid);
""")
    op.execute("""
GRANT SELECT ON assessment, model_artifact, model_pointer, model_event TO ns_release, ns_assessment;
GRANT SELECT ON training_label TO ns_assessment, ns_release;
GRANT SELECT ON training_eligible TO ns_training;
GRANT SELECT ON tenant TO ns_training;
REVOKE EXECUTE ON FUNCTION ns_cur_tenant() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_cur_tenant() TO ns_release, ns_assessment, ns_training;
""")
    for sig, roles in FUNCS.items():
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {sig} TO {', '.join(roles)}")


def downgrade() -> None:
    op.execute("""
DROP VIEW training_eligible;
DROP FUNCTION ns_label_add(uuid, text, text, text), ns_model_freeze(boolean, text),
  ns_model_rollback(uuid, integer, text), ns_model_promote(uuid, integer, text),
  ns_model_gate(uuid, boolean, text), ns_model_bootstrap(uuid, text),
  ns_model_register(text, text, text, text), ns_batch_history(uuid),
  ns_review_ok(bigint, uuid, integer, text, text, integer),
  ns_assessment_current(bigint, uuid, integer, text),
  ns_assessment_add(uuid, integer, text, uuid, jsonb), ns_cur_tenant();
DROP TABLE training_label, training_policy, assessment, model_event, model_pointer, model_artifact;
DROP FUNCTION append_only_guard(), model_guard();
REVOKE SELECT ON tenant FROM ns_training;
""")
