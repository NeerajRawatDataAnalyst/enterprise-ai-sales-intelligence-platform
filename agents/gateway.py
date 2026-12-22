"""How agents reach tools: an MCP client, in-process for local use or over HTTP in the cloud."""
from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import anyio
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import TextContent

from core.audit import Audit
from core.config import Settings
from core.rbac import Principal
from core.repository import AnalyticsRepository
from core.tokens import mint
from mcp_server.tools import TOOL_PERMISSIONS, build_server


@dataclass
class ToolResult:
    data: dict[str, Any]
    is_error: bool = False

    @property
    def text(self) -> str:
        return json.dumps(self.data, default=str, separators=(",", ":"))


class ToolSession:
    """One user's connection. Offers only the tools the agent lists and the user's role permits."""

    def __init__(self, client: Client, principal: Principal, allowed: tuple[str, ...]) -> None:
        self._client = client
        self.names = [n for n in allowed if principal.can(TOOL_PERMISSIONS[n])]

    async def definitions(self) -> list[dict[str, Any]]:
        tools = {t.name: t for t in (await self._client.list_tools()).tools}
        return [{"name": n, "description": tools[n].description or "", "input_schema": tools[n].input_schema} for n in self.names]

    async def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        if name not in self.names:
            return ToolResult({"error": f"tool '{name}' is not available"}, True)
        res = await self._client.call_tool(name, args)
        text = "".join(c.text for c in res.content if isinstance(c, TextContent))
        if res.is_error:
            return ToolResult({"error": text or "tool failed"}, True)
        return ToolResult(res.structured_content if res.structured_content is not None else json.loads(text))


def _identity_token(audience: str) -> str:
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    return id_token.fetch_id_token(Request(), audience)


class ToolGateway:
    def __init__(self, settings: Settings, repo: AnalyticsRepository, audit: Audit) -> None:
        self.settings, self.repo, self.audit = settings, repo, audit

    @asynccontextmanager
    async def session(self, principal: Principal, allowed: tuple[str, ...]) -> AsyncIterator[ToolSession]:
        """The MCP client runs in a task group, which wraps any error raised inside it. Unwrap it so callers see the original."""
        try:
            async with self._connect(principal) as client:
                yield ToolSession(client, principal, allowed)
        except BaseExceptionGroup as group:
            error: BaseException = group
            while isinstance(error, BaseExceptionGroup) and len(error.exceptions) == 1:
                error = error.exceptions[0]
            raise error from None

    @asynccontextmanager
    async def _connect(self, principal: Principal) -> AsyncIterator[Client]:
        if not self.settings.mcp_url:
            async with Client(build_server(self.repo, self.audit, lambda: principal)) as client:
                yield client
            return
        headers = {"Authorization": f"Bearer {mint(principal, self.settings)}"}
        if self.settings.mcp_use_iam:  # Cloud Run reads this header and leaves Authorization for the application
            audience = self.settings.mcp_url.rsplit("/mcp", 1)[0]
            headers["X-Serverless-Authorization"] = "Bearer " + await anyio.to_thread.run_sync(_identity_token, audience)
        async with httpx2.AsyncClient(headers=headers, timeout=60) as http, Client(streamable_http_client(self.settings.mcp_url, http_client=http)) as client:
            yield client
