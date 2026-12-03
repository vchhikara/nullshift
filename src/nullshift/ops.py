"""Backup, restore and artifact check (SRE-03, STO-02, STO-06).

Backup order: dump the database first, then copy the artifact directory. Artifacts are written
before the database references them (finalize-before-reference), so the later copy holds every
artifact the dump references. Extra artifacts (orphans) are harmless. The dump uses `ns_backup`
(BYPASSRLS, ADR-0005), because a runtime login would dump no rows under forced row security.
Restore goes into a NEW database of the same cluster (roles are cluster level and stay).
Limit: one declared configuration, no WAL archiving, so the disaster RPO is the time of the last backup.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg

from nullshift.artifacts import ArtifactError, FileArtifactStore

ROOT = Path(__file__).resolve().parents[2]
PG_BIN = Path(os.environ.get("NS_PG_BIN", ROOT / ".tools/pg/usr/lib/postgresql/18/bin"))
SECRETS = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
PORT = os.environ.get("NS_PG_PORT", "54329")


def _env(role: str) -> dict[str, str]:
    lib = str(PG_BIN.parents[2] / "x86_64-linux-gnu")  # LD_LIBRARY_PATH of the unpacked package
    return {**os.environ, "PGPASSWORD": (SECRETS / role).read_text().strip(),
            "LD_LIBRARY_PATH": lib + ":" + os.environ.get("LD_LIBRARY_PATH", "")}


def _run(tool: str, role: str, *args: str) -> None:
    subprocess.run([str(PG_BIN / tool), "-h", "127.0.0.1", "-p", PORT, "-U", role, *args],
                   env=_env(role), check=True, capture_output=True)


def backup(db: str, store_dir: Path, dest: Path) -> dict[str, Any]:
    """Write `dest/db.dump` and `dest/artifacts/`. Return a small manifest with byte counts."""
    dest.mkdir(parents=True)
    _run("pg_dump", "ns_backup", "-Fc", "-f", str(dest / "db.dump"), db)
    shutil.copytree(store_dir, dest / "artifacts")  # after the dump, see the module note
    files = [p for p in (dest / "artifacts").rglob("*") if p.is_file()]
    m = {"db": db, "dump_bytes": (dest / "db.dump").stat().st_size, "artifact_files": len(files),
         "artifact_bytes": sum(p.stat().st_size for p in files),
         "dump_sha256": _sha(dest / "db.dump"), "artifacts_sha256": _tree_digest(dest / "artifacts")}
    (dest / "manifest.json").write_text(json.dumps(m))
    os.chmod(dest, 0o700)  # a backup holds every tenant: closed to group and others
    os.chmod(dest / "db.dump", 0o600)
    os.chmod(dest / "manifest.json", 0o600)
    return m


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _tree_digest(root: Path) -> str:
    """One digest over every file name and content below `root`, in sorted order."""
    h = hashlib.sha256()
    for p in sorted(x for x in root.rglob("*") if x.is_file()):
        h.update(f"{p.relative_to(root)}\0{_sha(p)}\n".encode())
    return h.hexdigest()


def verify_backup(src: Path) -> list[str]:
    """Return a list of problems. An empty list means the dump and the artifacts match the manifest."""
    try:
        m = json.loads((src / "manifest.json").read_text())
    except (OSError, ValueError):
        return ["manifest.json is missing or unreadable"]
    out: list[str] = []
    if not (src / "db.dump").is_file():
        return ["db.dump is missing"]
    if _sha(src / "db.dump") != m.get("dump_sha256"):
        out.append("db.dump does not match the manifest digest")
    if not (src / "artifacts").is_dir():
        out.append("artifacts directory is missing")
    elif _tree_digest(src / "artifacts") != m.get("artifacts_sha256"):
        out.append("artifacts do not match the manifest digest")
    try:
        _run("pg_restore", "ns_backup", "--list", str(src / "db.dump"))  # the dump is readable
    except subprocess.CalledProcessError:
        out.append("pg_restore cannot read db.dump")
    return out


def restore(src: Path, new_db: str, new_store_dir: Path) -> None:
    """Restore into a fresh database (it must not exist) and a fresh artifact directory."""
    admin = psycopg.connect(f"host=127.0.0.1 port={PORT} dbname=postgres user=nsadmin"
                            f" password={(SECRETS / 'nsadmin').read_text().strip()}", autocommit=True)
    try:
        admin.execute(f'CREATE DATABASE "{new_db}" OWNER ns_owner')
    finally:
        admin.close()
    _run("pg_restore", "nsadmin", "-d", new_db, "--exit-on-error", str(src / "db.dump"))
    shutil.copytree(src / "artifacts", new_store_dir)


@dataclass
class ArtifactCheck:
    checked: int = 0
    missing: list[str] = field(default_factory=list)
    corrupt: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.missing and not self.corrupt


def verify_artifacts(admin: psycopg.Connection[Any], store: FileArtifactStore,
                     tenant: UUID | None = None) -> ArtifactCheck:
    """Read every artifact the database references and check its digest. `admin` must see all rows
    (the backup login). `tenant` limits the check to one tenant. Covers batch payloads, diffs, manifest parts, model artifacts and gate reports."""
    out = ArtifactCheck()
    refs: list[tuple[UUID, str]] = []
    w, a = ("AND tenant_id = %s", (tenant,)) if tenant else ("", ())
    for q in ("SELECT tenant_id, canonical_digest FROM batch_manifest WHERE true",
              "SELECT tenant_id, diff_digest FROM batch_manifest WHERE true",
              "SELECT tenant_id, digest FROM model_artifact WHERE true",
              "SELECT tenant_id, gate_digest FROM model_artifact WHERE gate_digest IS NOT NULL"):
        refs += [(r[0], r[1]) for r in admin.execute(f"{q} {w}", a).fetchall()]
    for t, text in admin.execute(f"SELECT tenant_id, manifest_text FROM batch_manifest WHERE true {w}",
                                 a).fetchall():
        refs += [(t, p["digest"]) for p in json.loads(text).get("parts", [])]
    for t, d in sorted(set(refs)):
        out.checked += 1
        try:
            store.get(t, d)
        except ArtifactError as e:
            (out.missing if type(e).__name__ == "ArtifactMissing" else out.corrupt).append(f"{t}/{d}")
    return out


def compare_target(admin: psycopg.Connection[Any], domain: UUID, ledger: dict[str, Any]) -> dict[str, Any]:
    """Compare the control plane with the target ledger for one domain. Return the differences."""
    ptr = admin.execute("SELECT approved_generation, reconciled_generation FROM identity_domain"
                        " WHERE id = %s", (domain,)).fetchone()
    assert ptr is not None
    target = sorted({a["generation"] for a in ledger["apply_log"] if a["domain"] == str(domain)})
    known = {r[0] for r in admin.execute("SELECT release_generation FROM outbox WHERE domain_id = %s",
                                         (domain,)).fetchall()}
    return {"approved": ptr[0], "reconciled": ptr[1], "target_generations": target,
            "target_ahead_of_control_plane": [g for g in target if g not in known],
            "control_plane_ahead_of_target": sorted(g for g in known if g not in target)}


def _prune(root: Path, keep: int) -> list[str]:
    """Delete the oldest backups below `root`. Only folders named like a time stamp are touched."""
    old = sorted(p for p in root.iterdir() if p.is_dir() and len(p.name) == 16 and p.name.endswith("Z"))
    gone = old[:max(0, len(old) - keep)]
    for p in gone:
        for d in [p, *[x for x in p.rglob("*") if x.is_dir()]]:
            d.chmod(0o700)  # write-once artifact folders may be read-only
        shutil.rmtree(p)
    return [p.name for p in gone]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m nullshift.ops", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup", help="dump the database and copy the artifacts, then verify")
    b.add_argument("--keep", type=int, default=int(os.environ.get("NS_BACKUP_KEEP", "7")))
    sub.add_parser("verify", help="check a backup folder against its manifest").add_argument("folder", type=Path)
    r = sub.add_parser("restore", help="restore into a NEW database and a NEW artifact folder")
    r.add_argument("folder", type=Path)
    r.add_argument("new_db")
    r.add_argument("new_artifacts", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "backup":
        root = Path(os.environ.get("NS_BACKUP_DIR", ROOT / "var" / "backups"))
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        dest = root / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        m = backup(os.environ.get("NS_REVIEW_DB", "nullshift_dev"),
                   Path(os.environ.get("NS_ARTIFACTS", ROOT / "var" / "artifacts")), dest)
        bad = verify_backup(dest)
        if bad:
            print("backup written but it does not verify: " + "; ".join(bad), file=sys.stderr)
            return 1
        gone = _prune(root, max(a.keep, 1))
        print(json.dumps({"folder": str(dest), "pruned": gone, **m}, sort_keys=True))
        return 0
    if a.cmd == "verify":
        bad = verify_backup(a.folder)
        print("ok" if not bad else "; ".join(bad))
        return 1 if bad else 0
    bad = verify_backup(a.folder)
    if bad:
        print("refuse to restore: " + "; ".join(bad), file=sys.stderr)
        return 1
    restore(a.folder, a.new_db, a.new_artifacts)
    print(f"restored into database {a.new_db} and {a.new_artifacts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
