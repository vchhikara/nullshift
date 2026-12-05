"""Serve the business gauges of ONE tenant as Prometheus text on 127.0.0.1 (D2). The tenant is never a label,
so run one exporter per tenant (a second port each).

Usage: NS_METRICS_TENANT=<uuid> uv run python scripts/metrics_exporter.py [--port 9097] [--db nullshift_dev]
Uses the `ns_release` login (row security applies). Read only."""
import argparse
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from nullshift.obs import Registry, business_metrics

ROOT = Path(__file__).resolve().parent.parent
SECRETS = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=9097)
    ap.add_argument("--db", default=os.environ.get("NS_REVIEW_DB", "nullshift_dev"))
    a = ap.parse_args(argv)
    tenant = UUID(os.environ["NS_METRICS_TENANT"])
    pw = (SECRETS / "ns_release").read_text().strip()
    port = os.environ.get("NS_PG_PORT", "54329")

    class H(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path != "/metrics":
                self.send_error(404)
                return
            reg = Registry()
            with psycopg.connect(host="127.0.0.1", port=port, dbname=a.db, user="ns_release", password=pw,
                                 row_factory=dict_row) as c:
                business_metrics(c, tenant, reg)
            body = reg.render().encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            pass

    HTTPServer(("127.0.0.1", a.port), H).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
