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

# (name, kind, a, b): source mutations replace text `a` with `b` in release.py.
# SQL mutations run statement `a` against the fresh test database before tests start;
# `b` is a statement that undoes cluster-wide changes.
MUTATIONS = [
    ("skip version check", "src", 'batch["version"] != version', "False"),
    ("skip digest check", "src", 'batch["candidate_digest"] != digest', "False"),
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
    survived = []
    for name, kind, a, b in MUTATIONS:
        run_env = dict(env)
        extra: list[str] = []
        tmp = None
        if kind == "src":
            tmp = Path(tempfile.mkdtemp())
            shutil.copytree(ROOT / "src" / "nullshift", tmp / "nullshift")
            f = tmp / REL
            text = f.read_text()
            assert a in text, a
            f.write_text(text.replace(a, b, 1))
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
    print(f"{len(MUTATIONS) - len(survived)}/{len(MUTATIONS)} mutations detected")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
