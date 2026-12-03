"""Mutation check (QA-02): break one safety rule at a time. The test suite must then fail.

Run: uv run python scripts/mutation_check.py   (PostgreSQL must be running)
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REL = "nullshift/control/release.py"

# (name, kind, a, b[, file]): source mutations replace text `a` with `b` in `file`
# (default release.py, path relative to src/).
# SQL mutations run statement `a` against the fresh test database before tests start;
# `b` is a statement that undoes cluster-wide changes.
MUTATIONS = [
    ("skip version check", "src", 'batch["version"] != version', "False"),
    # Two independent digest checks exist since M1b (batch row and manifest row). Remove both.
    ("skip digest check (both checks)", "src",
     ('batch["candidate_digest"] != digest', 'manifest["manifest_digest"] != digest'),
     ("False", "False")),
    ("skip domain pointer check", "src",
     'domain["approved_generation"] != base or domain["reconciled_generation"] != base', "False"),
    # Approve takes the batch lock first while reject takes the domain lock first: deadlock risk.
    ("approve locks batch before domain", "src",
     "        batch, domain = _lock(cur, batch_id)",
     ('        cur.execute("SELECT 1 FROM batch WHERE id = %s FOR UPDATE", (batch_id,))\n'
      "        batch, domain = _lock(cur, batch_id)")),
    ("owner not forced under RLS", "sql",
     "ALTER TABLE identity_domain NO FORCE ROW LEVEL SECURITY; GRANT ALL ON identity_domain TO ns_owner", ""),
    ("tenant policy on batch allows all rows", "sql",
     "ALTER POLICY tenant_isolation ON batch USING (true)", ""),
    ("drop batch transition guard", "sql", "DROP TRIGGER batch_guard ON batch", ""),
    ("drop one-release-per-generation key", "sql",
     "ALTER TABLE outbox DROP CONSTRAINT outbox_tenant_id_domain_id_release_generation_key", ""),
    ("publisher may read candidate batches", "sql", "GRANT SELECT ON batch TO ns_publisher", ""),
    ("publisher bypasses RLS", "sql", "ALTER ROLE ns_publisher BYPASSRLS",
     "ALTER ROLE ns_publisher NOBYPASSRLS"),
    ("ingestion may insert any state", "sql",
     "DROP POLICY ingestion_receiving_only ON batch", ""),
    # --- ingestion (M1b) ---
    ("approve ignores blocking integrity violations", "src",
     'if manifest["blocking_violations"] > 0:', "if False:"),
    ("approve does not need a manifest", "src",
     'if manifest is None or manifest["manifest_digest"] != digest:', "if False:"),
    ("client skips the row count proof", "src", "if rows != info[\"rows\"]:", "if False:",
     "nullshift/ingest/hr_client.py"),
    ("client skips part digest check", "src",
     'if sha256_hex(raw) != info["part_digests"][part]:', "if False:",
     "nullshift/ingest/hr_client.py"),
    ("client accepts conflicting duplicate part", "src",
     "if got[part] != raw:", "if False:", "nullshift/ingest/hr_client.py"),
    ("client ignores the pinned generation", "src",
     "if pgen != gen or sid != info[\"snapshot_id\"]:", "if False:",
     "nullshift/ingest/hr_client.py"),
    ("absence in a snapshot counts as deletion", "src",
     'removed = [i for i in gone if i not in set(deleted)]',
     'removed = []; deleted = gone', "nullshift/ingest/diff.py"),
    ("cycle rule is switched off", "src",
     'add("manager_cycle", min(cycle), rules.cycle)', "pass", "nullshift/ingest/integrity.py"),
    ("store skips the digest check on read", "src",
     "if sha256_hex(data) != digest:", "if False:", "nullshift/artifacts/store.py"),
    ("seal accepts a delta from the wrong predecessor", "src",
     "if info[\"from_generation\"] != base_source_gen:", "if False:", "nullshift/ingest/seal.py"),
    ("recheck skips the manifest hash", "src",
     'if (hashlib.sha256(text).hexdigest() != row["candidate_digest"]',
     'if (False', "nullshift/ingest/verify.py"),
    ("duplicate IDs across parts are accepted", "src",
     'if r["id"] in seen:', "if False:", "nullshift/ingest/seal.py"),
    ("ingestion may move batches to any state", "sql",
     "DROP POLICY ingestion_seal_only ON batch", ""),
    ("assessment may move batches to any state", "sql",
     "DROP POLICY assessment_hold_only ON batch", ""),
    # --- delivery (M1c) ---
    ("publisher skips the ATTEMPTED record", "src",
     'self._fn(conn, tenant, "SELECT ns_op_attempt(%s, %s)", oid, fence)  # committed', "pass",
     "nullshift/delivery/publisher.py"),
    ("ambiguous failure is treated as not sent (blind retry)", "src",
     "raise Ambiguous(type(e).__name__) from e", "raise NotSent(str(e)) from e",
     "nullshift/delivery/target.py"),
    ("fencing token is not checked", "sql",
     ("CREATE OR REPLACE FUNCTION ns_fence_ok(p_domain uuid, p_fence bigint) RETURNS void "
     "LANGUAGE sql SECURITY DEFINER AS 'SELECT 1'"), ""),
    ("reconciler advances without readback proof", "src",
     'applied = (rb.state == "complete" and rb.digest == r["payload_digest"]',
     'applied = True or (rb.state == "complete" and rb.digest == r["payload_digest"]',
     "nullshift/delivery/reconciler.py"),
    ("reconciler ignores an unauthentic readback", "src",
     "if rb is None:  # unreachable or unauthentic: change nothing", "if False:",
     "nullshift/delivery/reconciler.py"),
    ("gateway skips the activation recheck", "src",
     ('body = verify_view(store, g.tenant, v, v["parts"])',
      'if hashlib.sha256(body).hexdigest() != act["canonical_digest"]:'),
     ('body = b""', "if False:"), "nullshift/gateway/app.py"),
    ("gateway serves the current generation instead of the pinned one", "sql",
     ("CREATE OR REPLACE FUNCTION ns_gw_reader(p_lease uuid) RETURNS jsonb LANGUAGE sql "
     "SECURITY DEFINER SET search_path = public, pg_temp AS $$ SELECT jsonb_build_object("
     "'generation', a.release_generation, 'batch', a.batch_id, 'domain', a.domain_id, "
     "'canonical_digest', a.canonical_digest, 'row_count', a.row_count) FROM "
     "generation_activation a JOIN reader_lease r ON r.domain_id = a.domain_id "
     "WHERE r.id = p_lease AND a.state = 'active' $$"), ""),
    ("activation does not compare the verified digest", "sql",
     ("DO $$ DECLARE d text; BEGIN SELECT pg_get_functiondef("
     "'ns_gw_activate(uuid,text,text)'::regprocedure) INTO d; EXECUTE replace(d, "
     "'IF m.canonical_digest IS DISTINCT FROM p_digest THEN', 'IF false THEN'); END $$"), ""),
    ("gateway ignores cursor expiry", "src", 'if p["e"] < time.time():', "if False:",
     "nullshift/gateway/app.py"),
    ("publisher ignores the domain lease", "src", "if fence is None:", "if False:",
     "nullshift/delivery/publisher.py"),
    ("release role may publish directly", "sql",
     "DROP POLICY release_decides_held_only ON batch", ""),
    ("reconciler may move the pointer directly", "sql",
     "GRANT UPDATE (reconciled_generation) ON identity_domain TO ns_reconciler", ""),
    ("gateway may read batches", "sql", "GRANT SELECT ON batch TO ns_gateway", ""),
    ("publisher does not rotate the starting tenant", "src",
     "k = self._turn % max(len(tenants), 1)", "k = 0", "nullshift/delivery/publisher.py"),
    ("publisher may write operations directly", "sql",
     "GRANT UPDATE ON operation TO ns_publisher", ""),
    # --- identity (M1d) ---
    ("recommendation check ignores who recommended (self-approval)", "sql",
     ("CREATE OR REPLACE FUNCTION ns_has_recommendation(p_batch uuid, p_version integer, "
      "p_digest text, p_not_by text, p_max_age integer) RETURNS boolean LANGUAGE sql STABLE "
      "SECURITY DEFINER SET search_path = public, pg_temp AS $$ SELECT EXISTS (SELECT 1 FROM "
      "audit_log WHERE event = 'review_recommend' AND detail->>'batch' = p_batch::text AND "
      "(detail->>'version')::int = p_version AND detail->>'digest' = p_digest AND "
      "detail->>'verdict' = 'approve' AND at > now() - make_interval(secs => p_max_age)); $$"),
     ""),
    ("recommendation check ignores age (stale approval)", "sql",
     ("CREATE OR REPLACE FUNCTION ns_has_recommendation(p_batch uuid, p_version integer, "
      "p_digest text, p_not_by text, p_max_age integer) RETURNS boolean LANGUAGE sql STABLE "
      "SECURITY DEFINER SET search_path = public, pg_temp AS $$ SELECT EXISTS (SELECT 1 FROM "
      "audit_log WHERE event = 'review_recommend' AND actor <> p_not_by AND "
      "detail->>'batch' = p_batch::text AND (detail->>'version')::int = p_version AND "
      "detail->>'digest' = p_digest AND detail->>'verdict' = 'approve'); $$"), ""),
    ("token scope is not checked", "src", "row[\"domain_id\"] not in p.domains", "False",
     "nullshift/auth/release.py"),
    ("approve does not need the approver role", "src", '"approver" in p.roles', "True",
     "nullshift/auth/release.py"),
    ("token audience is not checked", "src", '"aud"]}', '"aud"], "verify_aud": False}',
     "nullshift/auth/tokens.py"),
]


def pytest(extra: list[str], env: dict[str, str]) -> int:
    cmd = [sys.executable, "-m", "pytest", "tests", "-q", "-x", "-p", "no:cacheprovider", *extra]
    return subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, check=False).returncode


def main() -> int:
    env = {**os.environ}
    if pytest([], env) != 0:
        print("baseline suite fails, fix it first")
        return 2
    print("baseline: pass")
    survived: list[str] = []
    ran = 0
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, kind, a, b, *rest in MUTATIONS:
        if only not in name:
            continue
        ran += 1
        run_env = dict(env)
        extra: list[str] = []
        tmp = None
        if kind == "src":
            tmp = Path(tempfile.mkdtemp())
            shutil.copytree(ROOT / "src" / "nullshift", tmp / "nullshift")
            f = tmp / (rest[0] if rest else REL)
            text = f.read_text()
            for x, y in zip(*(a, b) if isinstance(a, tuple) else ((a,), (b,)), strict=True):
                assert x in text, x
                text = text.replace(x, y, 1)
            f.write_text(text)
            extra = ["-o", f"pythonpath={tmp}"]
        else:
            run_env["NS_MUTATION_SQL"] = a
        try:
            code = pytest(extra, run_env)
        finally:
            if tmp:
                shutil.rmtree(tmp)
            if kind == "sql" and b:
                import psycopg
                pw = (ROOT / "var/secrets/nsadmin").read_text().strip()
                psycopg.connect(f"host=127.0.0.1 port=54329 dbname=postgres user=nsadmin password={pw}",
                                autocommit=True).execute(b)  # type: ignore[call-overload]
        verdict = "detected" if code != 0 else "SURVIVED"
        print(f"{verdict:9} {name}")
        if code == 0:
            survived.append(name)
    print(f"{ran - len(survived)}/{ran} mutations detected")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
