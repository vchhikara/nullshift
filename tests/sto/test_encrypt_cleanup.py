"""G5 encryption at rest and G6 orphan cleanup."""
import os
import time
import uuid
from pathlib import Path

import pytest

from conftest import World
from nullshift.artifacts import (
    ArtifactCorrupt,
    ArtifactError,
    FileArtifactStore,
    load_key,
    sha256_hex,
)
from nullshift.artifacts.cleanup import cleanup_orphans
from nullshift.artifacts.store import MAGIC

T = uuid.uuid4()
KEY = bytes(range(32))


def test_encrypted_file_has_no_plain_bytes_and_reads_back(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path, key=KEY)
    d = s.put(T, b"secret person data " * 10)
    raw = (tmp_path / str(T) / d[:2] / d).read_bytes()
    assert raw.startswith(MAGIC) and b"secret person" not in raw
    assert s.get(T, d) == b"secret person data " * 10
    assert d == sha256_hex(b"secret person data " * 10)  # the digest stays the plain digest


def test_old_plain_files_still_read_and_wrong_key_or_moved_file_is_refused(tmp_path: Path) -> None:
    plain = FileArtifactStore(tmp_path)
    d = plain.put(T, b"old file")
    assert FileArtifactStore(tmp_path, key=KEY).get(T, d) == b"old file"
    enc = FileArtifactStore(tmp_path, key=KEY)
    e = enc.put(T, b"new file")
    with pytest.raises(ArtifactCorrupt):
        FileArtifactStore(tmp_path, key=bytes(32)).get(T, e)
    with pytest.raises(ArtifactError, match="no key"):
        plain.get(T, e)
    other = uuid.uuid4()  # same bytes under another tenant path: the associated data differs
    dst = tmp_path / str(other) / e[:2]
    dst.mkdir(parents=True)
    (dst / e).write_bytes((tmp_path / str(T) / e[:2] / e).read_bytes())
    with pytest.raises(ArtifactCorrupt):
        enc.get(other, e)


def test_key_comes_from_the_secret_reader_and_needs_mode_0600(tmp_path: Path) -> None:
    k = load_key(tmp_path, create=True)
    assert len(k) == 32 and ((tmp_path / "artifact_key").stat().st_mode & 0o777) == 0o600
    assert load_key(tmp_path) == k  # a second call reads the same key
    os.chmod(tmp_path / "artifact_key", 0o644)
    with pytest.raises(Exception, match="0600"):
        load_key(tmp_path)


def test_env_switch_turns_encryption_on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NS_SECRETS", str(tmp_path / "sec"))
    monkeypatch.setenv("NS_ARTIFACT_ENCRYPT", "1")
    with pytest.raises(FileNotFoundError):  # a reader never creates a key
        FileArtifactStore(tmp_path / "store")
    load_key(tmp_path / "sec", create=True)  # the explicit step
    s = FileArtifactStore(tmp_path / "store")
    d = s.put(T, b"x")
    assert (tmp_path / "store" / str(T) / d[:2] / d).read_bytes().startswith(MAGIC)


def test_encryption_is_on_by_default_and_zero_turns_it_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NS_SECRETS", str(tmp_path / "sec"))
    monkeypatch.delenv("NS_ARTIFACT_ENCRYPT")
    with pytest.raises(FileNotFoundError):  # default on and no key: stop, never write plain
        FileArtifactStore(tmp_path / "store")
    load_key(tmp_path / "sec", create=True)
    d = FileArtifactStore(tmp_path / "store").put(T, b"default on")
    assert (tmp_path / "store" / str(T) / d[:2] / d).read_bytes().startswith(MAGIC)
    monkeypatch.setenv("NS_ARTIFACT_ENCRYPT", "0")  # the opt-out reads the old encrypted file and a key is not needed
    plain = FileArtifactStore(tmp_path / "store2")
    d2 = plain.put(T, b"plain on request")
    assert (tmp_path / "store2" / str(T) / d2[:2] / d2).read_bytes() == b"plain on request"


def test_cleanup_removes_only_old_unreferenced_files(db: str, world: World, tmp_path: Path) -> None:
    t = world.tenant()
    dom = world.domain(t)
    b, _ = world.batch(t, dom)
    s = FileArtifactStore(tmp_path / "s")
    kept, orphan, young = s.put(t, b"kept"), s.put(t, b"orphan"), s.put(t, b"young orphan")
    part = s.put(t, b"a part named only in the manifest text")
    with world.admin.transaction():
        world.admin.execute("SET LOCAL session_replication_role = replica")
        world.admin.execute("UPDATE batch_manifest SET canonical_digest = %s, manifest_text = %s"
                            " WHERE batch_id = %s", (kept, '{"parts": [{"digest": "' + part + '"}]}', b))
    old = time.time() - 7200
    for d in (kept, orphan, part):
        os.utime(tmp_path / "s" / str(t) / d[:2] / d, (old, old))
    assert cleanup_orphans(world.admin, s, t, grace_s=3600) == [orphan]
    assert s.inventory(t) == sorted([kept, young, part])
    assert s.get(t, kept) == b"kept"
    with pytest.raises(ArtifactError):
        s.remove_orphans(t, [], grace_s=1)


def test_a_retry_that_reuses_an_old_orphan_file_is_not_cleaned_away(db: str, world: World, tmp_path: Path) -> None:
    t = world.tenant()
    s = FileArtifactStore(tmp_path / "s")
    d = s.put(t, b"sealed before a failed commit")
    old = time.time() - 7200
    os.utime(tmp_path / "s" / str(t) / d[:2] / d, (old, old))
    assert s.put(t, b"sealed before a failed commit") == d  # the retry: a dedup hit
    assert cleanup_orphans(world.admin, s, t, grace_s=3600) == []  # its row is not committed yet
    assert s.get(t, d) == b"sealed before a failed commit"


def test_a_flipped_byte_in_an_encrypted_file_is_refused(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path, key=KEY)
    d = s.put(T, b"payload " * 20)
    p = tmp_path / str(T) / d[:2] / d
    raw = bytearray(p.read_bytes())
    raw[-3] ^= 1
    p.chmod(0o644)
    p.write_bytes(bytes(raw))
    with pytest.raises(ArtifactCorrupt):
        s.get(T, d)
