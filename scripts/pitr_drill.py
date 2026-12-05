"""Point-in-time restore drill on SCRATCH clusters (G4). Never touches the main cluster (port 54329).

Usage: uv run python scripts/pitr_drill.py WORKDIR   (WORKDIR must be new, path without spaces)
Steps: source cluster (port 54331, WAL archive on) -> migrations -> data and artifacts -> base backup ->
more data -> mark a time -> a "mistake" after the mark -> restore the base backup to the mark on port 54332 ->
check the rows -> run scripts/verify_restore.py -> damage an artifact and check that it is found.
Prints one JSON line with the measured times. Exit 0 only when every check holds."""
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
SRC_PORT, DST_PORT = 54331, 54332


def sh(*a: str, env: dict[str, str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(list(a), env=env, check=check, capture_output=True, text=True)


def main(work: Path) -> int:
    assert " " not in str(work) and not work.exists(), "WORKDIR must be new and contain no spaces"
    work.mkdir(parents=True)
    sec, wal, art = work / "secrets", work / "wal", work / "artifacts"
    base_env = {**os.environ, "NS_PG_TOOLS": str(ROOT / ".tools/pg"), "NS_SECRETS": str(sec), "NS_PG_WAL": str(wal)}
    src = {**base_env, "NS_PG_DATA": str(work / "src"), "NS_PG_PORT": str(SRC_PORT)}
    dst = {**base_env, "NS_PG_DATA": str(work / "restored"), "NS_PG_PORT": str(DST_PORT)}
    pg = str(ROOT / "scripts/pg/pg.sh")
    t: dict[str, float] = {}
    res: dict[str, object] = {}

    def conn(env: dict[str, str], db: str, role: str = "nsadmin") -> psycopg.Connection[tuple[object, ...]]:
        pw = (sec / role).read_text().strip()
        return psycopg.connect(host="127.0.0.1", port=int(env["NS_PG_PORT"]), dbname=db, user=role,
                               password=pw, autocommit=True)

    sh(pg, "init", env=src)
    try:
        c = conn(src, "postgres")
        c.execute("CREATE DATABASE drill OWNER ns_owner")
        pw = (sec / "ns_owner").read_text().strip()
        sh(sys.executable, "-m", "alembic", "upgrade", "head", env={
            **src, "NS_DB_URL": f"postgresql+psycopg://ns_owner:{pw}@127.0.0.1:{SRC_PORT}/drill"}, check=True)
        d = conn(src, "drill")
        tenant, dom = uuid.uuid4(), uuid.uuid4()
        d.execute("INSERT INTO tenant (id, name) VALUES (%s, 'drill')", (tenant,))
        d.execute("INSERT INTO identity_domain (tenant_id, id) VALUES (%s, %s)", (tenant, dom))
        d.execute("INSERT INTO source (tenant_id, id, domain_id, external_id) VALUES (%s, %s, %s, 'hr')",
                  (tenant, uuid.uuid4(), dom))
        sid = d.execute("SELECT id FROM source").fetchone()[0]  # type: ignore[index]
        sys.path.insert(0, str(ROOT / "src"))
        from nullshift.artifacts import FileArtifactStore, load_key
        os.environ["NS_SECRETS"] = str(sec)  # the drill has its own key, created here
        load_key(sec, create=True)
        store = FileArtifactStore(art)

        def add_batch(n: int) -> str:
            digest = store.put(tenant, f"batch payload {n}".encode())  # artifact first, then the row
            b = uuid.uuid4()
            text = json.dumps({"n": n, "parts": [{"seq": 0, "digest": digest}]})
            md = hashlib.sha256(text.encode()).hexdigest()
            d.execute("INSERT INTO batch (tenant_id, id, domain_id, base_generation, candidate_digest, state)"
                      " VALUES (%s,%s,%s,0,%s,'held')", (tenant, b, dom, md))
            z = "0" * 64
            d.execute("INSERT INTO batch_manifest (tenant_id, batch_id, domain_id, source_id, kind, source_generation,"
                      " as_of, base_generation, raw_digest, canonical_digest, diff_digest, manifest_digest,"
                      " manifest_text, part_count, row_count, blocking_violations, warnings)"
                      " VALUES (%s,%s,%s,%s,'snapshot',%s,now(),0,%s,%s,%s,%s,%s,1,0,0,0)",
                      (tenant, b, dom, sid, n, z, digest, digest, md, text))
            return digest

        add_batch(1)
        add_batch(2)
        t0 = time.time()
        sh(pg, "basebackup", str(work / "base"), env=src)
        t["basebackup_s"] = round(time.time() - t0, 2)
        add_batch(3)
        add_batch(4)
        time.sleep(1.5)
        mark = d.execute("SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US') || '+00'").fetchone()[0]  # type: ignore[index]
        time.sleep(1.5)
        add_batch(5)  # the "mistake": this row must not exist after the restore
        d.execute("SELECT pg_switch_wal()")
        time.sleep(3)  # the archiver ships the closed segment
        res["archived_wal_files"] = len(list(wal.iterdir()))
        res["source_batches"] = d.execute("SELECT count(*) FROM batch_manifest").fetchone()[0]  # type: ignore[index]

        sh(pg, "pitr", str(work / "base"), str(mark), env=src)
        os.rename(work / "base", work / "restored")
        t0 = time.time()
        sh(pg, "start", env=dst)
        r = conn(dst, "drill")
        for _ in range(60):
            if not r.execute("SELECT pg_is_in_recovery()").fetchone()[0]:  # type: ignore[index]
                break
            time.sleep(0.5)
        t["restore_to_ready_s"] = round(time.time() - t0, 2)
        res["restored_batches"] = r.execute("SELECT count(*) FROM batch_manifest").fetchone()[0]  # type: ignore[index]
        ok = res["restored_batches"] == 4 and res["source_batches"] == 5

        v = [sys.executable, str(ROOT / "scripts/verify_restore.py"), "--db", "drill", "--artifacts", str(art),
             "--port", str(DST_PORT), "--role", "ns_backup"]
        vr = sh(*v, env=base_env, check=False)
        res["verify_ok"] = (vr.stdout + vr.stderr[-300:]).strip()
        ok = ok and vr.returncode == 0
        h = hashlib.sha256(b"batch payload 1").hexdigest()
        victim = art / str(tenant) / h[:2] / h  # a file the restored database refers to
        victim.chmod(0o644)
        victim.write_bytes(b"damaged")
        vr2 = sh(*v, env=base_env, check=False)
        res["verify_after_damage"] = (vr2.stdout + vr2.stderr[-300:]).strip()
        ok = ok and vr2.returncode == 1
        res.update(target_time=mark, passed=ok, **t)
        print(json.dumps(res, sort_keys=True))
        return 0 if ok else 1
    finally:
        for e in (dst, src):
            sh(pg, "stop", env=e, check=False)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
