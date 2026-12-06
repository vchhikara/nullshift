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


FN_TARGETS: dict[str, tuple[str, str]] = {}  # fn_replace SQL -> (signature, old text), for the preflight


def fn_replace(sig: str, old: str, new: str) -> str:
    """SQL that rewrites one stored function with `old` replaced by `new`."""
    sql = ("DO $$ DECLARE d text; BEGIN SELECT pg_get_functiondef('" + sig + "'::regprocedure) INTO d; "
            "IF position(" + repr(old).replace('"', "'") + " in d) = 0 THEN RAISE EXCEPTION 'mutation text not found'; END IF; "
            "EXECUTE replace(d, " + repr(old).replace('"', "'") + ", " + repr(new).replace('"', "'") + "); END $$")
    FN_TARGETS[sql] = (sig, old)
    return sql


def view_without(old: str, new: str = "") -> str:
    """SQL that recreates the training_eligible view from the migration text with `old` replaced."""
    text = (ROOT / "migrations/versions/0009_gap_review_safety.py").read_text()
    sql = text[text.index("CREATE OR REPLACE VIEW training_eligible"):]
    sql = sql[:sql.index(";") + 1].replace("CREATE OR REPLACE VIEW", "CREATE VIEW", 1)
    assert old in sql, old
    return ("DROP VIEW training_eligible; " + sql.replace(old, new, 1)
            + " GRANT SELECT ON training_eligible TO ns_training;")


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
    ("lease renewal revives an expired lease", "sql",
     fn_replace("ns_renew_lease(uuid,bigint,integer)", "AND expires_at > clock_timestamp()", "AND true"), ""),
    ("lease renewal ignores the fencing token", "sql",
     fn_replace("ns_renew_lease(uuid,bigint,integer)", "token = p_fence", "token >= 0"), ""),
    ("publisher does not renew its lease", "src",
     "with Heartbeat(self.connect, tenant, domain, fence, self.lease_ttl):", "if True:",
     "nullshift/delivery/publisher.py"),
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
     fn_replace("ns_review_ok(bigint,uuid,integer,text,text,integer)", "actor <> p_not_by", "true"), ""),
    ("recommendation check ignores age (stale approval)", "sql",
     fn_replace("ns_review_ok(bigint,uuid,integer,text,text,integer)",
                "AND at > now() - make_interval(secs => p_max_age)", ""), ""),
    ("token scope is not checked", "src", "row[\"domain_id\"] not in p.domains", "False",
     "nullshift/auth/release.py"),
    ("approve does not need the approver role", "src", '"approver" in p.roles', "True",
     "nullshift/auth/release.py"),
    ("token audience is not checked", "src", '"aud"]}', '"aud"], "verify_aud": False}',
     "nullshift/auth/tokens.py"),
    # --- review and adaptation (M4) ---
    ("assessment is not tied to the current model", "sql",
     fn_replace("ns_assessment_current(bigint,uuid,integer,text)",
                "JOIN model_pointer p ON p.champion_id = a.model_id", "JOIN model_pointer p ON true"), ""),
    ("approval ignores which assessment was recommended", "sql",
     fn_replace("ns_review_ok(bigint,uuid,integer,text,text,integer)",
                "AND (detail->>'assessment')::bigint = p_assessment", ""), ""),
    ("decision trigger does not lock the model pointer", "sql",
     fn_replace("ns_decision_bind()", " FOR SHARE", ""), ""),
    ("decision trigger is dropped", "sql", "DROP TRIGGER decision_bind ON decision", ""),
    ("decision trigger ignores the champion model", "sql",
     fn_replace("ns_decision_bind()", "OR a.model_id <> champion", ""), ""),
    ("assessment ignores batch version and digest", "sql",
     fn_replace("ns_assessment_current(bigint,uuid,integer,text)",
                "AND a.candidate_digest = p_digest", ""), ""),
    ("promotion lets the proposer promote", "sql",
     fn_replace("ns_model_promote(uuid,integer,text)", "IF m.proposer = p_actor THEN", "IF false THEN"), ""),
    ("promotion ignores the pointer generation", "sql",
     fn_replace("ns_model_promote(uuid,integer,text)", "IF ptr.generation <> p_expected_gen THEN",
                "IF false THEN"), ""),
    ("promotion ignores the shadow gate", "sql",
     fn_replace("ns_model_promote(uuid,integer,text)", "m.state <> 'shadow_passed'", "false"), ""),
    ("promotion ignores freeze", "sql",
     fn_replace("ns_model_promote(uuid,integer,text)", "IF ptr.frozen THEN", "IF false THEN"), ""),
    ("rollback accepts a model that was never champion", "sql",
     fn_replace("ns_model_rollback(uuid,integer,text)", "IF NOT EXISTS (SELECT 1 FROM model_event",
                "IF false AND NOT EXISTS (SELECT 1 FROM model_event"), ""),
    ("eligibility lets the approver verify", "sql", view_without("AND l.verifier <> d.reviewer"), ""),
    ("eligibility ignores the label delay", "sql",
     view_without("AND now() - d.decided_at >= coalesce(p.label_delay, interval '7 days')"), ""),
    ("eligibility accepts any label status", "sql", view_without("AND l.status = 'verified_clean'"), ""),
    ("eligibility accepts any batch state", "sql",
     view_without("WHERE b.state = 'reconciled'", "WHERE true"), ""),
    ("eligibility accepts rejected decisions", "sql",
     view_without("AND d.verdict = 'approve'"), ""),
    ("eligibility ignores later fault labels", "sql",
     view_without("ORDER BY l.id DESC LIMIT 1", "ORDER BY l.id ASC LIMIT 1"), ""),
    ("eligibility ignores the assessment the approval names", "sql",
     view_without("JOIN assessment a ON a.tenant_id = b.tenant_id AND a.id = d.assessment_id",
                  "JOIN assessment a ON a.tenant_id = b.tenant_id AND a.batch_id = b.id"), ""),
    ("eligibility returns many rows for one day", "sql",
     view_without("DISTINCT ON (b.tenant_id, a.evidence ->> 'date')", ""), ""),
    ("decision trigger accepts the approver's own recommendation", "sql",
     fn_replace("ns_decision_bind()", "<> coalesce(NEW.reviewer_subject, NEW.reviewer)", "IS NOT NULL"), ""),
    ("decision trigger accepts an old recommendation", "sql",
     fn_replace("ns_decision_bind()", "AND at > now() - interval '1 hour'", "AND true"), ""),
    ("decision trigger accepts a reject recommendation", "sql",
     fn_replace("ns_decision_bind()", "AND detail->>'verdict' = 'approve'", "AND true"), ""),
    ("decision trigger needs no recommendation", "sql",
     fn_replace("ns_decision_bind()", "IF NOT EXISTS (", "IF false AND NOT EXISTS ("), ""),
    ("operation ID ignores the domain", "src",
     'f"{tenant}|{domain}|{target}|{release_generation}|{action}"', 'f"{tenant}|{target}|{release_generation}|{action}"',
     "nullshift/delivery/publisher.py"),
    ("publisher ignores the stored operation ID", "src",
     'oid = UUID(str(info["op"]))', "pass", "nullshift/delivery/publisher.py"),
    ("training may raise the database cap", "src",
     "return policy if wanted is None else min(policy, wanted)", "return policy if wanted is None else wanted",
     "nullshift/training/eligibility.py"),
    ("adaptation keeps repeated days", "src",
     "if r[0] not in seen:\n            seen.add(r[0])", "if r[0] not in seen:\n            pass",
     "nullshift/training/eligibility.py"),
    ("reconciler skips manual recovery batches", "src",
     "AND b.state IN ('publishing', 'uncertain', 'manual_recovery')", "AND b.state IN ('publishing', 'uncertain')",
     "nullshift/delivery/reconciler.py"),
    ("decision trigger compares names, not subjects", "sql",
     fn_replace("ns_decision_bind()", "coalesce(detail->>'by_subject', detail->>'by')", "detail->>'by'"), ""),
    ("assessment ignores the batch state", "sql",
     fn_replace("ns_assessment_current(bigint,uuid,integer,text)", "AND b.state = 'held'", "AND true"), ""),
    ("promote ignores the champion in the gate report", "sql",
     fn_replace("ns_model_promote(uuid,integer,text)", "m.gate_champion IS DISTINCT FROM ptr.champion_id", "false"), ""),
    ("stop guard removed", "sql", "DROP TRIGGER stop_guard ON operation", ""),
    ("abandon ignores expiry", "sql",
     fn_replace("ns_release_abandon(uuid,text)", "IF NOT stopped AND o.expires_at > now() THEN", "IF false THEN"), ""),
    ("approved pointer moves back unguarded", "sql",
     fn_replace("domain_guard()", "IF NOT EXISTS (SELECT 1 FROM outbox WHERE tenant_id = OLD.tenant_id",
                "IF false AND NOT EXISTS (SELECT 1 FROM outbox WHERE tenant_id = OLD.tenant_id"), ""),
    ("decision bind ignores the batch domain", "sql",
     fn_replace("ns_decision_bind()", "AND domain_id = dom FOR SHARE", "FOR SHARE"), ""),
    ("state advance accepts an unchecked batch", "sql",
     fn_replace("ns_scoring_state_add(uuid, uuid, text, text)", "ELSIF NOT EXISTS", "ELSIF false AND NOT EXISTS"), ""),
    ("reasons use all-history percentiles", "src", "h = m.ctx.get(bank.context(iso))", "h = None",
     "nullshift/review/evidence.py"),
    ("rate limit never limits", "src", "if len(q) >= self.limit:", "if False:", "nullshift/review/ratelimit.py"),
    ("no-reason text removed", "src", 'NO_REASON = "no single reason found"', 'NO_REASON = "none"',
     "nullshift/review/labels.py"),
    ("label endpoint skips the decider check", "src", "if cur.fetchone():", "if False:", "nullshift/review/lifecycle.py"),
    ("shadow ignores a lost family", "src", 'if v["challenger"] < v["champion"]:', "if False:", "nullshift/training/shadow.py"),
    ("relabel ignores used days", "src", 'if w["day"] in used:', "if True:", "nullshift/training/relabel.py"),
    ("ingest worker ignores the lock", "src", "if not (got and got[0]):", "if False:", "nullshift/worker.py"),
    ("privileged grant is no hold", "src", 'if impact.get("privileged_grants"):', "if False:", "nullshift/review/assess.py"),
    ("orphan cleanup ignores a retried file", "src", "            os.utime(final)  # a retry", "            pass  # a retry",
     "nullshift/artifacts/store.py"),
    ("orphan cleanup has no grace period", "src", "        if grace_s < 60:", "        if grace_s < 0:",
     "nullshift/artifacts/store.py"),
    ("artifact encryption drops the binding data", "src", 'encrypt(nonce, data, f"{tenant}/{digest}".encode())',
     "encrypt(nonce, data, None)", "nullshift/artifacts/store.py"),
    ("audit chain ignores the previous hash", "src", "hashlib.sha256((prev + json.dumps(", "hashlib.sha256((json.dumps(",
     "nullshift/obs/auditchain.py"),
    ("health window ignores the last cycle length", "src", "return 3 * interval + 30 + 2 * last_duration",
     "return 3 * interval + 30", "nullshift/health.py"),
    ("a model may label data", "sql",
     "ALTER TABLE training_label DROP CONSTRAINT training_label_method_check", ""),
    ("training login may read batches", "sql", "GRANT SELECT ON batch TO ns_training", ""),
    ("training login may move the pointer", "sql", "GRANT UPDATE ON model_pointer TO ns_training", ""),
    ("artifact load skips the digest check", "src",
     "if hashlib.sha256(data).hexdigest() != digest:", "if False:", "nullshift/training/artifact.py"),
    ("artifact load skips the refit comparison", "src",
     'if not same or list(th) != list(d["thresholds"]):', "if False:", "nullshift/training/artifact.py"),
    ("artifact load skips the anchor check", "src",
     'if _anchor_digest(train, cal, d["anchor_n"], d["anchor_cal_n"]) != d["anchor_digest"]:',
     "if False:", "nullshift/training/artifact.py"),
    ("router check never fires", "src", "            if x > cut:", "            if False:", "nullshift/training/artifact.py"),
    ("router drops the n_priv privileged check", "src",
     '"privileged_exposure_n_priv": {"signal": "n_priv", "alpha": 12 / 151, "family": "privileged_exposure"}}}',
     '"privileged_exposure_n_priv": {"signal": "n_chg", "alpha": 12 / 151, "family": "privileged_exposure"}}}',
     "nullshift/training/artifact.py"),
    ("router drops the integrity rule", "src", 'return fired + (["graph_corruption"] if rule else [])',
     "return fired", "nullshift/training/artifact.py"),
    ("router hold ignores the checks", "src", "return bool(self.route(iso, f, rule))", "return False",
     "nullshift/training/artifact.py"),
    ("router load skips the cut comparison", "src",
     'if list(cuts) != list(rt["cuts"]) or any(abs(cuts[k] - rt["cuts"][k]) > TOL for k in cuts):',
     "if False:", "nullshift/training/artifact.py"),
    ("adaptation cap is ignored", "src", "cap = int(max_fraction * len(anchor))", "cap = len(eligible)",
     "nullshift/training/eligibility.py"),
    ("shadow gate ignores lost severe cases", "src",
     'if n["fault_held"] < c["fault_held"]:', "if False:", "nullshift/training/shadow.py"),
    ("shadow gate ignores added false holds", "src",
     'if n["false_holds"] > c["false_holds"]:', "if False:", "nullshift/training/shadow.py"),
    ("training has no memory limit", "src",
     "resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))", "pass",
     "nullshift/training/runner.py"),
    ("training has no time limit", "src", "timeout=timeout,", "timeout=None,",
     "nullshift/training/runner.py"),
    ("reject needs no batch role", "src", 'bool(p.roles & {"reviewer", "approver"})', "bool(p.roles)",
     "nullshift/auth/release.py"),
    ("model actions need no model role", "src", "if role not in p.roles:", "if False:",
     "nullshift/auth/models.py"),
    ("labels need no verifier role", "src", '"verifier" in p.roles', "True", "nullshift/auth/models.py"),
    ("artifacts are plain unless switched on", "src", 'os.environ.get("NS_ARTIFACT_ENCRYPT") != "0"',
     'os.environ.get("NS_ARTIFACT_ENCRYPT") == "1"', "nullshift/artifacts/store.py"),
    ("encrypted file does not bind tenant and digest", "src",
     ("nonce, data, f\"{tenant}/{digest}\".encode())", "raw[20:], f\"{tenant}/{digest}\".encode())"),
     ("nonce, data, b\"\")", "raw[20:], b\"\")"), "nullshift/artifacts/store.py"),
    ("audit verify ignores the stored head", "src", "info != expected_head", "False",
     "nullshift/obs/auditstore.py"),
    ("audit verify ignores a gap in the line numbers", "src",
     "if seqs and seqs != list(range(seqs[0], seqs[0] + len(seqs))) or (seqs and seqs[0] != 1):", "if False:",
     "nullshift/obs/auditstore.py"),
    ("audit shipper forgets what the store holds", "src", 'h["cursor"].get(table, 0)', "0",
     "nullshift/obs/auditstore.py"),
    ("screen shows raw employee ids", "src", 'if i in nm else ps(p, i))', 'if i in nm else i)',
     "nullshift/review/app.py"),
    ("screen ignores the token domains", "src",
     '"SELECT * FROM batch WHERE id = %s AND domain_id = ANY(%s)"',
     '"SELECT * FROM batch WHERE id = %s AND (%s::uuid[] IS NOT NULL)"', "nullshift/review/app.py"),
    ("seasonal score left out of the combined score", "src",
     'COMBINED = ("bank", "iforest", "designation", "seasonal")',
     'COMBINED = ("bank", "iforest", "designation")', "nullshift/detect/bank.py"),
    ("bank score takes the largest tail", "src",
     '"bank": float(np.mean(sorted((_tail(pool[k], f[k]) for k in BANK_FEATS), reverse=True)[:2])),',
     '"bank": max(_tail(pool[k], f[k]) for k in BANK_FEATS),', "nullshift/detect/bank.py"),
    # fault family tag and per-family selection report (tests/opsml/test_selection.py)
    ("a family can sit on a label that is not a verified fault", "sql",
     "ALTER TABLE training_label DROP CONSTRAINT training_label_fault_family_check", ""),
    ("label route lets a family go with any status", "src", ' and j["status"] == "verified_fault")', ')',
     "nullshift/review/lifecycle.py"),
    ("selection report is readable without the model approver role", "src",
     '    _need(p, "model_approver")\n    with tenant_tx(conn, p.tenant) as cur:\n        cur.execute("SELECT ns_selection',
     '    with tenant_tx(conn, p.tenant) as cur:\n        cur.execute("SELECT ns_selection',
     "nullshift/training/selection.py"),
    ("selection report is written without the model approver role", "src",
     '    _need(p, "model_approver")\n    with tenant_tx(conn, p.tenant) as cur:\n        cur.execute("INSERT',
     '    with tenant_tx(conn, p.tenant) as cur:\n        cur.execute("INSERT',
     "nullshift/training/selection.py"),
    ("selection report skips the audit log event", "src", '"selection_report", json.dumps', '"selection_skipped", json.dumps',
     "nullshift/training/selection.py"),
    ("selection prefers the challenger on a tie", "src", 'v["challenger"] > v["champion"]', 'v["challenger"] >= v["champion"]',
     "nullshift/training/selection.py"),
    # F11 and F15 (synthetic fields and catalog)
    ("tier-3 grant no longer forces a hold", "src", 'if impact.get("tier3_grants"):', "if False:",
     "nullshift/review/assess.py"),
    ("forbidden entitlement pair is never flagged", "src", "if {x, y} <= c and not {x, y} <= b]", "if False]",
     "nullshift/impact/evaluate.py"),
    ("catalog digest is not checked", "src", 'if doc.get("digest") != digest_of(doc):', "if False:",
     "nullshift/impact/catalog.py"),
    ("cost center that disagrees with the department is ignored", "src",
     'f["n_cc_mis"] += bool(cc and dcc.get(new["department"]) not in (None, cc))', 'f["n_cc_mis"] += 0',
     "nullshift/detect/features.py"),
    ("integrity refuses the optional fields", "src",
     "if not set(FIELDS) <= set(r) <= set(ALL_FIELDS):", "if set(r) != set(FIELDS):",
     "nullshift/ingest/integrity.py"),
]


def pytest(extra: list[str], env: dict[str, str]) -> tuple[int, str]:
    """Run the suite until the first failure. Return the exit code and the first failing test."""
    paths = os.environ.get("NS_MUT_PATHS", "tests").split()  # narrow the suite for a quick run
    cmd = [sys.executable, "-m", "pytest", *paths, "-q", "-x", "-rfE", "-p", "no:cacheprovider", *extra]
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, check=False)
    failed = next((ln.split(" ", 1)[1].split(" - ")[0] for ln in r.stdout.splitlines() if ln.startswith(("FAILED ", "ERROR "))), "")
    return r.returncode, failed


def run_one(m: tuple[object, ...], env: dict[str, str]) -> tuple[str, str, str]:
    name, kind, a, b, *rest = m
    run_env = dict(env)
    extra: list[str] = []
    tmp = None
    if kind == "src":
        tmp = Path(tempfile.mkdtemp())
        # Same layout as the real tree: a copy of src/, and links to everything else.
        shutil.copytree(ROOT / "src" / "nullshift", tmp / "src" / "nullshift")
        for entry in ROOT.iterdir():  # code finds docs/, var/ and others by their place relative to the package
            if entry.name not in ("src", ".git", ".venv") and not (tmp / entry.name).exists():
                (tmp / entry.name).symlink_to(entry)
        f = tmp / "src" / (str(rest[0]) if rest else REL)
        text = f.read_text()
        for x, y in zip(*(a, b) if isinstance(a, tuple) else ((a,), (b,)), strict=True):  # type: ignore[call-overload]
            assert x in text, x
            text = text.replace(x, y, 1)
        f.write_text(text)
        extra = ["-o", f"pythonpath={tmp / 'src'}"]
    else:
        run_env["NS_MUTATION_SQL"] = str(a)
    try:
        code, failed = pytest(extra, run_env)
    finally:
        if tmp:
            shutil.rmtree(tmp)
        if kind == "sql" and b:
            import psycopg
            pw = (ROOT / "var/secrets/nsadmin").read_text().strip()
            psycopg.connect(f"host=127.0.0.1 port=54329 dbname=postgres user=nsadmin password={pw}",
                            autocommit=True).execute(str(b))  # type: ignore[call-overload]
    # exit 1 = a test failed. Any other non-zero code (interrupted, usage error) or an empty first failure
    # proves nothing, so it is INVALID and not "detected".
    verdict = "SURVIVED" if code == 0 else "detected" if code == 1 and failed else "INVALID"
    return str(name), verdict, failed


def preflight(todo: list[tuple[object, ...]]) -> list[str]:
    """Check before the long run that every mutation still applies. Return the problems."""
    import psycopg
    bad: list[str] = []
    pw = (ROOT / "var/secrets/nsadmin").read_text().strip()
    with psycopg.connect(f"host=127.0.0.1 port=54329 dbname=nullshift_dev user=nsadmin password={pw}") as c:
        for name, kind, a, b, *rest in todo:
            if kind == "src":
                text = (ROOT / "src" / (str(rest[0]) if rest else REL)).read_text()
                for x in (a if isinstance(a, tuple) else (a,)):
                    if text.count(x) == 0:
                        bad.append(f"{name}: source text not found")
            elif str(a) in FN_TARGETS:
                sig, old = FN_TARGETS[str(a)]
                row = c.execute("SELECT position(%s in pg_get_functiondef(%s::regprocedure))", (old, sig)).fetchone()
                if not row or row[0] == 0:
                    bad.append(f"{name}: text not found in stored function {sig}")
    return bad


def main() -> int:
    """Run every mutation. NS_MUT_JOBS (default 4) mutations run at the same time. A mutation that changes
    a cluster-wide setting (it has an undo statement) runs alone at the end. Stop Keycloak first
    (`scripts/dev.sh stop`): tests that rebuild the realm skip then, and parallel runs do not collide."""
    from concurrent.futures import ThreadPoolExecutor
    env = {**os.environ}
    if pytest([], env)[0] != 0:
        print("baseline suite fails, fix it first")
        return 2
    print("baseline: pass", flush=True)
    # Control: a "mutation" that changes nothing must pass. If it fails, the harness itself breaks the suite.
    control = run_one(("control", "src", '"""', '"""'), env)
    if control[1] != "SURVIVED":
        print(f"control run fails ({control[1]}: {control[2]}), so every detection would be false")
        return 2
    print("control: pass", flush=True)
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    todo = [m for m in MUTATIONS if only in str(m[0])]
    if problems := preflight(todo):
        print("preflight failed:\n  " + "\n  ".join(problems))
        return 2
    print(f"preflight: {len(todo)} mutations apply", flush=True)
    shared = [m for m in todo if m[1] == "sql" and m[3]]
    plain = [m for m in todo if m not in shared]
    results: list[tuple[str, str, str]] = []

    def show(r: tuple[str, str, str]) -> None:
        results.append(r)
        print(f"{r[1]:9} {r[0]}" + (f"   [first failure: {r[2]}]" if r[2] else ""), flush=True)

    with ThreadPoolExecutor(max_workers=int(os.environ.get("NS_MUT_JOBS", "4"))) as pool:
        for r in pool.map(lambda m: run_one(m, env), plain):
            show(r)
    for m in shared:
        show(run_one(m, env))
    # A detection whose first failure is a timing test may come from CPU load. Run it again alone.
    timing = ("test_lease_renewal", "test_worker_e2e", "test_load", "test_perf")
    for i, r in enumerate(results):
        if r[1] == "detected" and any(t in r[2] for t in timing):
            m = next(x for x in todo if x[0] == r[0])
            again = run_one(m, env)
            print(f"re-run alone: {again[1]:9} {r[0]}", flush=True)
            results[i] = again if again[1] != "detected" else r
    survived = [r[0] for r in results if r[1] in ("SURVIVED", "INVALID")]
    print(f"{len(results) - len(survived)}/{len(results)} mutations detected" + (f"; not proven: {survived}" if survived else ""), flush=True)
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
