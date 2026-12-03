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
            parts = [f'{n}="{v}"' for n, v in zip(names, vals, strict=True)]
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
    Not built: unsupported cohorts and drift gauges (no producer exists yet)."""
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
        cur.execute("SELECT coalesce(max(extract(epoch FROM now() - ingested_at)), -1) AS age FROM"
                    " (SELECT max(ingested_at) AS ingested_at FROM batch_manifest) x")
        reg.set("nullshift_source_freshness_seconds", "Seconds since the last sealed batch (-1: none)",
                float(cur.fetchone()["age"]))  # type: ignore[index]
        cur.execute("SELECT count(*) AS n FROM batch b WHERE b.state = 'held' AND NOT EXISTS ("
                    " SELECT 1 FROM assessment a JOIN model_pointer p ON p.champion_id = a.model_id"
                    " WHERE a.batch_id = b.id AND a.batch_version = b.version)")
        reg.set("nullshift_held_without_current_assessment",
                "Held batches whose assessment is missing or stale", cur.fetchone()["n"])  # type: ignore[index]
