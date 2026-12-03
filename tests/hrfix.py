"""Fixtures: the mock HR service runs as its own process with its own credentials."""
import os
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from nullshift.ingest.hr_client import HrClient, Limits

ROOT = Path(__file__).resolve().parents[1]


def row(i: str, mgr: str | None = None, status: str = "active", dept: str | None = "ops",
        title: str | None = "staff", priv: bool = False) -> dict[str, Any]:
    return {"id": i, "status": status, "manager_id": mgr, "department": dept, "title": title,
            "privileged": priv}


def org(n: int = 8) -> list[dict[str, Any]]:
    """e0 is the top. Each later person reports to the one before the middle."""
    return [row("e0", None)] + [row(f"e{k}", f"e{k // 2}") for k in range(1, n)]


class MockHr:
    def __init__(self, port: int, token: str, control: str, proc: subprocess.Popen[bytes]) -> None:
        self.url = f"http://127.0.0.1:{port}"
        self.token, self.control_token, self.proc = token, control, proc

    def _c(self, method: str, path: str, **kw: Any) -> httpx.Response:
        r = httpx.request(method, self.url + path, headers={"X-Control-Token": self.control_token},
                          timeout=5, **kw)
        r.raise_for_status()
        return r

    def publish(self, rows: list[dict[str, Any]], page_size: int | None = None) -> int:
        body: dict[str, Any] = {"rows": rows}
        if page_size:
            body["page_size"] = page_size
        return int(self._c("POST", "/_control/generations", json=body).json()["generation"])

    def faults(self, **f: Any) -> None:
        self._c("PUT", "/_control/faults", json=f)

    def client(self, limits: Limits | None = None, source_id: str = "hr-1") -> HrClient:
        return HrClient(self.url, self.token, source_id, "employees", limits or Limits(retries=2))


@pytest.fixture
def hr() -> Iterator[MockHr]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    token, control = secrets.token_hex(16), secrets.token_hex(16)
    env = {**os.environ, "MOCK_HR_TOKEN": token, "MOCK_HR_CONTROL_TOKEN": control,
           "MOCK_HR_PORT": str(port)}
    proc = subprocess.Popen([sys.executable, "-I", str(ROOT / "services/mock_hr/main.py")],
                            env=env, cwd=ROOT)
    try:
        for _ in range(100):
            try:
                httpx.get(f"http://127.0.0.1:{port}/openapi.json", timeout=1).raise_for_status()
                break
            except httpx.HTTPError:
                time.sleep(0.1)
        else:
            raise RuntimeError("mock HR did not start")
        yield MockHr(port, token, control, proc)
    finally:
        proc.terminate()
        proc.wait(5)
