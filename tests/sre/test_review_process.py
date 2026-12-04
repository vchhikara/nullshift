"""SRE-05, SEC-03: the real review process starts with TLS and a local test certificate, refuses bad
settings, and shuts down on SIGTERM. A test certificate proves the TLS path only. It proves nothing
about a real certificate authority. Skipped when Keycloak is not running (the process reads its keys)."""
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from conftest import PORT, SECRETS

ROOT = Path(__file__).resolve().parents[2]
KC = os.environ.get("NS_KC_URL", "http://127.0.0.1:8180")


def _up() -> bool:
    try:
        return httpx.get(f"{KC}/realms/nullshift", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _up(), reason="Keycloak is not running")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def make_cert(d: Path) -> tuple[Path, Path]:
    cert, key = d / "cert.pem", d / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key),
                    "-out", str(cert), "-days", "1", "-subj", "/CN=127.0.0.1",
                    "-addext", "subjectAltName=IP:127.0.0.1"], check=True, capture_output=True)
    key.chmod(0o600)
    return cert, key


def start(env: dict[str, str]) -> subprocess.Popen[str]:
    return subprocess.Popen([sys.executable, "-m", "nullshift.review"], cwd=ROOT, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env={**os.environ, "NS_KC_URL": KC, "NS_PG_PORT": str(PORT), **env})


def wait_ready(url: str, verify: str | bool, p: subprocess.Popen[str]) -> None:
    for _ in range(100):
        if p.poll() is not None:
            raise AssertionError(f"process ended early: {p.stderr.read() if p.stderr else ''}")
        try:
            if httpx.get(url, verify=verify, timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(0.1)
    raise AssertionError("not ready in 10 seconds")


def test_tls_process_sends_secure_cookies_hsts_and_stops_on_sigterm(db: str, tmp_path: Path) -> None:
    cert, key = make_cert(tmp_path)
    port = free_port()
    base = f"https://127.0.0.1:{port}"
    p = start({"NS_REVIEW_DB": db, "NS_REVIEW_PORT": str(port), "NS_PUBLIC_URL": base,
               "NS_TLS_CERT": str(cert), "NS_TLS_KEY": str(key)})
    try:
        wait_ready(f"{base}/healthz", str(cert), p)
        r = httpx.get(f"{base}/readyz", verify=str(cert))
        assert r.status_code == 200 and "strict-transport-security" in r.headers
        login = httpx.get(f"{base}/login", verify=str(cert), follow_redirects=False)
        assert login.status_code == 303 and login.headers["location"].startswith(f"{KC}/")
        assert f"redirect_uri={base.replace(':', '%3A').replace('/', '%2F')}%2Fauth%2Fcallback" in login.headers["location"]
        cookie = login.headers["set-cookie"].lower()
        assert "secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie
        with pytest.raises(httpx.HTTPError):  # plain http on the TLS port is not served
            httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=2)
        with pytest.raises(httpx.HTTPError):  # a client that does not trust the test certificate is refused
            httpx.get(f"{base}/healthz", timeout=2)
    finally:
        p.send_signal(signal.SIGTERM)
        out, err = p.communicate(timeout=15)
    # uvicorn finishes open requests, then re-raises the signal, so the exit status is -15 (SIGTERM)
    assert p.returncode in (0, -signal.SIGTERM), err[-500:]
    assert "Application shutdown complete" in err + out
    logs = err + out
    assert '"request_id"' in logs and '"status": 200' in logs
    for name in ("ns_release", "review_session_key", "review_pepper"):
        assert (SECRETS / name).read_text().strip() not in logs, name
    assert "BEGIN" not in logs


@pytest.mark.parametrize("env, words", [
    ({"NS_REVIEW_HOST": "0.0.0.0"}, "every interface"),
    ({"NS_REVIEW_PORT": "99999"}, "NS_REVIEW_PORT"),
    ({"NS_PUBLIC_URL": "http://example.org"}, "https"),
    ({"NS_TLS_CERT": "/nonexistent.pem"}, "go together"),
    ({"NS_LOG_LEVEL": "LOUD"}, "NS_LOG_LEVEL"),
    ({"NS_REVIEW_DB": "x; drop table"}, "NS_REVIEW_DB"),
])
def test_bad_settings_stop_the_start_with_a_clear_message(env: dict[str, str], words: str) -> None:
    p = start({"NS_REVIEW_PORT": str(free_port()), **env})
    out, err = p.communicate(timeout=30)
    assert p.returncode not in (0, None), (out, err)
    assert "refuse to start" in err and words in err and "Traceback" not in err


def test_a_missing_sign_in_provider_stops_the_start_with_a_plain_message() -> None:
    p = start({"NS_REVIEW_PORT": str(free_port()), "NS_KC_URL": "http://127.0.0.1:1"})
    out, err = p.communicate(timeout=30)
    assert p.returncode not in (0, None)
    assert "refuse to start" in err and "sign-in provider" in err and "Traceback" not in err, (out, err)
