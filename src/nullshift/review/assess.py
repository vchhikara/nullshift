"""Assessment producer: runs at the hold point and stores what a reviewer will see.

`hold_and_assess` holds a sealed batch, scores it with the current champion model and stores one
`assessment` row through `ns_assessment_add`. The score is advice only. Every batch still waits for
a person (hold_for_review). Limits: the feature history starts at the base rows (no earlier days),
and no plan records arrive from the HR client yet, so `plans` is empty.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import psycopg

from nullshift.artifacts import ArtifactStore
from nullshift.control.release import Refused, tenant_tx
from nullshift.detect.features import Extractor
from nullshift.impact.evaluate import evaluate
from nullshift.ingest.canon import FIELDS, parse_ndjson
from nullshift.ingest.seal import hold_for_review
from nullshift.review import evidence
from nullshift.training import registry
from nullshift.twin.feed import ObservedDay

Rows = dict[str, dict[str, Any]]
DETAIL_CAP = 1000  # old and new values are stored for the first rows only, to keep the evidence small
_FIELDS = tuple(f for f in FIELDS if f != "id")


def _change(i: str, new: dict[str, Any] | None, base: Rows, n: int) -> dict[str, Any]:
    """One change item for the review screens: which fields changed and (for the first rows) old and new values."""
    old = base.get(i)
    if new is None:
        return {"id": i, "removed": True, "fields": ["removed"]}
    if old is None:
        return {"id": i, "removed": False, "fields": ["added"]}
    ff = [f for f in _FIELDS if old.get(f) != new.get(f)]
    item: dict[str, Any] = {"id": i, "removed": False, "fields": ff}
    if n < DETAIL_CAP:
        item["old"], item["new"] = {f: old.get(f) for f in ff}, {f: new.get(f) for f in ff}
    return item


def _clean(rows: Rows) -> Rows:  # the feature code reads text fields, the source may send null
    return {i: {k: ("" if v is None and k in ("title", "department") else v) for k, v in r.items()}
            for i, r in rows.items()}


def hold_and_assess(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID,
                    batch_id: UUID) -> tuple[int, int]:
    """Return (held batch version, assessment id). Fails closed: no champion, no assessment."""
    registry.champion(conn, tenant, registry.batch_domain(conn, tenant, batch_id))  # refuse before the batch moves when no champion exists
    hold_for_review(conn, tenant, batch_id)
    return assess(conn, store, tenant, batch_id)


def assess(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID,
           batch_id: UUID) -> tuple[int, int]:
    """Score a held batch with the current champion. Call again after a promotion or rollback:
    an old assessment is stale then and approve refuses it. Return (batch version, assessment id)."""
    model_id, _gen = registry.champion(conn, tenant, registry.batch_domain(conn, tenant, batch_id))
    model = registry.load_model(conn, tenant, store, model_id)
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT version FROM batch WHERE id = %s AND state = 'held'", (batch_id,))
        row = cur.fetchone()
        if row is None:
            raise Refused("batch is not held")
        version = int(row["version"])
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT manifest_digest, canonical_digest, diff_digest, as_of, manifest_text"
                    " FROM batch_manifest WHERE batch_id = %s", (batch_id,))
        m = cur.fetchone()
    assert m is not None
    base_digest = json.loads(m["manifest_text"])["base_canonical_digest"]
    base = parse_ndjson(store.get(tenant, base_digest)) if base_digest else {}
    cand = parse_ndjson(store.get(tenant, m["canonical_digest"]))
    changes: dict[str, dict[str, Any] | None] = {
        i: r for i, r in cand.items() if base.get(i) != r}
    changes.update({i: None for i in base if i not in cand})
    iso = m["as_of"].date().isoformat()
    ex = Extractor()
    if base:
        ex.step(ObservedDay(0, iso, "live", _clean(base), {}))
    f = ex.step(ObservedDay(1, iso, "live", _clean(cand),
                            {i: (None if r is None else _clean({i: r})[i]) for i, r in changes.items()}))
    empty = not cand
    if empty:
        f = {**f, "headcount": 1.0}  # score_raw divides by headcount. An empty batch is held and marked "abstain"
    ev = evidence.build(model, iso, f,
                        changes=[_change(i, r, base, n) for n, (i, r) in enumerate(sorted(changes.items()))],
                        impact=evaluate(base, cand), plans=[])
    if empty:
        ev["features"]["headcount"] = 0.0
        ev["hold"] = True
        ev["uncertainty"].update(abstain=True, note=ev["uncertainty"]["note"] + "; the batch has no people, so rates mean nothing")
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT ns_assessment_add(%s, %s, %s, %s, %s::jsonb) AS id",
                    (batch_id, version, m["manifest_digest"], model_id, json.dumps(ev)))
        return version, int(cur.fetchone()["id"])  # type: ignore[index]


def reassess_held(conn: psycopg.Connection[Any], store: ArtifactStore,
                  tenant: UUID) -> tuple[list[tuple[UUID, int, int]], list[tuple[UUID, str]]]:
    """Re-score every held batch of the tenant with the current champion (call after a promotion
    or rollback). Return (done as (batch, version, assessment id), failed as (batch, reason)).
    One failure never stops the others. A failed batch stays held with its stale assessment, so
    approve still refuses it (fails closed)."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT id FROM batch WHERE state = 'held' ORDER BY id")
        ids = [r["id"] for r in cur.fetchall()]
    done: list[tuple[UUID, int, int]] = []
    failed: list[tuple[UUID, str]] = []
    for b in ids:
        try:
            v, a = assess(conn, store, tenant, b)
            done.append((b, v, a))
        except Exception as e:  # noqa: BLE001 - report and continue, the batch stays held
            failed.append((b, f"{type(e).__name__}: {e}"))
    return done, failed
