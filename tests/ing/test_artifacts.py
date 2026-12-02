"""STO-02: write-once artifact store, crash points, damage, tenant paths, disk full."""
import errno
import os
import uuid
from pathlib import Path

import pytest

from nullshift.artifacts import (
    ArtifactCorrupt,
    ArtifactError,
    ArtifactMissing,
    FileArtifactStore,
    sha256_hex,
)

T = uuid.uuid4()
DATA = b"hello artifact"


class Crash(Exception):
    pass


def crash_at(stage: str):  # type: ignore[no-untyped-def]
    def hook(s: str) -> None:
        if s == stage:
            raise Crash(stage)
    return hook


def test_put_get_roundtrip_and_mode(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path)
    d = s.put(T, DATA)
    assert d == sha256_hex(DATA)
    assert s.get(T, d) == DATA
    assert s.put(T, DATA) == d  # identical retry is idempotent
    path = tmp_path / str(T) / d[:2] / d
    assert path.stat().st_mode & 0o777 == 0o444
    assert s.inventory(T) == [d]


@pytest.mark.parametrize("stage", ["staged", "synced"])
def test_crash_before_rename_leaves_no_artifact(tmp_path: Path, stage: str) -> None:
    s = FileArtifactStore(tmp_path, crash_at(stage))
    with pytest.raises(Crash):
        s.put(T, DATA)
    assert s.inventory(T) == []
    with pytest.raises(ArtifactMissing):
        s.get(T, sha256_hex(DATA))


@pytest.mark.parametrize("stage", ["renamed", "finalized"])
def test_crash_after_rename_leaves_whole_artifact_and_it_is_an_orphan(
        tmp_path: Path, stage: str) -> None:
    s = FileArtifactStore(tmp_path, crash_at(stage))
    with pytest.raises(Crash):
        s.put(T, DATA)
    d = sha256_hex(DATA)
    assert s.get(T, d) == DATA  # complete bytes, verified
    assert [p.name for p in s.orphans(T, referenced=[])] == [d]  # no DB row yet: orphan
    assert s.orphans(T, referenced=[d]) == []


def test_orphan_inventory_respects_age_and_never_deletes(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path)
    d = s.put(T, DATA)
    assert s.orphans(T, [], min_age_s=3600) == []  # young file, writer may still commit
    assert len(s.orphans(T, [], min_age_s=0)) == 1
    assert s.get(T, d) == DATA  # inventory did not delete it


def test_stale_staging_file_is_reported(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path)
    (tmp_path / str(T) / ".staging").mkdir(parents=True)
    stray = tmp_path / str(T) / ".staging" / "x"
    stray.write_bytes(b"half")
    assert s.orphans(T, []) == [stray]


def test_corrupt_file_detected_on_the_bytes_read(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path)
    d = s.put(T, DATA)
    p = tmp_path / str(T) / d[:2] / d
    p.chmod(0o644)
    p.write_bytes(b"hello artifacT")
    with pytest.raises(ArtifactCorrupt):
        s.get(T, d)


def test_truncated_and_missing_file(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path)
    d = s.put(T, DATA)
    p = tmp_path / str(T) / d[:2] / d
    p.chmod(0o644)
    p.write_bytes(DATA[:3])
    with pytest.raises(ArtifactCorrupt):
        s.get(T, d)
    p.unlink()
    with pytest.raises(ArtifactMissing):
        s.get(T, d)


def test_other_tenant_cannot_read_the_digest(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path)
    d = s.put(T, DATA)
    with pytest.raises(ArtifactMissing):
        s.get(uuid.uuid4(), d)


@pytest.mark.parametrize("digest", ["../" * 3 + "etc/passwd", "AB" * 32, "ab", "../../" + "a" * 64])
def test_path_traversal_digest_refused(tmp_path: Path, digest: str) -> None:
    with pytest.raises(ArtifactError):
        FileArtifactStore(tmp_path).get(T, digest)


def test_tenant_must_be_uuid(tmp_path: Path) -> None:
    with pytest.raises(ArtifactError):
        FileArtifactStore(tmp_path).put("../x", DATA)  # type: ignore[arg-type]


def test_disk_full_leaves_nothing_and_later_retry_works(tmp_path: Path) -> None:
    armed = {"on": True}

    def hook(stage: str) -> None:
        if stage == "staged" and armed["on"]:
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    s = FileArtifactStore(tmp_path, hook)
    with pytest.raises(OSError) as e:
        s.put(T, DATA)
    assert e.value.errno == errno.ENOSPC
    assert s.inventory(T) == []
    assert list((tmp_path / str(T) / ".staging").glob("*")) == []  # cleaned up
    armed["on"] = False
    assert s.get(T, s.put(T, DATA)) == DATA
