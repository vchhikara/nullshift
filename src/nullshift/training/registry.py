"""Model registry access. Artifact bytes live in the write-once store. The database row holds the
digest. Loading always verifies that digest and refits (see `artifact.load`)."""
from __future__ import annotations

from typing import Any
from uuid import UUID

import psycopg

from nullshift.artifacts.store import ArtifactStore, sha256_hex
from nullshift.control.release import Refused, tenant_tx
from nullshift.training import artifact
from nullshift.training.artifact import Loaded


def register(conn: psycopg.Connection[Any], tenant: UUID, store: ArtifactStore, data: bytes,
             proposer: str) -> UUID:
    """Training login: store the bytes, then register a candidate. Cannot touch the pointer."""
    h = artifact.header(data)
    store.put(tenant, data)
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT ns_model_register(%s, %s, %s, %s) AS id",
                    (sha256_hex(data), h["feature_version"], h["policy_version"], proposer))
        return cur.fetchone()["id"]  # type: ignore[index,no-any-return]


def record_gate(conn: psycopg.Connection[Any], tenant: UUID, store: ArtifactStore, model: UUID,
                passed: bool, report: bytes) -> str:
    gate = store.put(tenant, report)
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT ns_model_gate(%s, %s, %s)", (model, passed, gate))
    return gate


def load_model(conn: psycopg.Connection[Any], tenant: UUID, store: ArtifactStore,
               model: UUID) -> Loaded:
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT digest FROM model_artifact WHERE id = %s", (model,))
        row = cur.fetchone()
    if row is None:
        raise Refused("unknown model")
    return artifact.load(store.get(tenant, row["digest"]), row["digest"])


def champion(conn: psycopg.Connection[Any], tenant: UUID) -> tuple[UUID, int]:
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT champion_id, generation FROM model_pointer")
        row = cur.fetchone()
    if row is None:
        raise Refused("no champion")
    return row["champion_id"], int(row["generation"])
