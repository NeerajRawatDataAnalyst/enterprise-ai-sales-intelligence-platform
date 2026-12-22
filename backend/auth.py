"""Google Workspace sign-in (authorization code flow with PKCE) and signed session cookies."""
from __future__ import annotations

import base64
import hashlib
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from itsdangerous import BadSignature, URLSafeTimedSerializer

from core.config import Settings
from core.rbac import Principal
from core.users import UserStore, to_principal

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # nosec B105
OAUTH_MAX_AGE = 600


def same(a: str, b: str) -> bool:
    """Constant-time comparison. Encoded first, because compare_digest raises on non-ASCII text, which a caller controls."""
    return secrets.compare_digest(a.encode(), b.encode())


class SignInError(Exception):
    """code is shown to the browser; detail only goes to the audit trail."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code = code


class Auth:
    def __init__(self, settings: Settings, users: UserStore) -> None:
        self.s, self.users = settings, users
        secret = settings.session_secret.get_secret_value()
        self._sessions = URLSafeTimedSerializer(secret, salt="session")
        self._oauth = URLSafeTimedSerializer(secret, salt="oauth-transaction")
        prefix = "__Host-" if settings.deployed else ""  # browsers enforce Secure, Path=/ and no Domain for this prefix
        self.session_cookie, self.oauth_cookie = f"{prefix}sip_session", f"{prefix}sip_oauth"
        self.redirect_uri = f"{settings.app_base_url.rstrip('/')}/api/auth/callback"

    # ---- sessions -------------------------------------------------------------------------
    def issue(self, user: dict[str, Any]) -> str:
        return self._sessions.dumps({"email": user["email"], "v": user["session_version"]})

    def principal(self, cookie: str | None) -> Principal | None:
        """Role, scope and active flag are read from the store on each request, so changes apply at once."""
        if not cookie:
            return None
        try:
            data = self._sessions.loads(cookie, max_age=self.s.session_max_age_seconds)
        except BadSignature:
            return None
        user = self.users.get(data["email"])
        if not user or not user["active"] or user["session_version"] != data["v"]:
            return None
        return to_principal(user)

    # ---- Google OAuth ---------------------------------------------------------------------
    def begin(self) -> tuple[str, str]:
        """Returns the Google URL and the signed transaction cookie."""
        state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        params = {"client_id": self.s.google_client_id, "redirect_uri": self.redirect_uri, "response_type": "code", "scope": "openid email profile",
                  "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account"}
        if len(self.s.domains) == 1:
            params["hd"] = next(iter(self.s.domains))  # a hint for the account chooser; enforced in verify()
        return f"{AUTHORIZE_URL}?{urlencode(params)}", self._oauth.dumps({"state": state, "nonce": nonce, "verifier": verifier})

    def complete(self, code: str, state: str, cookie: str | None) -> dict[str, Any]:
        try:
            tx = self._oauth.loads(cookie or "", max_age=OAUTH_MAX_AGE)
        except BadSignature as exc:
            raise SignInError("expired", "missing or expired transaction") from exc
        if not same(tx["state"], state):
            raise SignInError("invalid", "state mismatch")
        try:
            r = httpx.post(TOKEN_URL, timeout=10, data={"code": code, "client_id": self.s.google_client_id, "client_secret": self.s.google_client_secret.get_secret_value(),
                                                        "redirect_uri": self.redirect_uri, "grant_type": "authorization_code", "code_verifier": tx["verifier"]})
            r.raise_for_status()
            token = r.json()["id_token"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise SignInError("google_unavailable", f"token exchange failed: {type(exc).__name__}") from exc
        return self.admit(self.verify(token, tx["nonce"]))

    def verify(self, token: str, nonce: str) -> dict[str, Any]:
        """Signature, audience, issuer and expiry are checked by google-auth; the rest here."""
        try:
            claims = id_token.verify_oauth2_token(token, google_requests.Request(), self.s.google_client_id, clock_skew_in_seconds=10)
        except Exception as exc:
            raise SignInError("invalid", f"ID token rejected: {type(exc).__name__}") from exc
        if not same(str(claims.get("nonce", "")), nonce):
            raise SignInError("invalid", "nonce mismatch")
        # hd is set by Google for Workspace accounts. The email suffix alone is not proof of membership.
        if str(claims.get("hd", "")).lower() not in self.s.domains or not claims.get("email_verified"):
            raise SignInError("domain", "account is outside the allowed Workspace domains")
        return claims

    def admit(self, claims: dict[str, Any]) -> dict[str, Any]:
        """Only registered, active users get in. Listed bootstrap administrators are registered on first sign-in."""
        from core.rbac import Role

        email = claims["email"].lower()
        user = self.users.get(email)
        if user is None and email in self.s.bootstrap_admins:
            user = self.users.save(email, claims.get("name", email), Role.ADMIN, "*", True, "bootstrap")
        if user is None or not user["active"]:
            raise SignInError("not_registered", f"{email} is not an active user")
        return user


class RateLimiter:
    """Per-user sliding window. Counts are per instance; see docs/security.md."""

    def __init__(self, per_minute: int) -> None:
        self.limit, self._hits = per_minute, {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        recent = [t for t in self._hits.get(key, []) if now - t < 60]
        ok = len(recent) < self.limit
        self._hits[key] = [*recent, now] if ok else recent
        return ok
