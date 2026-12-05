"""E12 (gap register): one model and one pointer per (tenant, domain), not one per tenant.

`model_artifact` and `model_pointer` get `domain_id`. The pointer key becomes (tenant_id, domain_id)
and its foreign key forces the champion to belong to the same domain. Promote, rollback, gate and
bootstrap read the domain from the model row. `ns_assessment_add` and the decision trigger read it
from the batch, so a batch can only be assessed and approved against the champion of its own domain.
`ns_model_register` and `ns_model_freeze` take an optional domain. A tenant with exactly one domain
may leave it out (the single domain is used). A tenant with several domains must name it.

Existing rows are assigned to the lowest domain id of their tenant. A tenant with several domains
gets a champion only for that one domain. The others have no champion, so they fail closed until a
person bootstraps a model for them.
"""
import importlib.util
import re
from pathlib import Path

from alembic import op

revision = "0011"
down_revision = "0010"

UP = """
CREATE FUNCTION ns_resolve_domain(p_domain uuid) RETURNS uuid
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE n integer; d uuid;
BEGIN
  IF p_domain IS NOT NULL THEN
    PERFORM 1 FROM identity_domain WHERE id = p_domain;
    IF NOT FOUND THEN RAISE EXCEPTION 'model: unknown domain'; END IF;
    RETURN p_domain;
  END IF;
  SELECT count(*), min(id::text)::uuid INTO n, d FROM identity_domain;
  IF n <> 1 THEN RAISE EXCEPTION 'model: name the domain (tenant has % domains)', n; END IF;
  RETURN d;
END $$;

-- Rows written without a domain get the single domain of the tenant. More than one: refused.
CREATE FUNCTION model_domain_default() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE n integer; d uuid; old text := current_setting('app.tenant', true);
BEGIN
  IF NEW.domain_id IS NULL THEN
    -- identity_domain is row-level protected: read it as the row's own tenant, then put the setting back
    PERFORM set_config('app.tenant', NEW.tenant_id::text, true);
    SELECT count(*), min(id::text)::uuid INTO n, d FROM identity_domain WHERE tenant_id = NEW.tenant_id;
    PERFORM set_config('app.tenant', coalesce(old, ''), true);
    IF n <> 1 THEN RAISE EXCEPTION 'model: name the domain (tenant has % domains)', n; END IF;
    NEW.domain_id := d;
  END IF;
  RETURN NEW;
END $$;

ALTER TABLE model_artifact ADD COLUMN domain_id uuid;
ALTER TABLE model_pointer ADD COLUMN domain_id uuid;
-- The migration login is subject to row security and sees no rows: lift it for the backfill only.
ALTER TABLE identity_domain NO FORCE ROW LEVEL SECURITY;
ALTER TABLE model_artifact NO FORCE ROW LEVEL SECURITY;
ALTER TABLE model_pointer NO FORCE ROW LEVEL SECURITY;
UPDATE model_artifact m SET domain_id =
  (SELECT min(id::text)::uuid FROM identity_domain d WHERE d.tenant_id = m.tenant_id);
UPDATE model_pointer p SET domain_id = (SELECT domain_id FROM model_artifact m
  WHERE m.tenant_id = p.tenant_id AND m.id = p.champion_id);
ALTER TABLE identity_domain FORCE ROW LEVEL SECURITY;
ALTER TABLE model_artifact FORCE ROW LEVEL SECURITY;
ALTER TABLE model_pointer FORCE ROW LEVEL SECURITY;

CREATE TRIGGER model_artifact_domain BEFORE INSERT ON model_artifact
  FOR EACH ROW EXECUTE FUNCTION model_domain_default();
CREATE TRIGGER model_pointer_domain BEFORE INSERT ON model_pointer
  FOR EACH ROW EXECUTE FUNCTION model_domain_default();

ALTER TABLE model_artifact ALTER COLUMN domain_id SET NOT NULL;
ALTER TABLE model_pointer ALTER COLUMN domain_id SET NOT NULL;
ALTER TABLE model_artifact
  ADD FOREIGN KEY (tenant_id, domain_id) REFERENCES identity_domain (tenant_id, id),
  DROP CONSTRAINT model_artifact_tenant_id_digest_key,
  ADD UNIQUE (tenant_id, domain_id, digest),
  ADD UNIQUE (tenant_id, domain_id, id);
ALTER TABLE model_pointer
  DROP CONSTRAINT model_pointer_pkey,
  DROP CONSTRAINT model_pointer_tenant_id_champion_id_fkey,
  ADD PRIMARY KEY (tenant_id, domain_id),
  ADD FOREIGN KEY (tenant_id, domain_id, champion_id)
    REFERENCES model_artifact (tenant_id, domain_id, id);

CREATE OR REPLACE FUNCTION model_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'model_artifact rows are never deleted'; END IF;
  IF (NEW.tenant_id, NEW.domain_id, NEW.id, NEW.digest, NEW.feature_version, NEW.policy_version,
      NEW.proposer) IS DISTINCT FROM
     (OLD.tenant_id, OLD.domain_id, OLD.id, OLD.digest, OLD.feature_version, OLD.policy_version,
      OLD.proposer) THEN
    RAISE EXCEPTION 'model identity fields are immutable';
  END IF;
  RETURN NEW;
END $$;

DROP FUNCTION ns_model_register(text, text, text, text);
CREATE FUNCTION ns_model_register(p_digest text, p_feature text, p_policy text, p_proposer text,
                                  p_domain uuid DEFAULT NULL)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE new_id uuid := gen_random_uuid(); d uuid := ns_resolve_domain(p_domain);
BEGIN
  INSERT INTO model_artifact (tenant_id, domain_id, id, digest, feature_version, policy_version, proposer)
  VALUES (ns_cur_tenant(), d, new_id, p_digest, p_feature, p_policy, p_proposer);
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (ns_cur_tenant(), session_user, 'model_register',
          jsonb_build_object('model', new_id, 'digest', p_digest, 'proposer', p_proposer, 'domain', d));
  RETURN new_id;
END $$;

-- First champion of a domain. Only when the domain has no pointer.
CREATE OR REPLACE FUNCTION ns_model_bootstrap(p_model uuid, p_actor text) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE d uuid;
BEGIN
  SELECT domain_id INTO d FROM model_artifact WHERE id = p_model;
  IF NOT FOUND THEN RAISE EXCEPTION 'model is not a candidate'; END IF;
  IF EXISTS (SELECT 1 FROM model_pointer WHERE domain_id = d) THEN
    RAISE EXCEPTION 'pointer already exists';
  END IF;
  UPDATE model_artifact SET state = 'champion' WHERE id = p_model AND state = 'candidate';
  IF NOT FOUND THEN RAISE EXCEPTION 'model is not a candidate'; END IF;
  INSERT INTO model_pointer (tenant_id, domain_id, champion_id, generation)
  VALUES (ns_cur_tenant(), d, p_model, 1);
  INSERT INTO model_event (tenant_id, kind, model_id, generation, actor)
  VALUES (ns_cur_tenant(), 'bootstrap', p_model, 1, p_actor);
  RETURN 1;
END $$;

CREATE OR REPLACE FUNCTION ns_model_promote(p_model uuid, p_expected_gen integer, p_actor text)
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE ptr model_pointer%ROWTYPE; m model_artifact%ROWTYPE; cur model_artifact%ROWTYPE;
BEGIN
  SELECT * INTO m FROM model_artifact WHERE id = p_model;
  IF NOT FOUND THEN RAISE EXCEPTION 'model has not passed the gate'; END IF;
  SELECT * INTO ptr FROM model_pointer WHERE domain_id = m.domain_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'no pointer'; END IF;
  IF ptr.frozen THEN RAISE EXCEPTION 'model pointer is frozen'; END IF;
  IF ptr.generation <> p_expected_gen THEN RAISE EXCEPTION 'stale pointer generation'; END IF;
  IF m.state <> 'shadow_passed' THEN RAISE EXCEPTION 'model has not passed the gate'; END IF;
  IF m.proposer = p_actor THEN RAISE EXCEPTION 'proposer cannot promote'; END IF;
  SELECT * INTO cur FROM model_artifact WHERE id = ptr.champion_id;
  IF m.feature_version <> cur.feature_version THEN RAISE EXCEPTION 'feature version differs'; END IF;
  UPDATE model_artifact SET state = 'retired' WHERE id = ptr.champion_id;
  UPDATE model_artifact SET state = 'champion' WHERE id = p_model;
  UPDATE model_pointer SET champion_id = p_model, generation = ptr.generation + 1
  WHERE domain_id = ptr.domain_id;
  INSERT INTO model_event (tenant_id, kind, model_id, from_model, generation, actor)
  VALUES (ns_cur_tenant(), 'promote', p_model, ptr.champion_id, ptr.generation + 1, p_actor);
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (ns_cur_tenant(), p_actor, 'model_promote',
          jsonb_build_object('model', p_model, 'from', ptr.champion_id,
                             'generation', ptr.generation + 1, 'domain', ptr.domain_id));
  RETURN ptr.generation + 1;
END $$;

CREATE OR REPLACE FUNCTION ns_model_rollback(p_model uuid, p_expected_gen integer, p_actor text)
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE ptr model_pointer%ROWTYPE; m model_artifact%ROWTYPE; cur model_artifact%ROWTYPE;
BEGIN
  SELECT * INTO m FROM model_artifact WHERE id = p_model;
  IF NOT FOUND THEN RAISE EXCEPTION 'model was never champion'; END IF;
  SELECT * INTO ptr FROM model_pointer WHERE domain_id = m.domain_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'no pointer'; END IF;
  IF ptr.generation <> p_expected_gen THEN RAISE EXCEPTION 'stale pointer generation'; END IF;
  IF ptr.champion_id = p_model THEN RAISE EXCEPTION 'model is already champion'; END IF;
  IF NOT EXISTS (SELECT 1 FROM model_event WHERE model_id = p_model AND kind IN ('bootstrap', 'promote')) THEN
    RAISE EXCEPTION 'model was never champion';
  END IF;
  SELECT * INTO cur FROM model_artifact WHERE id = ptr.champion_id;
  IF m.feature_version <> cur.feature_version THEN RAISE EXCEPTION 'feature version differs'; END IF;
  UPDATE model_artifact SET state = 'retired' WHERE id = ptr.champion_id;
  UPDATE model_artifact SET state = 'champion' WHERE id = p_model;
  UPDATE model_pointer SET champion_id = p_model, generation = ptr.generation + 1
  WHERE domain_id = ptr.domain_id;
  INSERT INTO model_event (tenant_id, kind, model_id, from_model, generation, actor)
  VALUES (ns_cur_tenant(), 'rollback', p_model, ptr.champion_id, ptr.generation + 1, p_actor);
  INSERT INTO audit_log (tenant_id, actor, event, detail)
  VALUES (ns_cur_tenant(), p_actor, 'model_rollback',
          jsonb_build_object('model', p_model, 'from', ptr.champion_id,
                             'generation', ptr.generation + 1, 'domain', ptr.domain_id));
  RETURN ptr.generation + 1;
END $$;

DROP FUNCTION ns_model_freeze(boolean, text);
CREATE FUNCTION ns_model_freeze(p_on boolean, p_actor text, p_domain uuid DEFAULT NULL) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE ptr model_pointer%ROWTYPE; d uuid := ns_resolve_domain(p_domain);
BEGIN
  UPDATE model_pointer SET frozen = p_on WHERE domain_id = d RETURNING * INTO ptr;
  IF NOT FOUND THEN RAISE EXCEPTION 'no pointer'; END IF;
  INSERT INTO model_event (tenant_id, kind, model_id, generation, actor)
  VALUES (ns_cur_tenant(), CASE WHEN p_on THEN 'freeze' ELSE 'unfreeze' END, ptr.champion_id,
          ptr.generation, p_actor);
END $$;

-- The batch must be held, and the model must be the champion of the batch's own domain.
CREATE OR REPLACE FUNCTION ns_assessment_add(p_batch uuid, p_version integer, p_digest text,
                                             p_model uuid, p_evidence jsonb) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE b batch%ROWTYPE; m model_artifact%ROWTYPE; ptr model_pointer%ROWTYPE; new_id bigint;
BEGIN
  SELECT * INTO b FROM batch WHERE id = p_batch;
  IF NOT FOUND OR b.state <> 'held' OR b.version <> p_version OR b.candidate_digest <> p_digest THEN
    RAISE EXCEPTION 'assessment: batch is not held at this version and digest';
  END IF;
  SELECT * INTO ptr FROM model_pointer WHERE domain_id = b.domain_id;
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

CREATE OR REPLACE FUNCTION ns_decision_bind() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE champion uuid; dom uuid; a assessment%ROWTYPE; m model_artifact%ROWTYPE;
BEGIN
  IF NEW.verdict <> 'approve' THEN RETURN NEW; END IF;
  SELECT domain_id INTO dom FROM batch WHERE tenant_id = NEW.tenant_id AND id = NEW.batch_id;
  SELECT champion_id INTO champion FROM model_pointer
   WHERE tenant_id = NEW.tenant_id AND domain_id = dom FOR SHARE;
  IF NOT FOUND THEN RAISE EXCEPTION 'decision: no champion model'; END IF;
  SELECT * INTO a FROM assessment WHERE tenant_id = NEW.tenant_id AND id = NEW.assessment_id;
  IF NOT FOUND OR a.batch_id <> NEW.batch_id OR a.batch_version <> NEW.batch_version
     OR a.candidate_digest <> NEW.candidate_digest OR a.model_id <> champion THEN
    RAISE EXCEPTION 'decision: assessment does not match the batch or the current champion model';
  END IF;
  SELECT * INTO m FROM model_artifact WHERE tenant_id = NEW.tenant_id AND id = champion;
  IF a.feature_version <> m.feature_version OR a.policy_version <> m.policy_version THEN
    RAISE EXCEPTION 'decision: assessment feature or policy version differs from the champion';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM audit_log
    WHERE tenant_id = NEW.tenant_id AND event = 'review_recommend'
      AND detail->>'batch' = NEW.batch_id::text AND (detail->>'version')::int = NEW.batch_version
      AND detail->>'digest' = NEW.candidate_digest AND (detail->>'assessment')::bigint = NEW.assessment_id
      AND detail->>'verdict' = 'approve' AND detail->>'by' <> NEW.reviewer
      AND at > now() - interval '1 hour') THEN
    RAISE EXCEPTION 'decision: no current recommendation from a different reviewer';
  END IF;
  RETURN NEW;
END $$;

-- Training reads one domain at a time: one day per (tenant, domain, date), domain as last column.
CREATE OR REPLACE VIEW training_eligible AS
SELECT DISTINCT ON (b.tenant_id, b.domain_id, a.evidence ->> 'date')
       b.tenant_id, b.id AS batch_id, a.id AS assessment_id, a.evidence -> 'features' AS features,
       a.evidence ->> 'date' AS day, b.domain_id
FROM batch b
JOIN decision d ON d.tenant_id = b.tenant_id AND d.batch_id = b.id AND d.verdict = 'approve'
JOIN assessment a ON a.tenant_id = b.tenant_id AND a.id = d.assessment_id
JOIN LATERAL (SELECT l.* FROM training_label l
              WHERE l.tenant_id = b.tenant_id AND l.batch_id = b.id
              ORDER BY l.id DESC LIMIT 1) l ON true
LEFT JOIN training_policy p ON p.tenant_id = b.tenant_id
WHERE b.state = 'reconciled'
  AND l.status = 'verified_clean'
  AND l.verifier <> d.reviewer
  AND now() - d.decided_at >= coalesce(p.label_delay, interval '7 days')
ORDER BY b.tenant_id, b.domain_id, a.evidence ->> 'date', d.decided_at DESC, b.id;

REVOKE ALL ON FUNCTION ns_resolve_domain(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_resolve_domain(uuid) TO ns_release, ns_assessment, ns_training;
REVOKE ALL ON FUNCTION model_domain_default() FROM PUBLIC;
REVOKE ALL ON FUNCTION ns_model_register(text, text, text, text, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_model_register(text, text, text, text, uuid) TO ns_training;
REVOKE ALL ON FUNCTION ns_model_freeze(boolean, text, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_model_freeze(boolean, text, uuid) TO ns_release;
"""

DOWN = """
ALTER TABLE model_pointer DROP CONSTRAINT model_pointer_pkey,
  DROP CONSTRAINT model_pointer_tenant_id_domain_id_champion_id_fkey,
  ADD PRIMARY KEY (tenant_id),
  ADD FOREIGN KEY (tenant_id, champion_id) REFERENCES model_artifact (tenant_id, id);
ALTER TABLE model_artifact DROP CONSTRAINT model_artifact_tenant_id_domain_id_digest_key,
  DROP CONSTRAINT model_artifact_tenant_id_domain_id_id_key,
  DROP CONSTRAINT model_artifact_tenant_id_domain_id_fkey,
  ADD UNIQUE (tenant_id, digest);
DROP TRIGGER model_artifact_domain ON model_artifact;
DROP TRIGGER model_pointer_domain ON model_pointer;
ALTER TABLE model_pointer DROP COLUMN domain_id;
ALTER TABLE model_artifact DROP COLUMN domain_id;
DROP FUNCTION model_domain_default(), ns_resolve_domain(uuid);
REVOKE ALL ON FUNCTION ns_model_register(text, text, text, text), ns_model_freeze(boolean, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ns_model_register(text, text, text, text) TO ns_training;
GRANT EXECUTE ON FUNCTION ns_model_freeze(boolean, text) TO ns_release;
"""


def _src(mod: str, attr: str) -> str:
    spec = importlib.util.spec_from_file_location(mod, Path(__file__).with_name(f"{mod}.py"))
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return str(getattr(m, attr))


def _old(mod: str, name: str, attr: str = "SQL") -> str:
    """The function text as the earlier migration wrote it (so downgrade restores it exactly)."""
    hit = re.search(rf"CREATE (?:OR REPLACE )?FUNCTION {name}\(.*?\$\$;", _src(mod, attr), re.S)
    assert hit, name
    return hit.group(0).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION")


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    six, nine = "0006_review_adapt", "0009_gap_review_safety"
    for n in ("model_guard", "ns_model_bootstrap", "ns_model_promote", "ns_model_rollback",
              "ns_assessment_add"):
        op.execute(_old(six, n))
    op.execute(_old(nine, "ns_decision_bind", "UP"))
    op.execute("DROP FUNCTION ns_model_register(text, text, text, text, uuid), "
               "ns_model_freeze(boolean, text, uuid)")
    for n in ("ns_model_register", "ns_model_freeze"):
        op.execute(_old(six, n).replace("OR REPLACE ", ""))
    op.execute("DROP VIEW training_eligible")
    view = re.search(r"CREATE OR REPLACE VIEW training_eligible AS.*?;\n", _src(nine, "UP"), re.S)
    assert view
    op.execute(view.group(0).replace("OR REPLACE ", ""))
    op.execute("GRANT SELECT ON training_eligible TO ns_training")
    op.execute(DOWN)
