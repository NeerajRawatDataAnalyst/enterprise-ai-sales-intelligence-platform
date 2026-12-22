"""MCP over Streamable HTTP, for deployment as its own Cloud Run service.

    python -m mcp_server.server

Two checks guard it in the cloud: Cloud Run IAM (only the API's service account may invoke the service) and
the user token below, which says on whose behalf the call is made.
"""
from __future__ import annotations

import logging
import os

import jwt
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import AnyHttpUrl
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse

from core.audit import Audit
from core.config import Settings, get_settings
from core.engine import Engine, make_engine
from core.logs import configure
from core.rbac import Forbidden, Principal
from core.repository import AnalyticsRepository
from core.tokens import verify
from mcp_server.tools import build_server

log = logging.getLogger("mcp")


class UserTokenVerifier:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            who, exp = verify(token, self.settings)
        except (jwt.PyJWTError, ValueError, KeyError) as exc:
            log.warning("token rejected", extra={"fields": {"reason": type(exc).__name__}})
            return None
        return AccessToken(token=token, client_id="sales-intelligence-api", scopes=[], expires_at=exp, subject=who.email)


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> Starlette:
    s = settings or get_settings()
    s.check_mcp_auth()
    engine = engine or make_engine(s)

    def caller() -> Principal:
        token = get_access_token()
        if token is None:
            raise Forbidden("no authenticated user")
        return verify(token.token, s)[0]

    url = AnyHttpUrl(s.mcp_public_url)
    server = build_server(AnalyticsRepository(engine), Audit(engine), caller, token_verifier=UserTokenVerifier(s),
                          auth=AuthSettings(issuer_url=url, resource_server_url=url, validate_token_resource=False))  # verify() checks the audience

    @server.custom_route("/health", methods=["GET"])
    async def health(_: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    # Host checks defend browsers against DNS rebinding on localhost. Behind Cloud Run the platform validates the host.
    return server.streamable_http_app(stateless_http=True, json_response=True,
                                      transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False) if s.deployed else None)


def main() -> None:
    import uvicorn

    s = get_settings()
    configure(s.log_level)
    uvicorn.run(create_app(s), host="0.0.0.0" if s.deployed else "127.0.0.1", port=int(os.environ.get("PORT", "8081")), log_config=None)  # nosec B104


if __name__ == "__main__":
    main()
