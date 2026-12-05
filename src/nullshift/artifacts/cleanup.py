"""G6: remove artifact files that no database row refers to (left by a failed transaction).

Run with a login that sees all rows (`ns_backup`). The grace period protects a writer that stored the file
and has not yet committed its row. Never run it with a grace shorter than the longest transaction."""
from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import psycopg

from .store import FileArtifactStore


def referenced_digests(admin: psycopg.Connection[Any], tenant: UUID) -> set[str]:
    refs: set[str] = set()
    for q in ("SELECT canonical_digest FROM batch_manifest WHERE tenant_id = %s",
              "SELECT diff_digest FROM batch_manifest WHERE tenant_id = %s",
              "SELECT digest FROM model_artifact WHERE tenant_id = %s",
              "SELECT gate_digest FROM model_artifact WHERE tenant_id = %s AND gate_digest IS NOT NULL"):
        refs |= {r[0] for r in admin.execute(q, (tenant,)).fetchall()}
    for (text,) in admin.execute("SELECT manifest_text FROM batch_manifest WHERE tenant_id = %s",
                                 (tenant,)).fetchall():
        refs |= {p["digest"] for p in json.loads(text).get("parts", [])}
    return refs


def cleanup_orphans(admin: psycopg.Connection[Any], store: FileArtifactStore, tenant: UUID,
                    grace_s: float = 3600.0) -> list[str]:
    """Return the digests removed. The reference read comes first, the file listing second."""
    refs = referenced_digests(admin, tenant)
    return [p.name for p in store.remove_orphans(tenant, refs, grace_s)]
