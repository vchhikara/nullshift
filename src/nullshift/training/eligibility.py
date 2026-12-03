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


def eligible_rows(conn: psycopg.Connection[Any], tenant: UUID) -> Rows:
    """Features of eligible batches, oldest first. Needs the training login or a stronger one."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT day, features FROM training_eligible ORDER BY day, batch_id")
        return [(str(r["day"]), {k: float(v) for k, v in r["features"].items()})
                for r in cur.fetchall()]


def audit_sample(batch_ids: list[str], rate: float, key: str) -> list[str]:
    """Deterministic independent sample of unflagged batches for human verification. It does not
    depend on any score, so labels are not limited to batches the detector held."""
    cut = int(rate * 2**32)
    return [b for b in batch_ids
            if int.from_bytes(hashlib.sha256(f"{key}|{b}".encode()).digest()[:4], "big") < cut]


def bounded(anchor: Rows, eligible: Rows, max_fraction: float) -> Rows:
    """Anchor first, then the most recent new days, at most `max_fraction` of the anchor size."""
    seen = {iso for iso, _ in anchor}
    new = [r for r in eligible if r[0] not in seen]
    cap = int(max_fraction * len(anchor))
    return anchor + (new[-cap:] if cap > 0 else [])
