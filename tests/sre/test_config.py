"""SRE-05, SEC-03: settings are checked once, all problems are reported together, secrets stay in files."""
from pathlib import Path

import pytest

from nullshift import config
from nullshift.config import ConfigError, load, log_level, read_secret


@pytest.fixture
def sdir(tmp_path: Path) -> Path:
    d = tmp_path / "secrets"
    d.mkdir(mode=0o700)
    return d


def env(sdir: Path, **kw: str) -> dict[str, str]:
    return {"NS_SECRETS": str(sdir), **kw}


def test_defaults_are_safe(sdir: Path) -> None:
    s = load(env(sdir))
    assert (s.review_host, s.review_port, s.pg_port) == ("127.0.0.1", 8400, 54329)
    assert s.public_url == "http://127.0.0.1:8400" and not s.secure_cookies
    assert (s.max_body_bytes, s.session_ttl, s.log_level) == (65536, 900, "INFO")


def test_all_problems_are_listed_in_one_error(sdir: Path) -> None:
    with pytest.raises(ConfigError) as e:
        load(env(sdir, NS_REVIEW_PORT="x", NS_PG_PORT="0", NS_REVIEW_HOST="0.0.0.0", NS_LOG_LEVEL="loud",
                 NS_MAX_BODY_BYTES="1", NS_SESSION_TTL="99999", NS_REVIEW_DB="a-b"))
    text = str(e.value)
    for key in ("NS_REVIEW_PORT", "NS_PG_PORT", "every interface", "NS_LOG_LEVEL", "NS_MAX_BODY_BYTES",
                "NS_SESSION_TTL", "NS_REVIEW_DB"):
        assert key in text, key


@pytest.mark.parametrize("url, ok", [
    ("http://127.0.0.1:8400", True), ("http://localhost:8400", True), ("http://192.168.1.9:8500", True),
    ("http://example.org", False), ("http://8.8.8.8", False), ("http://0.0.0.0:80", False),
    ("https://review.example.org", True), ("ftp://x", False), ("https://x/path", False),
    ("https://x?q=1", False), ("not a url", False), ("", False),
])
def test_public_url_rules(sdir: Path, url: str, ok: bool) -> None:
    if ok:
        assert load(env(sdir, NS_PUBLIC_URL=url)).public_url == url.rstrip("/")
    else:
        with pytest.raises(ConfigError):
            load(env(sdir, NS_PUBLIC_URL=url))


def test_https_turns_on_secure_cookies(sdir: Path) -> None:
    assert load(env(sdir, NS_PUBLIC_URL="https://review.example.org/")).secure_cookies


def test_the_secret_directory_must_be_closed(tmp_path: Path) -> None:
    d = tmp_path / "open"
    d.mkdir(mode=0o755)
    with pytest.raises(ConfigError, match="mode 0700"):
        load({"NS_SECRETS": str(d)})
    with pytest.raises(ConfigError, match="not a directory"):
        load({"NS_SECRETS": str(tmp_path / "nope")})


def test_a_secret_file_must_be_0600_and_is_never_in_describe(sdir: Path) -> None:
    f = sdir / "ns_release"
    f.write_text("hunter2\n")
    f.chmod(0o640)
    with pytest.raises(ConfigError, match="0600"):
        read_secret(sdir, "ns_release")
    f.chmod(0o600)
    assert read_secret(sdir, "ns_release") == "hunter2"
    s = load(env(sdir))
    assert s.secret("ns_release") == "hunter2"
    assert "hunter2" not in repr(s.describe()) and "hunter2" not in repr(s)


def test_tls_files_go_together_exist_and_the_key_is_closed(sdir: Path, tmp_path: Path) -> None:
    cert, key = tmp_path / "c.pem", tmp_path / "k.pem"
    cert.write_text("x")
    key.write_text("y")
    key.chmod(0o644)
    with pytest.raises(ConfigError, match="go together"):
        load(env(sdir, NS_TLS_CERT=str(cert)))
    with pytest.raises(ConfigError, match="mode 0600"):
        load(env(sdir, NS_TLS_CERT=str(cert), NS_TLS_KEY=str(key)))
    key.chmod(0o600)
    assert load(env(sdir, NS_TLS_CERT=str(cert), NS_TLS_KEY=str(key))).tls_key == key
    with pytest.raises(ConfigError, match="not a file"):
        load(env(sdir, NS_TLS_CERT=str(tmp_path / "gone"), NS_TLS_KEY=str(key)))


def test_log_level_falls_back_so_the_error_message_can_be_printed() -> None:
    assert log_level({"NS_LOG_LEVEL": "debug"}) == "DEBUG"
    assert log_level({"NS_LOG_LEVEL": "LOUD"}) == "INFO" and log_level({}) == "INFO"


def test_root_is_refused(sdir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config.os, "geteuid", lambda: 0)
    with pytest.raises(ConfigError, match="root"):
        load(env(sdir))
    assert load(env(sdir), check_files=False).review_port == 8400  # unit use without files
