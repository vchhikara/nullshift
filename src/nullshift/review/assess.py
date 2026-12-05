"""Assessment producer: runs at the hold point and stores what a reviewer will see.

`hold_and_assess` holds a sealed batch, scores it with the current champion model and stores one
`assessment` row through `ns_assessment_add`. The score is advice only. Every batch still waits for
a person (hold_for_review). Scoring state: the counts of the latest saved state of the domain
(`review/state.py`). `advance` moves it after a batch is reconciled and verified clean. Plan records
come from the sealed manifest key `plans` or from the caller.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import psycopg

from nullshift.artifacts import ArtifactStore
from nullshift.control.release import Refused, tenant_tx
from nullshift.impact.evaluate import evaluate
from nullshift.ingest.canon import ALL_FIELDS, parse_ndjson
from nullshift.ingest.seal import hold_for_review
from nullshift.review import evidence
from nullshift.review import state as sv
from nullshift.training import registry

Rows = dict[str, dict[str, Any]]
DETAIL_CAP = 1000  # old and new values are stored for the first rows only, to keep the evidence small
_FIELDS = tuple(f for f in ALL_FIELDS if f != "id")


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


def hold_and_assess(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID,
                    batch_id: UUID) -> tuple[int, int]:
    """Return (held batch version, assessment id). Fails closed: no champion, no assessment."""
    registry.champion(conn, tenant, registry.batch_domain(conn, tenant, batch_id))  # refuse before the batch moves when no champion exists
    hold_for_review(conn, tenant, batch_id)
    return assess(conn, store, tenant, batch_id)


def _load(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID,
          batch_id: UUID) -> dict[str, Any]:
    """Manifest, base rows, candidate rows, changes and the days between base and candidate."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT manifest_digest, canonical_digest, diff_digest, as_of, manifest_text, domain_id"
                    " FROM batch_manifest WHERE batch_id = %s", (batch_id,))
        m = cur.fetchone()
        assert m is not None
        man = json.loads(m["manifest_text"])
        base_digest = man["base_canonical_digest"]
        elapsed = 1  # no base: nothing to compare
        if base_digest:
            cur.execute("SELECT as_of FROM batch_manifest WHERE domain_id = %s AND canonical_digest = %s"
                        " AND batch_id <> %s ORDER BY as_of DESC LIMIT 1", (m["domain_id"], base_digest, batch_id))
            b = cur.fetchone()
            if b is not None:
                elapsed = max((m["as_of"].date() - b["as_of"].date()).days, 0)
    base = parse_ndjson(store.get(tenant, base_digest)) if base_digest else {}
    cand = parse_ndjson(store.get(tenant, m["canonical_digest"]))
    changes: dict[str, dict[str, Any] | None] = {i: r for i, r in cand.items() if base.get(i) != r}
    changes.update({i: None for i in base if i not in cand})
    return {"m": m, "base": base, "cand": cand, "changes": changes, "elapsed": elapsed,
            "iso": m["as_of"].date().isoformat(), "plans": list(man.get("plans", [])),
            "domain": m["domain_id"]}


def assess(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID,
           batch_id: UUID, plans: list[dict[str, Any]] | None = None) -> tuple[int, int]:
    """Score a held batch with the current champion. Call again after a promotion or rollback:
    an old assessment is stale then and approve refuses it. Return (batch version, assessment id).
    Plan records come from the argument or from the sealed manifest (key `plans`)."""
    model_id, _gen = registry.champion(conn, tenant, registry.batch_domain(conn, tenant, batch_id))
    model = registry.load_model(conn, tenant, store, model_id)
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT version FROM batch WHERE id = %s AND state = 'held'", (batch_id,))
        row = cur.fetchone()
        if row is None:
            raise Refused("batch is not held")
        version = int(row["version"])
    x = _load(conn, store, tenant, batch_id)
    m, base, cand, changes, iso = x["m"], x["base"], x["cand"], x["changes"], x["iso"]
    plans = x["plans"] if plans is None else plans
    state, _ = sv.latest(conn, store, tenant, x["domain"])
    f, explained, _ex = sv.features(state, base, cand, plans, iso)
    empty = not cand
    if empty:
        f = {**f, "headcount": 1.0}  # score_raw divides by headcount. An empty batch is held and marked "abstain"
    impact = evaluate(base, cand)
    impact["plan_covered"] = sorted(explained)
    ev = evidence.build(model, iso, f,
                        changes=[_change(i, r, base, n) for n, (i, r) in enumerate(sorted(changes.items()))],
                        impact=impact, plans=plans)
    ev["drift"] = sv.drift(model.model.all["n_chg"], state, f["n_chg"])
    ev["elapsed_days"] = x["elapsed"]
    ev["rate_per_day"] = f["n_chg"] / x["elapsed"] if x["elapsed"] > 1 else None
    ev["warnings"] = ([f"{x['elapsed']} days passed since the base: the counts cover all of them"]
                      if x["elapsed"] > 1 else [])
    ev["unsupported_cohort"] = bool(f["n_unseen"] > 0)  # a title or department the saved state never saw
    ev["state_note"] = "; ".join(
        ([] if state else ["no saved scoring state: counts start empty"])
        + ([] if model.meta["params"].get("feature_shape") == "live" else ["model trained on offline features"]))
    if empty:
        ev["features"]["headcount"] = 0.0
        ev["hold"] = True
        ev["uncertainty"].update(abstain=True, note=ev["uncertainty"]["note"] + "; the batch has no people, so rates mean nothing")
    # Rule gov-rules-1 (GOV-06): a privileged grant makes the batch a hold whatever the score says.
    # The rule only adds a hold. It never lowers one and never releases anything.
    ev["rules"] = {"version": "gov-rules-1", "fired": []}
    if impact.get("privileged_grants"):
        ev["hold"] = True
        ev["rules"]["fired"].append("privileged_grant")
        ev["warnings"].append("rule gov-rules-1: this batch grants a privileged role, so it is a hold whatever the score is")
    if impact.get("tier3_grants"):  # F15: a tier-3 entitlement (synthetic catalog) forces a hold
        ev["hold"] = True
        ev["rules"]["fired"].append("tier3_grant")
        ev["warnings"].append("rule gov-rules-1: this batch grants a tier-3 entitlement, so it is a hold whatever the score is")
    if impact.get("sod_violations"):  # flagged only (ADR-0017)
        ev["warnings"].append(f"separation of duty: {len(impact['sod_violations'])} change(s) give two entitlements of a forbidden pair")
    if ev["drift"]["alert"]:
        ev["warnings"].append(f"slow drift running: value {ev['drift']['value']:.1f} over {ev['drift']['days']} days (low urgency)")
    fired = model.route(iso, f)  # empty without a router; the names go to the audit log only, never to the UI
    with tenant_tx(conn, tenant) as cur:
        if fired:
            cur.execute("INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s, %s, %s, %s)",
                        (tenant, "assess", "router_fired", json.dumps({"batch": str(batch_id), "checks": fired})))
        cur.execute("SELECT ns_assessment_add(%s, %s, %s, %s, %s::jsonb) AS id",
                    (batch_id, version, m["manifest_digest"], model_id, json.dumps(ev)))
        return version, int(cur.fetchone()["id"])  # type: ignore[index]


def advance(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID, batch_id: UUID,
            plans: list[dict[str, Any]] | None = None) -> bool:
    """Replay a checked batch with split `train` and save the new scoring state. The database
    refuses a batch that is not reconciled and verified clean (it raises). Return False when this
    batch already advanced the state."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT 1 FROM scoring_state WHERE batch_id = %s", (batch_id,))
        if cur.fetchone() is not None:
            return False
    model_id, _gen = registry.champion(conn, tenant, registry.batch_domain(conn, tenant, batch_id))
    model = registry.load_model(conn, tenant, store, model_id)
    x = _load(conn, store, tenant, batch_id)
    state, prev = sv.latest(conn, store, tenant, x["domain"])
    f, _explained, ex = sv.features(state, x["base"], x["cand"], x["plans"] if plans is None else plans,
                                    x["iso"])
    d = sv.drift(model.model.all["n_chg"], state, f["n_chg"])
    new = sv.State(ex.trans, ex.seen, ex.prev_orphans, ex.prev_cycles,
                   0.0 if d["alert"] else d["value"], 0 if d["alert"] else d["days"])
    sv.save(conn, store, tenant, x["domain"], batch_id, new, prev)
    return True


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


def advance_pending(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID) -> int:
    """Advance the state with every reconciled batch that has no state row yet, oldest first. Stop at
    the first batch the database does not accept (label missing or delay not passed), so the order
    of the batches is kept. Return how many advanced. A scheduler (worker) calls this."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT b.id FROM batch b JOIN batch_manifest m ON m.batch_id = b.id"
                    " WHERE b.state = 'reconciled' AND NOT EXISTS (SELECT 1 FROM scoring_state s"
                    " WHERE s.batch_id = b.id) ORDER BY m.as_of, b.id")
        ids = [r["id"] for r in cur.fetchall()]
    n = 0
    for b in ids:
        try:
            n += advance(conn, store, tenant, b)
        except psycopg.errors.RaiseException:
            break
    return n
