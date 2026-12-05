"""Prometheus text exposition without a client library, and business gauges read from SQL."""
from __future__ import annotations

import threading
from typing import Any
from uuid import UUID

import psycopg

from nullshift.control.release import tenant_tx

MAX_SERIES = 100  # per metric. More values fold into one "other" series, so labels stay bounded
_FORBIDDEN = {"id", "employee", "employee_id", "batch_id", "user", "subject", "name"}
BUCKETS = (0.005, 0.01, 0.05, 0.1, 0.5, 1, 5, 10, 60, 300, 1800)


class Registry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._m: dict[str, dict[str, Any]] = {}

    def _get(self, kind: str, name: str, help_: str, labels: tuple[str, ...]) -> dict[str, Any]:
        bad = _FORBIDDEN & set(labels)
        if bad:
            raise ValueError(f"label name not allowed: {sorted(bad)}")
        m = self._m.setdefault(name, {"kind": kind, "help": help_, "labels": labels, "s": {}})
        if m["kind"] != kind or m["labels"] != labels:
            raise ValueError(f"metric {name} redefined")
        return m

    def _key(self, m: dict[str, Any], values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(m["labels"]):
            raise ValueError("wrong label count")
        if values not in m["s"] and len(m["s"]) >= MAX_SERIES:
            return tuple("other" for _ in values)
        return values

    def inc(self, name: str, help_: str, labels: tuple[str, ...] = (), values: tuple[str, ...] = (),
            by: float = 1.0) -> None:
        with self._lock:
            m = self._get("counter", name, help_, labels)
            k = self._key(m, values)
            m["s"][k] = m["s"].get(k, 0.0) + by

    def set(self, name: str, help_: str, value: float, labels: tuple[str, ...] = (),
            values: tuple[str, ...] = ()) -> None:
        with self._lock:
            m = self._get("gauge", name, help_, labels)
            m["s"][self._key(m, values)] = float(value)

    def observe(self, name: str, help_: str, seconds: float, labels: tuple[str, ...] = (),
                values: tuple[str, ...] = ()) -> None:
        with self._lock:
            m = self._get("histogram", name, help_, labels)
            k = self._key(m, values)
            h = m["s"].setdefault(k, {"b": [0] * len(BUCKETS), "sum": 0.0, "n": 0})
            for i, ub in enumerate(BUCKETS):
                if seconds <= ub:
                    h["b"][i] += 1
            h["sum"] += seconds
            h["n"] += 1

    def render(self) -> str:
        def lab(names: tuple[str, ...], vals: tuple[str, ...], extra: str = "") -> str:
            esc = [v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") for v in vals]  # Prometheus text format
            parts = [f'{n}="{v}"' for n, v in zip(names, esc, strict=True)]
            if extra:
                parts.append(extra)
            return "{" + ",".join(parts) + "}" if parts else ""

        out: list[str] = []
        with self._lock:
            for name in sorted(self._m):
                m = self._m[name]
                out += [f"# HELP {name} {m['help']}", f"# TYPE {name} {m['kind']}"]
                for vals in sorted(m["s"]):
                    s = m["s"][vals]
                    if m["kind"] == "histogram":
                        out += [f"{name}_bucket{lab(m['labels'], vals, f'le=\"{ub}\"')} {c}"
                                for ub, c in zip(BUCKETS, s["b"], strict=True)]
                        out += [f"{name}_bucket{lab(m['labels'], vals, 'le=\"+Inf\"')} {s['n']}",
                                f"{name}_sum{lab(m['labels'], vals)} {s['sum']}",
                                f"{name}_count{lab(m['labels'], vals)} {s['n']}"]
                    else:
                        out.append(f"{name}{lab(m['labels'], vals)} {s}")
        return "\n".join(out) + "\n"


def business_metrics(conn: psycopg.Connection[Any], tenant: UUID, reg: Registry) -> None:
    """Fill SRE-02 gauges for one tenant from the control plane (read only, row security applies).
    Use the `ns_release` login. The tenant is never a label. Run one registry per tenant or sum later.
    Evidence gauges (score, hold rate, drift, unsupported cohort) read the current assessment of each
    held batch. A missing evidence key counts as 0."""
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT state, count(*) AS n, coalesce(max(extract(epoch FROM now() - created_at)), 0)"
                    " AS age FROM batch GROUP BY state")
        rows = cur.fetchall()
        for r in rows:
            reg.set("nullshift_batches", "Batches by state", r["n"], ("state",), (r["state"],))
            reg.set("nullshift_batch_oldest_age_seconds", "Age of the oldest batch by state",
                    float(r["age"]), ("state",), (r["state"],))
        cur.execute("SELECT count(*) AS n FROM operation WHERE state IN ('UNCERTAIN', 'MANUAL')")
        reg.set("nullshift_operations_uncertain", "Operations in UNCERTAIN or MANUAL", cur.fetchone()["n"])  # type: ignore[index]
        cur.execute("SELECT coalesce(sum(approved_generation - reconciled_generation), 0) AS n"
                    " FROM identity_domain")
        reg.set("nullshift_unreconciled_generations", "Approved generations not yet reconciled",
                float(cur.fetchone()["n"]))  # type: ignore[index]
        cur.execute("SELECT s.external_id AS source, extract(epoch FROM now() - max(m.ingested_at)) AS age"
                    " FROM source s LEFT JOIN batch_manifest m ON m.tenant_id = s.tenant_id"
                    " AND m.source_id = s.id GROUP BY s.id, s.external_id")
        worst: dict[str, float] = {}  # one external_id can exist in two domains: keep the staler one
        never = 0
        for r in cur.fetchall():
            if r["age"] is None:  # no sealed batch: nothing to age, so it is only counted
                never += 1
            else:
                worst[r["source"]] = max(worst.get(r["source"], 0.0), float(r["age"]))
        for src, age in sorted(worst.items(), key=lambda kv: -kv[1]):  # stalest first, so the cap keeps it
            reg.set("nullshift_source_freshness_seconds", "Seconds since the newest sealed batch of each source",
                    age, ("source",), (src,))
        reg.set("nullshift_sources_never_delivered", "Sources that never sealed a batch", never)
        cur.execute("SELECT count(*) AS n FROM batch b WHERE b.state = 'held' AND NOT EXISTS ("
                    " SELECT 1 FROM assessment a JOIN model_pointer p ON p.champion_id = a.model_id"
                    " WHERE a.batch_id = b.id AND a.batch_version = b.version)")
        reg.set("nullshift_held_without_current_assessment",
                "Held batches whose assessment is missing or stale", cur.fetchone()["n"])  # type: ignore[index]

        _evidence_gauges(cur, reg)
    from nullshift.obs.review_metrics import review_metrics
    review_metrics(conn, tenant, reg)


HOLD_RATE_MIN_N = 20  # below this many assessments in the window the rate is noise, so the gauge is 0
_JSON_EMPTY = "('null'::jsonb, 'false'::jsonb, '0'::jsonb, '[]'::jsonb, '{}'::jsonb, '\"\"'::jsonb)"


def _evidence_gauges(cur: psycopg.Cursor[Any], reg: Registry) -> None:
    cur.execute(
        "SELECT coalesce(max(CASE WHEN jsonb_typeof(a.evidence->'score') = 'number'"
        "  AND jsonb_typeof(a.evidence->'threshold') = 'number' AND (a.evidence->>'threshold')::float8 > 0"
        "  THEN (a.evidence->>'score')::float8 / (a.evidence->>'threshold')::float8 END), 0) AS ratio,"
        " coalesce(max(CASE WHEN jsonb_typeof(a.evidence#>'{drift,value}') = 'number'"
        "  THEN (a.evidence#>>'{drift,value}')::float8 END), 0) AS drift,"
        " count(*) FILTER (WHERE a.evidence#>'{drift,alert}' = 'true'::jsonb) AS drift_alert,"
        f" count(*) FILTER (WHERE coalesce(a.evidence->'unsupported_cohort', 'null'::jsonb) NOT IN {_JSON_EMPTY})"
        "  AS unsupported"
        " FROM batch b JOIN assessment a ON a.batch_id = b.id AND a.batch_version = b.version"
        " JOIN model_pointer p ON p.champion_id = a.model_id WHERE b.state = 'held'")
    r = cur.fetchone()
    assert r is not None
    reg.set("nullshift_held_score_ratio_max", "Largest score over threshold among held batches",
            float(r["ratio"]))
    reg.set("nullshift_drift_value", "Largest drift value among held batches", float(r["drift"]))
    reg.set("nullshift_drift_alert_batches", "Held batches whose drift watch raised its alert", r["drift_alert"])
    reg.set("nullshift_unsupported_cohort_batches", "Held batches with an unsupported cohort", r["unsupported"])
    cur.execute("SELECT count(*) AS n, count(*) FILTER (WHERE (evidence->>'hold') = 'true') AS h"
                " FROM assessment WHERE created_at > now() - interval '24 hours'")
    r = cur.fetchone()
    assert r is not None
    reg.set("nullshift_assessments_24h", "Assessments written in the last 24 hours", r["n"])
    reg.set("nullshift_hold_rate_24h", "Share of assessments in the last 24 hours that recommend hold",
            r["h"] / r["n"] if r["n"] >= HOLD_RATE_MIN_N else 0.0)
