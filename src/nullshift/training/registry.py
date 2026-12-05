"""Model registry access. Artifact bytes live in the write-once store. The database row holds the
digest. Loading always verifies that digest and refits (see `artifact.load`)."""
from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import psycopg

from nullshift.artifacts.store import ArtifactStore, sha256_hex
from nullshift.control.release import Refused, tenant_tx
from nullshift.training import artifact
from nullshift.training.artifact import Loaded


def register(conn: psycopg.Connection[Any], tenant: UUID, store: ArtifactStore, data: bytes,
             proposer: str, domain: UUID | None = None) -> UUID:
    """Training login: store the bytes, then register a candidate for one domain. Cannot touch
    the pointer. `domain` may be left out only when the tenant has exactly one domain."""
    h = artifact.header(data)
    store.put(tenant, data)
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT ns_model_register(%s, %s, %s, %s, %s) AS id",
                    (sha256_hex(data), h["feature_version"], h["policy_version"], proposer, domain))
        return cur.fetchone()["id"]  # type: ignore[index,no-any-return]


def record_gate(conn: psycopg.Connection[Any], tenant: UUID, store: ArtifactStore, model: UUID,
                passed: bool, report: bytes) -> str:
    """Store the gate report and record the result with the champion the report names
    (`champion_id`). A report without that field is taken to name the champion now."""
    gate = store.put(tenant, report)
    try:
        named = json.loads(report).get("champion_id")
    except (ValueError, AttributeError):
        named = None
    named = UUID(named) if named else champion(conn, tenant, model_domain(conn, tenant, model))[0]
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT ns_model_gate(%s, %s, %s, %s)", (model, passed, gate, named))
    return gate


def batch_domain(conn: psycopg.Connection[Any], tenant: UUID, batch: UUID) -> UUID:
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT domain_id FROM batch WHERE id = %s", (batch,))
        row = cur.fetchone()
    if row is None:
        raise Refused("unknown batch")
    return row["domain_id"]  # type: ignore[no-any-return]


def model_domain(conn: psycopg.Connection[Any], tenant: UUID, model: UUID) -> UUID:
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT domain_id FROM model_artifact WHERE id = %s", (model,))
        row = cur.fetchone()
    if row is None:
        raise Refused("unknown model")
    return row["domain_id"]  # type: ignore[no-any-return]


def load_model(conn: psycopg.Connection[Any], tenant: UUID, store: ArtifactStore,
               model: UUID) -> Loaded:
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT digest FROM model_artifact WHERE id = %s", (model,))
        row = cur.fetchone()
    if row is None:
        raise Refused("unknown model")
    return artifact.load(store.get(tenant, row["digest"]), row["digest"])


def champion(conn: psycopg.Connection[Any], tenant: UUID,
             domain: UUID | None = None) -> tuple[UUID, int]:
    """Champion and pointer generation of one domain. `domain` may be left out only when the
    tenant has exactly one domain (see `ns_resolve_domain`)."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT champion_id, generation FROM model_pointer"
                    " WHERE domain_id = ns_resolve_domain(%s)", (domain,))
        row = cur.fetchone()
    if row is None:
        raise Refused("no champion")
    return row["champion_id"], int(row["generation"])
