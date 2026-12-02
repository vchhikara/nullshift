"""Write-once artifact store.

Order of `put`: stage a file, fsync it, check the digest, atomic rename, fsync the directory.
`get` reads the bytes once and verifies the digest on those bytes. The caller uses those bytes.
Paths come from a UUID tenant and a hex digest only, so a caller cannot choose another path.
"""
from __future__ import annotations

import hashlib
import os
import re
import time
import uuid
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Protocol
from uuid import UUID

_HEX = re.compile(r"^[0-9a-f]{64}$")
Hook = Callable[[str], None]


class ArtifactError(Exception):
    """Base class for store errors."""


class ArtifactMissing(ArtifactError):
    """No such artifact for this tenant."""


class ArtifactCorrupt(ArtifactError):
    """The bytes on disk do not match the digest."""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ArtifactStore(Protocol):
    """Replaceable interface. A later object store implements the same three calls."""

    def put(self, tenant: UUID, data: bytes) -> str: ...
    def get(self, tenant: UUID, digest: str) -> bytes: ...
    def inventory(self, tenant: UUID) -> list[str]: ...


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class FileArtifactStore:
    """`hook(stage)` is a test seam. It may raise to simulate a crash or a full disk.

    Stages: `staged`, `synced`, `renamed`, `finalized`.
    """

    def __init__(self, root: Path, hook: Hook | None = None) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.hook = hook

    def _tenant_dir(self, tenant: UUID) -> Path:
        if not isinstance(tenant, UUID):
            raise ArtifactError("tenant must be a UUID")
        return self.root / str(tenant)

    def _path(self, tenant: UUID, digest: str) -> Path:
        if not _HEX.match(digest):
            raise ArtifactError("digest must be 64 lowercase hex characters")
        return self._tenant_dir(tenant) / digest[:2] / digest

    def _fire(self, stage: str) -> None:
        if self.hook:
            self.hook(stage)

    def put(self, tenant: UUID, data: bytes) -> str:
        digest = sha256_hex(data)
        final = self._path(tenant, digest)
        if final.exists():  # write-once: same digest means same bytes, but check it
            if self.get(tenant, digest) != data:  # pragma: no cover - needs a SHA-256 collision
                raise ArtifactCorrupt("existing artifact differs")
            return digest
        staging = self._tenant_dir(tenant) / ".staging"
        staging.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = staging / f"{digest}.{uuid.uuid4().hex}"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                self._fire("staged")
                os.fsync(f.fileno())
            self._fire("synced")
            final.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.rename(tmp, final)
            self._fire("renamed")
            _fsync_dir(final.parent)
            _fsync_dir(staging)
        except BaseException:
            tmp.unlink(missing_ok=True)  # best effort. A crash leaves a staging file for inventory.
            raise
        self._fire("finalized")
        return digest

    def get(self, tenant: UUID, digest: str) -> bytes:
        path = self._path(tenant, digest)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            raise ArtifactMissing(digest) from None
        if sha256_hex(data) != digest:
            raise ArtifactCorrupt(digest)
        return data

    def inventory(self, tenant: UUID) -> list[str]:
        """Digests of finalized files for one tenant, sorted."""
        base = self._tenant_dir(tenant)
        if not base.exists():
            return []
        return sorted(p.name for p in base.glob("??/*") if _HEX.match(p.name))

    def orphans(self, tenant: UUID, referenced: Iterable[str], min_age_s: float = 0.0) -> list[Path]:
        """Files that no database row refers to. Report only. The store never deletes.

        Includes stale staging files. Files younger than `min_age_s` are skipped, because a
        writer may be about to commit its reference.
        """
        known = set(referenced)
        base = self._tenant_dir(tenant)
        if not base.exists():
            return []
        now = time.time()
        found = [base / d[:2] / d for d in self.inventory(tenant) if d not in known]
        found += [p for p in (base / ".staging").glob("*") if p.is_file()]
        return sorted(p for p in found if now - p.stat().st_mtime >= min_age_s)
