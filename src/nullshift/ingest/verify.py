"""Recheck a sealed batch against the database and the store (tamper after seal).

Release code calls this before it sends anything. It reads each artifact once and verifies the
digest on those bytes. It returns the bytes so the caller sends exactly what was verified.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID

import psycopg

from nullshift.artifacts import ArtifactError, ArtifactStore
from nullshift.control.release import tenant_tx

from .canon import dumps


class TamperDetected(Exception):
    pass


def verify_sealed(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID,
                  batch_id: UUID, fence: int | None = None) -> bytes:
    """Return the canonical candidate bytes, or raise TamperDetected.

    With a fencing token the manifest comes from the approved-only release view, which is the
    only read the publisher role has. Without one the caller needs direct read rights.
    """
    with tenant_tx(conn, tenant) as cur:
        if fence is not None:
            cur.execute("SELECT ns_release_view(%s, %s) AS v", (batch_id, fence))
            v = cur.fetchone()
            assert v is not None
            row, parts = v["v"], v["v"]["parts"]
        else:
            cur.execute(
                "SELECT b.candidate_digest, m.manifest_text, m.manifest_digest FROM batch b"
                " JOIN batch_manifest m ON m.batch_id = b.id WHERE b.id = %s", (batch_id,))
            row = cur.fetchone()
            cur.execute("SELECT seq, digest FROM batch_part WHERE batch_id = %s ORDER BY seq",
                        (batch_id,))
            parts = cur.fetchall()
    return verify_view(store, tenant, row, parts)


def verify_view(store: ArtifactStore, tenant: UUID, row: Any, parts: Any) -> bytes:
    """Check a manifest row, its part list and every artifact. Return the canonical bytes."""
    if row is None:
        raise TamperDetected("no manifest for batch")
    text = row["manifest_text"].encode()
    if (hashlib.sha256(text).hexdigest() != row["candidate_digest"]
            or row["manifest_digest"] != row["candidate_digest"]):
        raise TamperDetected("manifest text does not match the candidate digest")
    m = json.loads(text)
    if [[p["seq"], p["digest"]] for p in m["parts"]] != [[p["seq"], p["digest"]] for p in parts]:
        raise TamperDetected("part list differs from the manifest")
    raw = hashlib.sha256(dumps([[p["seq"], p["digest"]] for p in m["parts"]])).hexdigest()
    if raw != m["raw_digest"]:
        raise TamperDetected("raw digest does not match the part list")
    try:
        for p in m["parts"]:
            store.get(tenant, p["digest"])
        store.get(tenant, m["diff_digest"])
        return store.get(tenant, m["canonical_digest"])
    except ArtifactError as e:
        raise TamperDetected(f"artifact check failed: {type(e).__name__}") from e
