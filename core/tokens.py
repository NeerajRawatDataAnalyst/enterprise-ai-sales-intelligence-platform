"""Short-lived signed token that carries the signed-in user's identity from the API to the MCP server."""
from __future__ import annotations

import time

import jwt

from core.config import Settings
from core.rbac import Principal, Role

ISSUER = "sales-intelligence-api"


def mint(p: Principal, s: Settings) -> str:
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": s.mcp_audience, "sub": p.email, "role": str(p.role), "iat": now, "exp": now + s.mcp_token_ttl_seconds,
              "markets": list(p.markets) if p.markets is not None else None}
    return jwt.encode(claims, s.mcp_token_secret.get_secret_value(), algorithm="HS256")


def verify(token: str, s: Settings) -> tuple[Principal, int]:
    """Raises jwt.PyJWTError or ValueError when the token is not acceptable."""
    c = jwt.decode(token, s.mcp_token_secret.get_secret_value(), algorithms=["HS256"], audience=s.mcp_audience, issuer=ISSUER,
                   options={"require": ["exp", "iat", "sub", "aud", "iss"]})
    if "markets" not in c or "role" not in c:
        raise ValueError("token lacks role or market scope")  # never default a missing scope to 'all'
    return Principal(c["sub"], Role(c["role"]), markets=None if c["markets"] is None else tuple(c["markets"])), c["exp"]
