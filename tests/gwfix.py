"""Fixture helper: the NullShift pull gateway runs as its own process with the ns_gateway role."""
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx

import nullshift
from conftest import dsn

ROOT = Path(__file__).resolve().parents[1]


class Gateway:
    def __init__(self, url: str, tokens: dict[str, str], key: bytes) -> None:
        self.url, self.tokens, self.key = url, tokens, key

    def get(self, path: str, who: str, **kw: Any) -> httpx.Response:
        return httpx.get(self.url + path, headers={"Authorization": f"Bearer {self.tokens[who]}"},
                         timeout=5, **kw)

    def post(self, path: str, who: str, **kw: Any) -> httpx.Response:
        return httpx.post(self.url + path, headers={"Authorization": f"Bearer {self.tokens[who]}"},
                          timeout=5, **kw)

    def open(self, domain: Any, who: str = "a") -> httpx.Response:
        return self.post(f"/v1/domains/{domain}/open", who)

    def pages(self, cursor: str, who: str = "a") -> httpx.Response:
        return self.get("/v1/pages", who, params={"cursor": cursor})

    def drain(self, cursor: str | None, who: str = "a") -> tuple[list[str], set[int]]:
        lines: list[str] = []
        gens: set[int] = set()
        while cursor:
            doc = self.pages(cursor, who).json()
            lines += doc["lines"]
            gens.add(doc["generation"])
            cursor = doc["next"]
        return lines, gens


@contextmanager
def gateway(db: str, store: Path, grants: dict[str, tuple[Any, Any]], **env: Any) -> Iterator[Gateway]:
    """grants: name -> (tenant, domain). One token per name."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    tokens = {n: secrets.token_hex(16) for n in grants}
    unknown = secrets.token_hex(16)
    key = secrets.token_bytes(32)
    cfg = {tokens[n]: {"tenant": str(t), "domain": str(d), "target": f"iga-{n}"}
           for n, (t, d) in grants.items()}
    src = str(Path(nullshift.__file__).resolve().parent.parent)  # the code under test (mutations)
    e = {**os.environ, "NS_GW_DSN": dsn("ns_gateway", db), "NS_GW_GRANTS": json.dumps(cfg),
         "NS_GW_STORE": str(store), "NS_GW_KEY": key.hex(), "NS_GW_PORT": str(port),
         "PYTHONPATH": src, **{k: str(v) for k, v in env.items()}}
    proc = subprocess.Popen([sys.executable, "-m", "nullshift.gateway"], env=e, cwd=ROOT)
    try:
        for _ in range(150):
            try:
                httpx.get(f"http://127.0.0.1:{port}/openapi.json", timeout=1).raise_for_status()
                break
            except httpx.HTTPError:
                time.sleep(0.1)
        else:
            raise RuntimeError("gateway did not start")
        yield Gateway(f"http://127.0.0.1:{port}", {**tokens, "nobody": unknown}, key)
    finally:
        proc.terminate()
        proc.wait(5)
