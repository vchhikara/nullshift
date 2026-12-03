"""Run the gateway as its own process. Settings come from the environment (127.0.0.1 only)."""
import json
import os
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
import uvicorn

from nullshift.artifacts import FileArtifactStore

from .app import Grant, create_app

if __name__ == "__main__":
    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(os.environ["NS_GW_DSN"])

    grants = {t: Grant(UUID(g["tenant"]), UUID(g["domain"]), g["target"])
              for t, g in json.loads(os.environ["NS_GW_GRANTS"]).items()}
    app = create_app(connect, FileArtifactStore(Path(os.environ["NS_GW_STORE"])), grants,
                     bytes.fromhex(os.environ["NS_GW_KEY"]),
                     page_rows=int(os.environ.get("NS_GW_PAGE_ROWS", "3")),
                     reader_ttl=int(os.environ.get("NS_GW_READER_TTL", "300")),
                     cursor_ttl=int(os.environ.get("NS_GW_CURSOR_TTL", "300")))
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["NS_GW_PORT"]), log_level="warning")
