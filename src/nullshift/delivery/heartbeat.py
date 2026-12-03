"""Keep a lease alive while one worker does slow work (GOV-04).

A second thread with its own database connection extends the lease every third of its time.
The thread stops when the lease cannot be extended (expired or taken over) or when the work ends.
It never decides anything. The fencing check in SQL still refuses a stale worker.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from types import TracebackType
from typing import Any, Self
from uuid import UUID

import psycopg

from nullshift.control.release import tenant_tx

log = logging.getLogger("nullshift.heartbeat")


class Heartbeat:
    def __init__(self, connect: Callable[[], psycopg.Connection[Any]], tenant: UUID, domain: UUID,
                 fence: int, ttl: int) -> None:
        self.connect, self.tenant, self.domain, self.fence, self.ttl = connect, tenant, domain, fence, ttl
        self.lost = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="lease-heartbeat", daemon=True)

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, et: type[BaseException] | None, e: BaseException | None,
                 tb: TracebackType | None) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def _run(self) -> None:
        try:
            with self.connect() as conn:
                while not self._stop.wait(self.ttl / 3):
                    with tenant_tx(conn, self.tenant) as cur:
                        cur.execute("SELECT ns_renew_lease(%s, %s, %s) AS ok",
                                    (self.domain, self.fence, self.ttl))
                        row = cur.fetchone()
                    if not (row and row["ok"]):
                        self.lost.set()
                        log.warning("lease not renewed", extra={"fields": {"domain": str(self.domain)}})
                        return
        except psycopg.Error as e:
            self.lost.set()
            log.warning("lease heartbeat failed", extra={"fields": {"error": type(e).__name__}})
