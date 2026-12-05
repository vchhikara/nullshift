"""Training eligibility (OPSML-02, OPSML-03). The database view `training_eligible` decides which
batches count. This module reads that view, takes the independent audit sample, and bounds how far
a new model may move from the protected anchor."""
from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID

import psycopg

from nullshift.control.release import tenant_tx
from nullshift.training.artifact import Rows


def eligible_rows(conn: psycopg.Connection[Any], tenant: UUID, domain: UUID | None = None) -> Rows:
    """Features of eligible batches of one domain, oldest first. Needs the training login or a
    stronger one. `domain` may be left out only for a tenant with one domain."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT day, features FROM training_eligible WHERE domain_id = ns_resolve_domain(%s)"
                    " ORDER BY day, batch_id", (domain,))
        return [(str(r["day"]), {k: float(v) for k, v in r["features"].items()})
                for r in cur.fetchall()]


def cap(conn: psycopg.Connection[Any], tenant: UUID) -> float:
    """The adaptation limit of the tenant (database policy, 0.3 when the tenant has none)."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT ns_training_cap() AS c")
        return float(cur.fetchone()["c"])  # type: ignore[index]


def effective_fraction(policy: float, wanted: float | None) -> float:
    """The caller may lower the database limit and never raise it."""
    return policy if wanted is None else min(policy, wanted)


def audit_sample(batch_ids: list[str], rate: float, key: str) -> list[str]:
    """Deterministic independent sample of unflagged batches for human verification. It does not
    depend on any score, so labels are not limited to batches the detector held."""
    cut = int(rate * 2**32)
    return [b for b in batch_ids
            if int.from_bytes(hashlib.sha256(f"{key}|{b}".encode()).digest()[:4], "big") < cut]


def bounded(anchor: Rows, eligible: Rows, max_fraction: float, skip: frozenset[str] = frozenset()) -> Rows:
    """Anchor first, then the most recent new days, at most `max_fraction` of the anchor size.
    A day appears once: days already in the anchor (or in `skip`) and repeated days are dropped."""
    seen = {iso for iso, _ in anchor} | set(skip)
    new: Rows = []
    for r in eligible:
        if r[0] not in seen:
            seen.add(r[0])
            new.append(r)
    cap = int(max_fraction * len(anchor))
    return anchor + (new[-cap:] if cap > 0 else [])


def adapt(anchor_train: Rows, anchor_cal: Rows, eligible: Rows, max_fraction: float,
          cal_share: float = 0.4) -> tuple[Rows, Rows]:
    """Bounded adaptation. Anchor rows stay first in both lists. New eligible days (at most
    `max_fraction` of the anchor) fill the model history first, the most recent share refreshes
    the calibration set so thresholds can follow legitimate drift. Contaminated eligible days
    would reach the calibration set too, which the shadow gate must catch."""
    new = bounded(anchor_train, eligible, max_fraction, frozenset(iso for iso, _ in anchor_cal))[len(anchor_train):]
    k = len(new) - int(cal_share * len(new))
    return anchor_train + new[:k], anchor_cal + new[k:]
