"""G4: verify_restore.py finds a missing or damaged artifact that the database refers to."""
import json
import os
import subprocess
import sys
from pathlib import Path

from conftest import PORT, ROOT, World
from nullshift.artifacts import FileArtifactStore


def _run(db: str, store: Path, tenant: object) -> tuple[int, dict[str, list[str]]]:
    r = subprocess.run([sys.executable, str(ROOT / "scripts/verify_restore.py"), "--db", db, "--artifacts",
                        str(store), "--port", str(PORT), "--tenant", str(tenant)], capture_output=True, text=True, check=False,
                       env={"NS_SECRETS": str(ROOT / "var/secrets"), **os.environ})
    assert r.stdout, r.stderr[-600:]
    return r.returncode, json.loads(r.stdout)


def test_verify_restore_ok_missing_and_corrupt(db: str, world: World, tmp_path: Path) -> None:
    t = world.tenant()
    d = world.domain(t)
    b, _ = world.batch(t, d)
    s = FileArtifactStore(tmp_path)
    dg = s.put(t, b"payload")
    with world.admin.transaction():
        world.admin.execute("SET LOCAL session_replication_role = replica")
        world.admin.execute("UPDATE batch_manifest SET canonical_digest=%s, diff_digest=%s,"
                            " manifest_text=%s WHERE batch_id=%s", (dg, dg, json.dumps({"parts": []}), b))
    code, out = _run(db, tmp_path, t)
    assert code == 0 and out["missing"] == [] and out["corrupt"] == []
    p = tmp_path / str(t) / dg[:2] / dg
    p.chmod(0o644)
    p.write_bytes(b"damaged")
    code, out = _run(db, tmp_path, t)
    assert code == 1 and len(out["corrupt"]) == 1
    p.unlink()
    code, out = _run(db, tmp_path, t)
    assert code == 1 and len(out["missing"]) == 1
