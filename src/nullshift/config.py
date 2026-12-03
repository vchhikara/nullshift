"""Settings from the environment, checked once at start (SRE-05, SEC-03).

Rules:
- Every value has a safe default or a clear error. All errors are reported together.
- A secret never comes from the environment. The environment names a directory. Each secret is a
  file in it with mode 0600, and the directory is closed to group and others.
- A listen address is loopback or one named address. `0.0.0.0` and `::` are refused.
- Nothing here is logged with its value. `describe()` shows only names and non-secret values.
"""
from __future__ import annotations

import ipaddress
import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]


LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


class ConfigError(Exception):
    """One or more settings are wrong. The text lists every problem."""


@dataclass(frozen=True)
class Settings:
    secrets_dir: Path
    pg_host: str
    pg_port: int
    db_name: str
    kc_url: str
    review_host: str
    review_port: int
    public_url: str          # the URL that browsers use. Sets redirect URIs and the Secure cookie flag.
    tls_cert: Path | None
    tls_key: Path | None
    log_level: str
    max_body_bytes: int
    session_ttl: int

    @property
    def secure_cookies(self) -> bool:
        return self.public_url.startswith("https://")

    def describe(self) -> dict[str, object]:
        """Safe to log: no secret value, only paths and plain settings."""
        return {k: (str(v) if isinstance(v, Path) else v) for k, v in self.__dict__.items()}

    def secret(self, name: str) -> str:
        return read_secret(self.secrets_dir, name)


def read_secret(d: Path, name: str) -> str:
    f = d / name
    st = f.stat()
    if st.st_mode & 0o077:
        raise ConfigError(f"secret file {f} must have mode 0600 (it has {stat.filemode(st.st_mode)})")
    return f.read_text().strip()


def _int(env: Mapping[str, str], key: str, default: int, lo: int, hi: int, errs: list[str]) -> int:
    raw = env.get(key, str(default))
    try:
        v = int(raw)
    except ValueError:
        errs.append(f"{key} must be a whole number (got {raw!r})")
        return default
    if not lo <= v <= hi:
        errs.append(f"{key} must be between {lo} and {hi} (got {v})")
    return v


def _host(env: Mapping[str, str], key: str, errs: list[str]) -> str:
    h = env.get(key, "127.0.0.1")
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        errs.append(f"{key} must be an IP address (got {h!r})")
        return "127.0.0.1"
    if ip.is_unspecified:
        errs.append(f"{key} must name one address. {h} would listen on every interface")
    return h


def load(env: Mapping[str, str] | None = None, *, check_files: bool = True) -> Settings:
    """Read and validate. Raise `ConfigError` listing every problem."""
    env = os.environ if env is None else env
    errs: list[str] = []
    if check_files and hasattr(os, "geteuid") and os.geteuid() == 0:
        errs.append("do not run as root")
    secrets = Path(env.get("NS_SECRETS", str(ROOT / "var" / "secrets")))
    if check_files:
        if not secrets.is_dir():
            errs.append(f"NS_SECRETS {secrets} is not a directory")
        elif secrets.stat().st_mode & 0o077:
            errs.append(f"NS_SECRETS {secrets} must be closed to group and others (mode 0700)")
    port = _int(env, "NS_REVIEW_PORT", 8400, 1, 65535, errs)
    host = _host(env, "NS_REVIEW_HOST", errs)
    public = env.get("NS_PUBLIC_URL", f"http://{host}:{port}").rstrip("/")
    u = urlparse(public)
    if u.scheme not in ("http", "https") or not u.hostname or u.path not in ("", "/") or u.query:
        errs.append(f"NS_PUBLIC_URL must look like https://host[:port] (got {public!r})")
    if u.scheme == "http" and u.hostname and not _plain_http_ok(u.hostname):
        errs.append("NS_PUBLIC_URL must use https unless it is loopback or a private address")
    kc = env.get("NS_KC_URL", "http://127.0.0.1:8180").rstrip("/")
    if urlparse(kc).scheme not in ("http", "https"):
        errs.append(f"NS_KC_URL must be an http or https URL (got {kc!r})")
    cert, key = env.get("NS_TLS_CERT"), env.get("NS_TLS_KEY")
    if bool(cert) != bool(key):
        errs.append("NS_TLS_CERT and NS_TLS_KEY go together")
    if check_files and cert and key:
        for k, p in (("NS_TLS_CERT", cert), ("NS_TLS_KEY", key)):
            if not Path(p).is_file():
                errs.append(f"{k} {p} is not a file")
        if Path(key).is_file() and Path(key).stat().st_mode & 0o077:
            errs.append(f"NS_TLS_KEY {key} must have mode 0600")
    level = env.get("NS_LOG_LEVEL", "INFO").upper()
    if level not in LEVELS:
        errs.append(f"NS_LOG_LEVEL must be DEBUG, INFO, WARNING or ERROR (got {level!r})")
    s = Settings(
        secrets_dir=secrets, pg_host=env.get("NS_PG_HOST", "127.0.0.1"),
        pg_port=_int(env, "NS_PG_PORT", 54329, 1, 65535, errs),
        db_name=env.get("NS_REVIEW_DB", "nullshift_dev"), kc_url=kc, review_host=host,
        review_port=port, public_url=public, tls_cert=Path(cert) if cert else None,
        tls_key=Path(key) if key else None, log_level=level,
        max_body_bytes=_int(env, "NS_MAX_BODY_BYTES", 65536, 1024, 16 * 1024 * 1024, errs),
        session_ttl=_int(env, "NS_SESSION_TTL", 900, 60, 3600, errs))
    if not s.db_name.replace("_", "").isalnum():
        errs.append(f"NS_REVIEW_DB must use letters, digits and underscore only (got {s.db_name!r})")
    if errs:
        raise ConfigError("; ".join(errs))
    return s


def log_level(env: Mapping[str, str]) -> str:
    """The level to start logging with. A bad value gives INFO here. `load` reports it as an error."""
    v = env.get("NS_LOG_LEVEL", "INFO").upper()
    return v if v in LEVELS else "INFO"


def _plain_http_ok(h: str) -> bool:
    if h == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return False
    return ip.is_loopback or (ip.is_private and not ip.is_unspecified)
