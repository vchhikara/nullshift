"""Start the review app on 127.0.0.1: `uv run python -m nullshift.review` (scripts/dev.sh does it).

Settings come from the environment: NS_KC_URL (default http://127.0.0.1:8180), NS_REVIEW_PORT (8400),
NS_REVIEW_DB (nullshift_dev), NS_SECRETS. See nullshift/config.py for the full list (NS_PUBLIC_URL, NS_TLS_CERT, NS_TLS_KEY...). The secrets `ns_release`, `review_session_key` and
`review_pepper` are read from var/secrets. The last two are created (mode 0600) when missing.
"""
import logging
import os
import secrets
import sys
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlencode

import httpx
import psycopg
import uvicorn

from nullshift import config
from nullshift.auth.tokens import TokenVerifier
from nullshift.obs.logs import JsonFormatter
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


def build(env: Mapping[str, str] | None = None) -> tuple[object, config.Settings]:
    s = config.load(env)
    d = s.secrets_dir
    realm = f"{s.kc_url}/realms/nullshift"
    jwks = httpx.get(f"{realm}/protocol/openid-connect/certs", timeout=10).raise_for_status().json()
    verifier = TokenVerifier(jwks, realm, "nullshift-api")
    me = s.public_url
    cfg = OidcConfig(
        f"{realm}/protocol/openid-connect/auth", f"{realm}/protocol/openid-connect/token",
        f"{realm}/protocol/openid-connect/logout?" + urlencode({
            "client_id": "nullshift-ui", "post_logout_redirect_uri": f"{me}/signed-out"}),
        "nullshift-ui", f"{me}/auth/callback", f"{me}/signed-out")
    sessions = Sessions(bytes.fromhex(secret(d, "review_session_key", True)), verifier, cfg, ttl=s.session_ttl)
    dsn = (f"host={s.pg_host} port={s.pg_port} dbname={s.db_name} "
           f"user=ns_release password={secret(d, 'ns_release')}")
    app = create_app(verifier, lambda: psycopg.connect(dsn),
                     bytes.fromhex(secret(d, "review_pepper", True)), sessions, max_body=s.max_body_bytes)
    return app, s


if __name__ == "__main__":
    h = logging.StreamHandler()
    h.setFormatter(JsonFormatter())
    logging.basicConfig(level=config.log_level(os.environ), handlers=[h], force=True)
    try:
        application, st = build()
    except config.ConfigError as e:
        sys.exit(f"refuse to start: {e}")
    except httpx.HTTPError as e:  # the sign-in provider is not reachable: no safe way to check tokens
        sys.exit(f"refuse to start: cannot read the signing keys from the sign-in provider ({type(e).__name__})")
    log = logging.getLogger("nullshift.review")
    log.info("starting", extra={"fields": st.describe()})
    # Our own middleware writes one JSON line per request, so uvicorn's access log stays off.
    uvicorn.run(application, host=st.review_host, port=st.review_port, log_config=None,  # type: ignore[arg-type]
                access_log=False, ssl_certfile=str(st.tls_cert) if st.tls_cert else None,
                ssl_keyfile=str(st.tls_key) if st.tls_key else None)
