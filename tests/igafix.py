"""Fixtures: the mock IGA runs as its own process with its own SQLite ledger and credentials."""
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

from nullshift.delivery.target import IgaClient

ROOT = Path(__file__).resolve().parents[1]


class MockIga:
    def __init__(self, port: int, tokens: dict[str, str], key: bytes, proc: Any) -> None:
        self.port, self.url, self.tokens, self.key, self.proc = (
            port, f"http://127.0.0.1:{port}", tokens, key, proc)

    def client(self, who: str = "push", timeout: float = 1.0, url: str | None = None) -> IgaClient:
        c = IgaClient(url or self.url, self.tokens[who], self.key, timeout)
        return c

    def _ctl(self, method: str, path: str, **kw: Any) -> Any:
        r = httpx.request(method, self.url + path, headers={"X-Control-Token":
                          self.tokens["control"]}, timeout=10, **kw)
        r.raise_for_status()
        return r.json()

    def faults(self, **f: Any) -> None:
        self._ctl("PUT", "/_control/faults", json=f)

    def tick(self) -> int:
        return int(self._ctl("POST", "/_control/tick")["applied"])

    def pull_start(self, gateway: str, token: str, domain: Any) -> dict[str, Any]:
        out: dict[str, Any] = self._ctl("POST", "/_control/pull/start", json={
            "gateway": gateway, "token": token, "domain": str(domain)})
        return out

    def pull_continue(self, session: str, pages: int | None = None) -> dict[str, Any]:
        out: dict[str, Any] = self._ctl("POST", "/_control/pull/continue",
                                        json={"session": session, "pages": pages})
        return out

    def ledger(self) -> dict[str, Any]:
        """The independent oracle: a separate credential and endpoint."""
        r = httpx.get(self.url + "/oracle/ledger", timeout=5,
                      headers={"Authorization": f"Bearer {self.tokens['oracle']}"})
        r.raise_for_status()
        out: dict[str, Any] = r.json()
        return out

    def effects(self) -> list[dict[str, Any]]:
        return list(self.ledger()["effect"])


@pytest.fixture
def iga(tmp_path: Path) -> Iterator[MockIga]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    tokens = {k: secrets.token_hex(16) for k in ("push", "readback", "oracle", "control")}
    key = secrets.token_bytes(32)
    env = {**os.environ, "MOCK_IGA_PORT": str(port), "MOCK_IGA_DB": str(tmp_path / "iga.sqlite"),
           "MOCK_IGA_PUSH_TOKEN": tokens["push"], "MOCK_IGA_READBACK_TOKEN": tokens["readback"],
           "MOCK_IGA_ORACLE_TOKEN": tokens["oracle"], "MOCK_IGA_CONTROL_TOKEN": tokens["control"],
           "MOCK_IGA_MAC_KEY": key.hex()}
    proc = subprocess.Popen([sys.executable, "-I", str(ROOT / "services/mock_iga/main.py")],
                            env=env, cwd=ROOT)
    try:
        for _ in range(100):
            try:
                httpx.get(f"http://127.0.0.1:{port}/openapi.json", timeout=1).raise_for_status()
                break
            except httpx.HTTPError:
                time.sleep(0.1)
        else:
            raise RuntimeError("mock IGA did not start")
        yield MockIga(port, tokens, key, proc)
    finally:
        proc.terminate()
        proc.wait(5)
