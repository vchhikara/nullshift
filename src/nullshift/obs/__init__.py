"""Telemetry (SRE-01, SRE-02, SEC-03): JSON logs with redaction and Prometheus text metrics.

No new dependency. Logs carry batch, tenant and trace ids, stage and timing, never row content,
tokens or secrets. Metric labels come from a fixed name list and a bounded value set, so an employee
id can never become a label.
"""
from .logs import JsonFormatter, bind_trace, new_trace, stage
from .metrics import Registry, business_metrics

__all__ = ["JsonFormatter", "Registry", "bind_trace", "business_metrics", "new_trace", "stage"]
