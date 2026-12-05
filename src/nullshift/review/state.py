"""Saved scoring state per identity domain (ADR-0015, A1, A2, A4).

The state holds what the frozen `Extractor` learns across days: transition counts, seen categories,
orphan and cycle counts. It also holds the CUSUM drift watch. `assess` loads the latest state and
scores read only (split `live`). `advance` replays one checked batch with split `train`, which makes
the frozen extractor update its counts, and saves a new state. The database function
`ns_scoring_state_add` refuses any batch that is not reconciled and verified clean.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import numpy as np
import psycopg

from nullshift.artifacts import ArtifactStore
from nullshift.control.release import tenant_tx
from nullshift.detect import plans as plan_mod
from nullshift.detect.bank import Stream
from nullshift.detect.features import Extractor, _cycles
from nullshift.twin.feed import ObservedDay

Rows = dict[str, dict[str, Any]]
SCHEMA = "scoring-state-1"
CUSUM_K, CUSUM_H = Stream.CUSUM_K, Stream.CUSUM_H  # same constants as the offline stream


@dataclass
class State:
    trans: Counter[tuple[str, str, str]]
    seen: set[tuple[str, Any]]
    orphans: int = 0
    cycles: int = 0
    cusum: float = 0.0
    drift_days: int = 0


def orphans(rows: Rows) -> int:
    return sum(1 for r in rows.values() if r["manager_id"] and r["manager_id"] not in rows)


def dump(s: State) -> bytes:
    doc = {"schema": SCHEMA, "orphans": s.orphans, "cycles": s.cycles, "cusum": s.cusum,
           "drift_days": s.drift_days,
           "trans": sorted([k, a, b, n] for (k, a, b), n in s.trans.items()),
           "seen": sorted([k, v] for k, v in s.seen)}
    return json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()


def load(data: bytes) -> State:
    d = json.loads(data)
    if d.get("schema") != SCHEMA:
        raise ValueError("unknown scoring state schema")
    return State(Counter({(k, a, b): int(n) for k, a, b, n in d["trans"]}),
                 {(k, v) for k, v in d["seen"]}, int(d["orphans"]), int(d["cycles"]),
                 float(d["cusum"]), int(d["drift_days"]))


def extractor(state: State | None, base: Rows, iso: str) -> Extractor:
    """An extractor that stands where the stream stands the day after `base`.
    Without saved state the counts start empty and the base categories are the baseline."""
    ex = Extractor()
    if state is None:
        if base:
            ex.step(ObservedDay(0, iso, "live", base, {}))
        return ex
    ex.trans, ex.seen = Counter(state.trans), set(state.seen)
    ex.prev, ex.prev_orphans, ex.prev_cycles = base, orphans(base), _cycles(base)
    return ex


def day(iso: str, split: str, cand: Rows, changes: dict[str, dict[str, Any] | None],
        base: Rows, plans: list[dict[str, Any]]) -> tuple[ObservedDay, set[str]]:
    """The observed day, with plan-explained ids removed from the changes like `Stream.features`."""
    od = ObservedDay(1, iso, split, cand, changes, plans)
    ids = plan_mod.explained(od, base)
    return ObservedDay(1, iso, split, cand, {i: v for i, v in changes.items() if i not in ids}, plans), ids


def drift(model_all_nchg: np.ndarray, state: State | None, n_chg: float) -> dict[str, Any]:
    """CUSUM on log change volume against the model history (read only). Never part of the hold score."""
    h = np.log1p(model_all_nchg)
    z = (math.log1p(n_chg) - float(h.mean())) / max(float(h.std()), 0.25)
    value = max(0.0, (state.cusum if state else 0.0) + z - CUSUM_K)
    days = ((state.drift_days if state else 0) + 1) if value > 0 else 0
    return {"value": float(value), "days": int(days), "alert": bool(value > CUSUM_H)}


def latest(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID,
           domain: UUID) -> tuple[State | None, str | None]:
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT state_digest FROM scoring_state WHERE domain_id = %s ORDER BY id DESC LIMIT 1",
                    (domain,))
        row = cur.fetchone()
    if row is None:
        return None, None
    return load(store.get(tenant, row["state_digest"])), str(row["state_digest"])


def save(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID, domain: UUID,
         batch: UUID | None, s: State, prev: str | None) -> str:
    digest = store.put(tenant, dump(s))
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT ns_scoring_state_add(%s, %s, %s, %s)", (domain, batch, digest, prev))
    return digest


def clean(rows: Rows) -> Rows:  # the feature code reads text fields, the source may send null
    return {i: {k: ("" if v is None and k in ("title", "department") else v) for k, v in r.items()}
            for i, r in rows.items()}


def features(state: State | None, base: Rows, cand: Rows, plans: list[dict[str, Any]], iso: str,
              split: str = "train") -> tuple[dict[str, float], set[str], Extractor]:
    """The one place that turns (saved state, base, candidate, plans) into the features of a batch.
    `assess`, `advance` and the stream-equality test all call it. The extractor is a copy built
    from the saved state: the saved state itself never changes. Split `train` on the copy counts
    repeated moves inside the day like the stream does (ADR-0015, build notes)."""
    base, cand = clean(base), clean(cand)
    changes: dict[str, dict[str, Any] | None] = {i: r for i, r in cand.items() if base.get(i) != r}
    changes.update({i: None for i in base if i not in cand})
    ex = extractor(state, base, iso)
    od, explained = day(iso, split, cand, changes, base, plans)
    return ex.step(od), explained, ex
