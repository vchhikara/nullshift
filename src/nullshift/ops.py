"""Backup, restore and artifact check (SRE-03, STO-02, STO-06).

Backup order: dump the database first, then copy the artifact directory. Artifacts are written
before the database references them (finalize-before-reference), so the later copy holds every
artifact the dump references. Extra artifacts (orphans) are harmless. The dump uses `ns_backup`
(BYPASSRLS, ADR-0005), because a runtime login would dump no rows under forced row security.
Restore goes into a NEW database of the same cluster (roles are cluster level and stay).
Limit: one declared configuration, no WAL archiving, so the disaster RPO is the time of the last backup.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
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
         "artifact_bytes": sum(p.stat().st_size for p in files)}
    (dest / "manifest.json").write_text(json.dumps(m))
    return m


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
