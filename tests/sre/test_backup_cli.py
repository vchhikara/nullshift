"""SRE-03, STO-02: the backup command makes a verified, closed copy. A damaged copy is refused."""
import json
import os
import shutil
import stat
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

from conftest import PORT, SECRETS, World, connect
from delfix import Rig
from hrfix import MockHr, org
from igafix import MockIga
from nullshift.artifacts import FileArtifactStore
from nullshift.ops import compare_target, verify_artifacts

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def rig(db: str, world: World, hr: MockHr, iga: MockIga, tmp_path: Path) -> Rig:
    return Rig(db, world, hr, iga, tmp_path / "art")


@pytest.fixture
def names() -> list[str]:
    out: list[str] = []
    yield out  # type: ignore[misc]
    with psycopg.connect(f"host=127.0.0.1 port={PORT} dbname=postgres user=nsadmin"
                         f" password={(SECRETS / 'nsadmin').read_text().strip()}", autocommit=True) as a:
        for n in out:
            a.execute(f'DROP DATABASE IF EXISTS "{n}" WITH (FORCE)')


def ops(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "nullshift.ops", *args], cwd=ROOT, text=True,
                          capture_output=True, env={**os.environ, **env}, check=False)


def test_backup_verify_damage_restore_and_prune(rig: Rig, tmp_path: Path, names: list[str]) -> None:
    rig.release(org(8))
    env = {"NS_REVIEW_DB": rig.db, "NS_ARTIFACTS": str(tmp_path / "art"), "NS_BACKUP_DIR": str(tmp_path / "bk"),
           "NS_PG_PORT": str(PORT)}
    r = ops(env, "backup", "--keep", "2")
    assert r.returncode == 0, r.stderr
    info = json.loads(r.stdout)
    folder = Path(info["folder"])
    assert len(info["dump_sha256"]) == 64 and len(info["artifacts_sha256"]) == 64
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    for f in ("db.dump", "manifest.json"):
        assert stat.S_IMODE((folder / f).stat().st_mode) == 0o600, f
    assert ops(env, "verify", str(folder)).stdout.strip() == "ok"

    # a copy with one changed byte in an artifact is refused, and so is a damaged dump
    bad = tmp_path / "bad"
    shutil.copytree(folder, bad)
    victim = next(p for p in (bad / "artifacts").rglob("*") if p.is_file())
    victim.chmod(0o600)  # artifacts are read-only, as designed
    victim.write_bytes(victim.read_bytes() + b"x")
    v = ops(env, "verify", str(bad))
    assert v.returncode == 1 and "artifacts do not match" in v.stdout
    n = "ns_r_" + uuid.uuid4().hex[:10]
    refused = ops(env, "restore", str(bad), n, str(tmp_path / "art-bad"))
    assert refused.returncode == 1 and "refuse to restore" in refused.stderr
    assert not (tmp_path / "art-bad").exists(), "nothing was restored from a damaged copy"
    dump = tmp_path / "bad2"
    shutil.copytree(folder, dump)
    (dump / "db.dump").chmod(0o600)
    (dump / "db.dump").write_bytes(b"not a dump")
    assert "db.dump does not match" in ops(env, "verify", str(dump)).stdout
    assert ops(env, "verify", str(tmp_path / "missing")).returncode == 1

    # a good copy restores into a new database that holds the same facts
    names.append(n)
    ok = ops(env, "restore", str(folder), n, str(tmp_path / "art2"))
    assert ok.returncode == 0, ok.stderr
    with connect("ns_backup", n) as c:
        assert verify_artifacts(c, FileArtifactStore(tmp_path / "art2"), rig.tenant).corrupt == []
        assert compare_target(c, rig.domain, rig.iga.ledger())["approved"] == 1
    again = ops(env, "restore", str(folder), n, str(tmp_path / "art3"))
    assert again.returncode != 0, "an existing database is never overwritten"

    # three more backups keep only the newest two. Folder names carry the second, so wait for a new one.
    import time
    kept = [folder.name]
    for _ in range(3):
        time.sleep(1.1)
        kept.append(Path(json.loads(ops(env, "backup", "--keep", "2").stdout)["folder"]).name)
    left = sorted(p.name for p in (tmp_path / "bk").iterdir())
    assert left == kept[-2:], (left, kept)
