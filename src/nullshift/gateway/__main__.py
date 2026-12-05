"""Run the gateway as its own process. Settings come from the environment (127.0.0.1 only).

NS_GW_DSN and NS_GW_KEY may be given as NS_GW_DSN_FILE and NS_GW_KEY_FILE (a path to a file with mode 0600),
so that the password does not sit in the process environment."""
import json
import os
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
import uvicorn

from nullshift.artifacts import FileArtifactStore
from nullshift.config import read_secret
from nullshift.review.ratelimit import RateLimit

from .app import DEFAULT_RATE, Grant, create_app

if __name__ == "__main__":
    def from_file(name: str) -> str:
        """A secret may come from a file (mode 0600, preferred) or from the environment."""
        f = os.environ.get(name + "_FILE")
        return read_secret(Path(f).parent, Path(f).name) if f else os.environ[name]

    dsn = from_file("NS_GW_DSN")

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(dsn)

    grants = {t: Grant(UUID(g["tenant"]), UUID(g["domain"]), g["target"])
              for t, g in json.loads(os.environ["NS_GW_GRANTS"]).items()}
    app = create_app(connect, FileArtifactStore(Path(os.environ["NS_GW_STORE"])), grants,
                     bytes.fromhex(from_file("NS_GW_KEY")),
                     page_rows=int(os.environ.get("NS_GW_PAGE_ROWS", "3")),
                     reader_ttl=int(os.environ.get("NS_GW_READER_TTL", "300")),
                     cursor_ttl=int(os.environ.get("NS_GW_CURSOR_TTL", "300")),
                     rate_limit=RateLimit(limit=int(os.environ.get("NS_GW_RATE_LIMIT", str(DEFAULT_RATE)))))
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["NS_GW_PORT"]), log_level="warning")
