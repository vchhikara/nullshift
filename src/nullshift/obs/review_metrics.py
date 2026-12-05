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
    Latency = decision time minus the time of the first assessment of the batch (the assessment is written when the
    batch becomes held). A batch with no assessment falls back to its creation time."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT d.verdict, count(*) AS n,"
                    " coalesce(avg(extract(epoch FROM d.decided_at - h.at)), 0) AS mean,"
                    " coalesce(percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM d.decided_at - h.at)), 0) AS p50,"
                    " coalesce(max(extract(epoch FROM d.decided_at - h.at)), 0) AS worst"
                    " FROM decision d JOIN batch b ON b.tenant_id = d.tenant_id AND b.id = d.batch_id"
                    " CROSS JOIN LATERAL (SELECT coalesce((SELECT min(a.created_at) FROM assessment a"
                    " WHERE a.tenant_id = b.tenant_id AND a.batch_id = b.id), b.created_at) AS at) h"
                    " GROUP BY d.verdict")
        for r in cur.fetchall():
            v = (r["verdict"],)
            reg.set("nullshift_review_decisions", "Decisions by verdict", r["n"], ("verdict",), v)
            reg.set("nullshift_review_latency_mean_seconds", "Mean seconds from the first assessment to decision",
                    float(r["mean"]), ("verdict",), v)
            reg.set("nullshift_review_latency_median_seconds", "Median seconds from the first assessment to decision",
                    float(r["p50"]), ("verdict",), v)
            reg.set("nullshift_review_latency_max_seconds", "Longest seconds from the first assessment to decision",
                    float(r["worst"]), ("verdict",), v)
