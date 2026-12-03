"""Browser sign-in for the review app: OIDC authorization code flow with PKCE (SEC-02, T13).

The access token from the provider goes through `TokenVerifier`. The `Principal` it yields is the
only source of tenant, domains and roles. The browser holds a signed, opaque session id. The
session table lives in this process, so a restart ends every session. A new id is made at every
login: a cookie that was planted before login is never accepted (session fixation).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
import jwt

from nullshift.auth.tokens import Principal, TokenVerifier, Unauthenticated

SESSION_COOKIE, LOGIN_COOKIE = "ns_session", "ns_login"
SESSION_TTL = 900  # seconds, the cap. The token expiry can shorten it.
LOGIN_TTL = 300


@dataclass(frozen=True)
class Session:
    principal: Principal
    csrf: str
    expires: float


@dataclass(frozen=True)
class OidcConfig:
    authorize_url: str
    token_url: str
    logout_url: str
    client_id: str
    redirect_uri: str  # exact, registered at the provider
    after_logout_uri: str
    exchange: Callable[[str, str], str] | None = None  # (code, verifier) -> access token

    def fetch_token(self, code: str, verifier: str) -> str:
        if self.exchange:
            return self.exchange(code, verifier)
        r = httpx.post(self.token_url, timeout=10, data={
            "grant_type": "authorization_code", "code": code, "client_id": self.client_id,
            "redirect_uri": self.redirect_uri, "code_verifier": verifier})
        r.raise_for_status()
        return str(r.json()["access_token"])


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    return verifier, challenge.decode()


class Sessions:
    def __init__(self, key: bytes, verifier: TokenVerifier, cfg: OidcConfig,
                 clock: Callable[[], float] = time.time, ttl: int = SESSION_TTL) -> None:
        self.key, self.verifier, self.cfg, self.clock, self.ttl = key, verifier, cfg, clock, ttl
        self._rows: dict[str, Session] = {}
        self._lock = threading.Lock()

    def _mac(self, raw: str) -> str:
        return hmac.new(self.key, raw.encode(), hashlib.sha256).hexdigest()

    def seal(self, raw: str) -> str:
        return f"{raw}.{self._mac(raw)}"

    def unseal(self, value: str | None) -> str | None:
        raw, _, sig = (value or "").rpartition(".")
        return raw if raw and hmac.compare_digest(sig, self._mac(raw)) else None

    def begin(self) -> tuple[str, str]:
        """Return the provider URL and the signed login cookie (state, verifier, time)."""
        state, (verifier, challenge) = secrets.token_urlsafe(24), pkce_pair()
        url = self.cfg.authorize_url + "?" + urlencode({
            "response_type": "code", "client_id": self.cfg.client_id, "scope": "openid",
            "redirect_uri": self.cfg.redirect_uri, "state": state,
            "code_challenge": challenge, "code_challenge_method": "S256"})
        return url, self.seal(f"{state}|{verifier}|{int(self.clock())}")

    def finish(self, login_cookie: str | None, state: str, code: str) -> tuple[str, Session]:
        """Check state, trade the code, verify the token, open a session. Raises ValueError."""
        raw = self.unseal(login_cookie)
        if raw is None:
            raise ValueError("login cookie missing or forged")
        s, verifier, at = raw.split("|")
        if not hmac.compare_digest(s, state) or self.clock() - int(at) > LOGIN_TTL:
            raise ValueError("state does not match or login took too long")
        try:
            tok = self.cfg.fetch_token(code, verifier)
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise ValueError("the provider refused the code") from e
        try:
            p = self.verifier.verify(tok)
        except Unauthenticated as e:
            raise ValueError(f"token refused: {e}") from e
        exp = int(self._exp(tok))
        sid = secrets.token_urlsafe(32)  # always new: fixation cannot carry over
        sess = Session(p, secrets.token_urlsafe(32), min(self.clock() + self.ttl, exp))
        with self._lock:
            self._rows[sid] = sess
        return self.seal(sid), sess

    @staticmethod
    def _exp(tok: str) -> float:
        return float(jwt.decode(tok, options={"verify_signature": False})["exp"])

    def get(self, cookie: str | None) -> Session | None:
        sid = self.unseal(cookie)
        with self._lock:
            s = self._rows.get(sid) if sid else None
            if s and s.expires <= self.clock():
                del self._rows[sid or ""]
                return None
        return s

    def drop(self, cookie: str | None) -> None:
        sid = self.unseal(cookie)
        with self._lock:
            self._rows.pop(sid or "", None)
