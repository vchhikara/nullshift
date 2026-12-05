"""Reviewer latency and outcome metrics (D5). Read only. They measure people. They never release a batch.

Hold-every-batch stays (GOV-06). These numbers are the data that a later pass-through decision needs
(see docs/review/pass-through-exit-criteria.md). Add one line to `business_metrics` in `metrics.py`:
    review_metrics(conn, tenant, reg)
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

import psycopg

from nullshift.control.release import tenant_tx
from nullshift.obs.metrics import Registry


def review_metrics(conn: psycopg.Connection[Any], tenant: UUID, reg: Registry) -> None:
    """Fill gauges for one tenant. Use the `ns_release` login. The tenant and reviewer are never labels.
    Latency = decision time minus batch creation time (the batch is created at seal, held within seconds)."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT d.verdict, count(*) AS n,"
                    " coalesce(avg(extract(epoch FROM d.decided_at - b.created_at)), 0) AS mean,"
                    " coalesce(percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM d.decided_at - b.created_at)), 0) AS p50,"
                    " coalesce(max(extract(epoch FROM d.decided_at - b.created_at)), 0) AS worst"
                    " FROM decision d JOIN batch b ON b.tenant_id = d.tenant_id AND b.id = d.batch_id"
                    " GROUP BY d.verdict")
        for r in cur.fetchall():
            v = (r["verdict"],)
            reg.set("nullshift_review_decisions", "Decisions by verdict", r["n"], ("verdict",), v)
            reg.set("nullshift_review_latency_mean_seconds", "Mean seconds from batch creation to decision",
                    float(r["mean"]), ("verdict",), v)
            reg.set("nullshift_review_latency_median_seconds", "Median seconds from batch creation to decision",
                    float(r["p50"]), ("verdict",), v)
            reg.set("nullshift_review_latency_max_seconds", "Longest seconds from batch creation to decision",
                    float(r["worst"]), ("verdict",), v)
