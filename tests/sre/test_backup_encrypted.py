"""G5 done-means 5: backup and restore still pass when the artifacts are encrypted. The copy holds ciphertext,
the restore needs the key, and a changed byte in the copy is refused."""
import json
import shutil
from pathlib import Path

import pytest
from test_backup_cli import names, ops  # noqa: F401

from conftest import PORT, SECRETS, World, connect
from delfix import Rig
from hrfix import MockHr, org
from igafix import MockIga
from nullshift.artifacts import FileArtifactStore, load_key
from nullshift.artifacts.store import MAGIC
from nullshift.ops import verify_artifacts


def test_encrypted_backup_restores_and_a_changed_byte_is_refused(
        db: str, world: World, hr: MockHr, iga: MockIga, tmp_path: Path, names: list[str],  # noqa: F811
        monkeypatch: pytest.MonkeyPatch) -> None:
    sec = tmp_path / "sec"  # the real logins by link, plus a key that exists only for this test
    sec.mkdir(mode=0o700)
    for p in SECRETS.iterdir():
        (sec / p.name).symlink_to(p)
    load_key(sec, create=True)
    monkeypatch.setenv("NS_SECRETS", str(sec))
    monkeypatch.setenv("NS_ARTIFACT_ENCRYPT", "1")
    rig = Rig(db, world, hr, iga, tmp_path / "art")
    rig.release(org(8))
    files = [p for p in (tmp_path / "art").rglob("*") if p.is_file() and ".staging" not in p.parts]
    assert files and all(p.read_bytes().startswith(MAGIC) for p in files)  # ciphertext on disk
    env = {"NS_REVIEW_DB": db, "NS_ARTIFACTS": str(tmp_path / "art"), "NS_BACKUP_DIR": str(tmp_path / "bk"),
           "NS_PG_PORT": str(PORT), "NS_SECRETS": str(sec), "NS_ARTIFACT_ENCRYPT": "1"}
    r = ops(env, "backup")
    assert r.returncode == 0, r.stderr
    folder = Path(json.loads(r.stdout)["folder"])
    assert ops(env, "verify", str(folder)).stdout.strip() == "ok"
    n = "ns_r_" + folder.name[-8:].replace("-", "") + "e"
    names.append(n)
    assert ops(env, "restore", str(folder), n, str(tmp_path / "art2")).returncode == 0
    with connect("ns_backup", n) as c:
        assert verify_artifacts(c, FileArtifactStore(tmp_path / "art2"), rig.tenant).corrupt == []
    bad = tmp_path / "bad"  # one changed byte inside a ciphertext file: the load fails
    shutil.copytree(tmp_path / "art2", bad)
    victim = next(p for p in bad.rglob("*") if p.is_file() and ".staging" not in p.parts)
    victim.chmod(0o600)
    raw = bytearray(victim.read_bytes())
    raw[-5] ^= 1
    victim.write_bytes(bytes(raw))
    with connect("ns_backup", n) as c:
        assert verify_artifacts(c, FileArtifactStore(bad), rig.tenant).corrupt != []
