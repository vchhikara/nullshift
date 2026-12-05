"""Seal a fetched source set into one immutable batch (ING-01..05, STO-02).

Order: build everything in memory, write artifacts (finalize-before-reference), then one short
database transaction. Any failure before the commit leaves only orphan files, never a batch.
An incomplete or inconsistent set never reaches this module (the client refuses it).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg

from nullshift.artifacts import ArtifactStore
from nullshift.control.release import tenant_tx

from . import integrity
from .canon import ALL_FIELDS, FIELDS, NULLABLE, dumps, ndjson, parse_ndjson
from .diff import diff
from .errors import (
    ConflictingGeneration,
    MalformedSource,
    ScopeMismatch,
    StalePredecessor,
)
from .hr_client import Fetched

MAPPING_VERSION = "map-1"
STATUS_SET = ("active", "inactive", "terminated")


@dataclass(frozen=True)
class Sealed:
    batch_id: UUID
    manifest_digest: str
    created: bool  # False when an identical earlier seal was returned (idempotent retry)
    blocking: int


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _base(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID,
          domain: UUID) -> tuple[int, int, dict[str, dict[str, Any]], str | None]:
    """(base generation, base source generation, base rows, base canonical digest)."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT reconciled_generation AS g FROM identity_domain WHERE id = %s",
                    (domain,))
        row = cur.fetchone()
        if row is None:
            raise ScopeMismatch("unknown domain")
        g = int(row["g"])
        if g == 0:
            return 0, 0, {}, None
        cur.execute(
            "SELECT m.canonical_digest, m.source_generation FROM outbox o"
            " JOIN batch_manifest m ON m.batch_id = o.batch_id"
            " WHERE o.domain_id = %s AND o.release_generation = %s", (domain, g))
        base = cur.fetchone()
    if base is None:
        raise StalePredecessor(f"no sealed batch found for base generation {g}")
    rows = parse_ndjson(store.get(tenant, base["canonical_digest"]))
    return g, int(base["source_generation"]), rows, str(base["canonical_digest"])


def _full_row(r: dict[str, Any]) -> dict[str, Any]:
    if not set(FIELDS) <= set(r) <= set(ALL_FIELDS):  # every core field present. A missing field is not a null.
        raise MalformedSource(f"row {r.get('id')!r} lacks fields or has extra fields")
    return dict(r)


def _candidate(fetched: Fetched, base: dict[str, dict[str, Any]], base_source_gen: int
               ) -> tuple[dict[str, dict[str, Any]], set[str]]:
    info = fetched.info
    seen: set[str] = set()
    ops: list[dict[str, Any]] = []
    for seq in sorted(fetched.parts):
        for r in fetched.rows_of(seq):
            if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not r["id"]:
                raise MalformedSource("row without a string id")
            if r["id"] in seen:
                raise MalformedSource(f"duplicate id {r['id']!r} across parts")
            seen.add(r["id"])
            ops.append(r)
    if info["kind"] == "snapshot":
        return {r["id"]: _full_row(r) for r in ops}, set()
    if info["from_generation"] != base_source_gen:
        raise StalePredecessor(
            f"delta starts at {info['from_generation']}, base batch is at {base_source_gen}")
    cand = {i: dict(r) for i, r in base.items()}
    tomb: set[str] = set()
    for r in ops:
        op = r.get("op")
        if op == "delete":
            if set(r) != {"id", "op"} or r["id"] not in base:
                raise MalformedSource(f"bad tombstone for {r['id']!r}")
            del cand[r["id"]]
            tomb.add(r["id"])
        elif op == "upsert":
            body = {k: v for k, v in r.items() if k != "op"}
            if r["id"] in cand:  # missing key = unchanged, explicit null = set null
                if not set(body) <= set(ALL_FIELDS):
                    raise MalformedSource(f"unknown field for {r['id']!r}")
                cand[r["id"]].update(body)
            else:
                cand[r["id"]] = _full_row(body)
        else:
            raise MalformedSource(f"unknown op {op!r}")
    return cand, tomb


def seal(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID, domain: UUID,
         source_id: UUID, external_id: str, fetched: Fetched,
         rules: integrity.Rules | None = None) -> Sealed:
    rules = rules or integrity.Rules()
    info = fetched.info
    if info["source_id"] != external_id or info["domain"] is None:
        raise ScopeMismatch("fetched set is not from the configured source")
    base_gen, base_sgen, base_rows, base_digest = _base(conn, store, tenant, domain)
    cand, tomb = _candidate(fetched, base_rows, base_sgen)
    for r in cand.values():
        for f in NULLABLE:
            r.setdefault(f, None)
    violations = integrity.check(cand, rules)
    blocking = sum(1 for v in violations if v["blocking"])
    d = diff(base_rows, cand, tomb)

    part_meta = []
    for seq in sorted(fetched.parts):
        raw = fetched.parts[seq]
        part_meta.append({"seq": seq, "digest": store.put(tenant, raw),
                          "rows": len(fetched.rows_of(seq)), "bytes": len(raw)})
    canonical_digest = store.put(tenant, ndjson(cand))
    diff_digest = store.put(tenant, dumps({"diff": d, "violations": violations[:1000]}))
    raw_digest = _sha(dumps([[p["seq"], p["digest"]] for p in part_meta]))
    manifest = {
        "version": 1, "tenant": str(tenant), "domain": str(domain), "source": external_id,
        "kind": info["kind"], "source_generation": info["generation"],
        "from_generation": info["from_generation"], "as_of": info["as_of"],
        "base_generation": base_gen, "base_canonical_digest": base_digest,
        "parts": part_meta, "rows": info["rows"], "plans": fetched.plans,
        "raw_digest": raw_digest, "canonical_digest": canonical_digest, "diff_digest": diff_digest,
        "diff_counts": d["counts"], "mapping_version": MAPPING_VERSION,
        "rules_version": rules.version, "schema_version": info["schema_version"],
        "completeness": {"parts": info["parts"], "rows": info["rows"],
                         "part_digests_checked": len(part_meta)},
        "integrity": {"blocking": blocking, "warnings": len(violations) - blocking},
    }
    text = dumps(manifest)
    mdigest = _sha(text)

    batch_id = uuid4()
    try:
        with tenant_tx(conn, tenant) as cur:
            cur.execute(
                "SELECT m.batch_id, m.raw_digest, m.manifest_digest, m.blocking_violations"
                " FROM batch_manifest m WHERE m.domain_id = %s AND m.source_id = %s"
                " AND m.source_generation = %s", (domain, source_id, info["generation"]))
            prior = cur.fetchone()
            if prior is not None:
                if prior["raw_digest"] != raw_digest:
                    raise ConflictingGeneration("generation was sealed before with other bytes")
                return Sealed(prior["batch_id"], prior["manifest_digest"], False,
                              int(prior["blocking_violations"]))
            cur.execute(
                "INSERT INTO batch (tenant_id, id, domain_id, base_generation, candidate_digest,"
                " state, version) VALUES (%s, %s, %s, %s, %s, 'receiving', 0)",
                (tenant, batch_id, domain, base_gen, mdigest))
            cur.execute(
                "INSERT INTO batch_manifest (tenant_id, batch_id, domain_id, source_id, kind,"
                " source_generation, from_generation, as_of, base_generation, raw_digest,"
                " canonical_digest, diff_digest, manifest_digest, manifest_text, part_count,"
                " row_count, blocking_violations, warnings) VALUES"
                " (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (tenant, batch_id, domain, source_id, info["kind"], info["generation"],
                 info["from_generation"], datetime.fromisoformat(info["as_of"]), base_gen,
                 raw_digest, canonical_digest, diff_digest, mdigest, text.decode(),
                 len(part_meta), info["rows"], blocking, len(violations) - blocking))
            cur.executemany(
                "INSERT INTO batch_part (tenant_id, batch_id, seq, digest, row_count, size_bytes)"
                " VALUES (%s, %s, %s, %s, %s, %s)",
                [(tenant, batch_id, p["seq"], p["digest"], p["rows"], p["bytes"])
                 for p in part_meta])
            cur.execute("UPDATE batch SET state = 'sealed', version = 1 WHERE id = %s", (batch_id,))
            cur.execute(
                "INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s,%s,%s,%s)",
                (tenant, "ingestion", "sealed", json.dumps(
                    {"batch": str(batch_id), "manifest": mdigest, "blocking": blocking})))
    except psycopg.errors.UniqueViolation:
        raise ConflictingGeneration("a concurrent seal of this generation won") from None
    return Sealed(batch_id, mdigest, True, blocking)


def refuse(conn: psycopg.Connection[Any], tenant: UUID, reason: str, detail: str) -> None:
    """Write explicit evidence that a set was refused. No batch row exists for it."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s,%s,%s,%s)",
                    (tenant, "ingestion", "seal_refused", json.dumps({"reason": reason,
                                                                       "detail": detail[:500]})))


def hold_for_review(conn: psycopg.Connection[Any], tenant: UUID, batch_id: UUID) -> int:
    """Move sealed -> assessing -> held. Every batch waits for a human decision for now.

    Detectors come later (M3). No path here releases anything. Returns the held version.
    """
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT version, state FROM batch WHERE id = %s FOR UPDATE", (batch_id,))
        row = cur.fetchone()
        if row is None or row["state"] != "sealed":
            raise MalformedSource("batch is not in the sealed state")
        v = int(row["version"])
        for state in ("assessing", "held"):
            cur.execute("UPDATE batch SET state = %s, version = version + 1 WHERE id = %s",
                        (state, batch_id))
        cur.execute("SELECT blocking_violations FROM batch_manifest WHERE batch_id = %s",
                    (batch_id,))
        m = cur.fetchone()
        cur.execute("INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s,%s,%s,%s)",
                    (tenant, "assessment", "held", json.dumps(
                        {"batch": str(batch_id),
                         "blocking": m["blocking_violations"] if m else None})))
        return v + 2
