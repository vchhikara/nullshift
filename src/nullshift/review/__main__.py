"""Start the review app on 127.0.0.1: `uv run python -m nullshift.review` (scripts/dev.sh does it).

Settings come from the environment: NS_KC_URL (default http://127.0.0.1:8180), NS_REVIEW_PORT (8400),
NS_REVIEW_DB (nullshift_dev), NS_SECRETS. The secrets `ns_release`, `review_session_key` and
`review_pepper` are read from var/secrets. The last two are created (mode 0600) when missing.
"""
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import urlencode

import httpx
import psycopg
import uvicorn

from nullshift.auth.tokens import TokenVerifier
from nullshift.review.app import create_app
from nullshift.review.session import OidcConfig, Sessions

ROOT = Path(__file__).resolve().parents[3]


def secret(d: Path, name: str, make: bool = False) -> str:
    f = d / name
    if make and not f.exists():
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as h:
            h.write(secrets.token_hex(32))
    return f.read_text().strip()


def build() -> tuple[object, int]:
    kc = os.environ.get("NS_KC_URL", "http://127.0.0.1:8180")
    port = int(os.environ.get("NS_REVIEW_PORT", "8400"))
    db = os.environ.get("NS_REVIEW_DB", "nullshift_dev")
    d = Path(os.environ.get("NS_SECRETS", ROOT / "var" / "secrets"))
    realm = f"{kc}/realms/nullshift"
    jwks = httpx.get(f"{realm}/protocol/openid-connect/certs", timeout=10).raise_for_status().json()
    verifier = TokenVerifier(jwks, realm, "nullshift-api")
    me = f"http://127.0.0.1:{port}"
    cfg = OidcConfig(
        f"{realm}/protocol/openid-connect/auth", f"{realm}/protocol/openid-connect/token",
        f"{realm}/protocol/openid-connect/logout?" + urlencode({
            "client_id": "nullshift-ui", "post_logout_redirect_uri": f"{me}/signed-out"}),
        "nullshift-ui", f"{me}/auth/callback", f"{me}/signed-out")
    sessions = Sessions(bytes.fromhex(secret(d, "review_session_key", True)), verifier, cfg)
    dsn = (f"host=127.0.0.1 port={os.environ.get('NS_PG_PORT', '54329')} dbname={db} "
           f"user=ns_release password={secret(d, 'ns_release')}")
    app = create_app(verifier, lambda: psycopg.connect(dsn),
                     bytes.fromhex(secret(d, "review_pepper", True)), sessions)
    return app, port


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("refuse: do not run as root")
    application, listen = build()
    uvicorn.run(application, host="127.0.0.1", port=listen, log_level="info")  # type: ignore[arg-type]
