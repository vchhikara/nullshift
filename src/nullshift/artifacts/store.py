"""Write-once artifact store.

Order of `put`: stage a file, fsync it, check the digest, atomic rename, fsync the directory.
`get` reads the bytes once and verifies the digest on those bytes. The caller uses those bytes.
Paths come from a UUID tenant and a hex digest only, so a caller cannot choose another path.

Encryption at rest (G5): with a key, a file holds MAGIC, a 12 byte nonce and an AES-256-GCM ciphertext. The
file name and the digest stay those of the plain bytes. The tenant and digest are the associated data, so a
file moved to another path does not decrypt. A file without MAGIC is plain (old files) and still reads.
Limit: one local key file. KMS and WORM storage are the platform's job (docs/deploy-notes.md).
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

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"NSENC1\x00\n"
KEY_NAME = "artifact_key"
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

    def _seal(self, tenant: UUID, digest: str, data: bytes) -> bytes:
        if self.key is None:
            return data
        nonce = os.urandom(12)
        return MAGIC + nonce + AESGCM(self.key).encrypt(nonce, data, f"{tenant}/{digest}".encode())

    def _open(self, tenant: UUID, digest: str, raw: bytes) -> bytes:
        if not raw.startswith(MAGIC):
            return raw  # plain file from before encryption was on
        if self.key is None:
            raise ArtifactError(f"artifact {digest} is encrypted and no key is set")
        try:
            return AESGCM(self.key).decrypt(raw[8:20], raw[20:], f"{tenant}/{digest}".encode())
        except InvalidTag:
            raise ArtifactCorrupt(digest) from None

    def put(self, tenant: UUID, data: bytes) -> str: ...
    def get(self, tenant: UUID, digest: str) -> bytes: ...
    def inventory(self, tenant: UUID) -> list[str]: ...


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def load_key(secrets: Path | None = None, create: bool = False) -> bytes:
    """Read the 32 byte key from `artifact_key` in the secrets folder (hex, mode 0600) with the same
    reader as every other secret. `create` writes a new key when the file is missing."""
    from nullshift import config  # late import: config imports no store, this keeps the layers apart
    d = secrets or Path(os.environ.get("NS_SECRETS", str(config.ROOT / "var" / "secrets")))
    if create and not (d / KEY_NAME).exists():
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(d / KEY_NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(os.urandom(32).hex())
    key = bytes.fromhex(config.read_secret(d, KEY_NAME))
    if len(key) != 32:
        raise ArtifactError("artifact key must be 32 bytes (64 hex characters)")
    return key


class FileArtifactStore:
    """`hook(stage)` is a test seam. It may raise to simulate a crash or a full disk.

    Stages: `staged`, `synced`, `renamed`, `finalized`.
    """

    def __init__(self, root: Path, hook: Hook | None = None, key: bytes | None = None) -> None:
        if key is None and os.environ.get("NS_ARTIFACT_ENCRYPT") == "1":  # opt in without code changes
            key = load_key(create=True)
        self.key = key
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

    def _seal(self, tenant: UUID, digest: str, data: bytes) -> bytes:
        if self.key is None:
            return data
        nonce = os.urandom(12)
        return MAGIC + nonce + AESGCM(self.key).encrypt(nonce, data, f"{tenant}/{digest}".encode())

    def _open(self, tenant: UUID, digest: str, raw: bytes) -> bytes:
        if not raw.startswith(MAGIC):
            return raw  # plain file from before encryption was on
        if self.key is None:
            raise ArtifactError(f"artifact {digest} is encrypted and no key is set")
        try:
            return AESGCM(self.key).decrypt(raw[8:20], raw[20:], f"{tenant}/{digest}".encode())
        except InvalidTag:
            raise ArtifactCorrupt(digest) from None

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
                f.write(self._seal(tenant, digest, data))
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
            raw = path.read_bytes()
        except FileNotFoundError:
            raise ArtifactMissing(digest) from None
        data = self._open(tenant, digest, raw)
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

    def remove_orphans(self, tenant: UUID, referenced: Iterable[str], grace_s: float = 3600.0) -> list[Path]:
        """G6: delete files that no row refers to and that are older than `grace_s`. `referenced` must
        come from a read that sees every row of the tenant, taken BEFORE the file listing is judged
        (a writer stores the file first and the row after, so a young file is never removed)."""
        if grace_s < 60:
            raise ArtifactError("grace period under 60 seconds is not safe")
        gone = self.orphans(tenant, referenced, grace_s)
        for p in gone:
            p.unlink(missing_ok=True)
        return gone
