"""Structured JSON logs. One line per event, the trace id comes from a context variable."""
from __future__ import annotations

import contextvars
import json
import logging
import re
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

_trace: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="-")
# Keys whose value is never written. Row fields (title, department, manager) are included.
_SECRET_KEY = re.compile(r"(token|secret|password|passwd|authorization|api[_-]?key|credential|cookie|mac"
                         r"|rows?|payload|title|department|manager|employee|evidence)", re.IGNORECASE)
_SECRET_VAL = re.compile(r"(Bearer\s+\S+|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"
                         r"|postgres(ql)?(\+\w+)?://\S+|password=\S+)", re.IGNORECASE)
MAX_VALUE = 300


def new_trace() -> str:
    return uuid.uuid4().hex


@contextmanager
def bind_trace(trace_id: str | None = None) -> Iterator[str]:
    """Set the trace id for the work inside the block (one id per batch lifecycle)."""
    t = trace_id or new_trace()
    tok = _trace.set(t)
    try:
        yield t
    finally:
        _trace.reset(tok)


def scrub(v: Any) -> Any:
    if isinstance(v, str):
        return _SECRET_VAL.sub("[redacted]", v)[:MAX_VALUE]
    if isinstance(v, dict):
        return {k: "[redacted]" if _SECRET_KEY.search(str(k)) else scrub(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [scrub(x) for x in v[:20]]
    return v if isinstance(v, (int, float, bool)) or v is None else scrub(str(v))


class JsonFormatter(logging.Formatter):
    """Extra fields go in `record.fields` (a dict) through `logging.info("msg", extra={"fields": {..}})`."""

    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {"ts": round(record.created, 3), "level": record.levelname,
                               "logger": record.name, "msg": scrub(record.getMessage()),
                               "trace_id": _trace.get()}
        out.update(scrub(getattr(record, "fields", {}) or {}))
        if record.exc_info:  # the exception type only, the text may hold row values
            out["exc"] = record.exc_info[0].__name__ if record.exc_info[0] else "error"
        return json.dumps(out, sort_keys=True)


@contextmanager
def stage(log: logging.Logger, name: str, **fields: Any) -> Iterator[None]:
    """Log one stage with its elapsed seconds and outcome."""
    t = time.perf_counter()
    status = "ok"
    try:
        yield
    except BaseException:
        status = "error"
        raise
    finally:
        log.info("stage", extra={"fields": {"stage": name, "status": status,
                                            "seconds": round(time.perf_counter() - t, 4), **fields}})
