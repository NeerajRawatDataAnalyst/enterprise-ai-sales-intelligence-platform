"""The agent loop. Claude chooses tools; this code decides what it may call and checks what it says.

The Messages API is used with a hand-written loop, rather than a hosted agent service, because every tool call must run
inside this platform under the signed-in user's permissions, be logged, and be available for the grounding check.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import anthropic
import anyio

from agents.definitions import AgentDefinition
from agents.gateway import ToolGateway, ToolResult, ToolSession
from agents.grounding import Grounding, check
from core.config import Settings
from core.periods import Period
from core.rbac import Principal

log = logging.getLogger("agents")
MAX_TOKENS = 16_000
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AgentError(RuntimeError):
    """Message is safe to show to the user."""


@dataclass
class ToolCall:
    tool: str
    args: dict[str, Any]
    ms: int
    is_error: bool
    data: dict[str, Any]


@dataclass
class AgentAnswer:
    text: str
    mode: str  # claude | offline
    calls: list[ToolCall] = field(default_factory=list)
    grounding: Grounding = field(default_factory=Grounding)
    usage: dict[str, int] = field(default_factory=dict)
    model: str = ""


class Recorder:
    """Runs tool calls and keeps them as evidence."""

    def __init__(self, session: ToolSession) -> None:
        self.session, self.calls = session, []

    async def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        t0 = time.perf_counter()
        res = await self.session.call(name, args)
        self.calls.append(ToolCall(name, args, round((time.perf_counter() - t0) * 1000), res.is_error, res.data))
        return res

    @property
    def evidence(self) -> list[Any]:
        return [c.data for c in self.calls if not c.is_error]


def context(bounds: Period, principal: Principal) -> str:
    scope = "all markets" if principal.markets is None else "only " + ", ".join(principal.markets)
    return f"<context>Sales data runs from {bounds.start} to {bounds.end}. This user may see {scope}.</context>"


class ClaudeRunner:
    def __init__(self, settings: Settings, client: anthropic.AsyncAnthropic | None = None) -> None:
        self.settings = settings
        key = settings.anthropic_api_key.get_secret_value()
        self.client = client or (anthropic.AsyncAnthropic(api_key=key, timeout=120) if key else anthropic.AsyncAnthropic(timeout=120))

    async def _create(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], usage: dict[str, int]) -> Any:
        extra: dict[str, Any] = {"tools": tools} if tools else {}
        try:
            r = await self.client.beta.messages.create(
                model=self.settings.anthropic_model, max_tokens=MAX_TOKENS, system=system, messages=messages, output_config={"effort": "medium"},  # type: ignore[arg-type]
                cache_control={"type": "ephemeral"}, betas=[FALLBACK_BETA], fallbacks="default", **extra)
        except anthropic.AuthenticationError as exc:
            log.error("Claude credentials rejected")
            raise AgentError("The AI service is not configured correctly. Ask an administrator to check the API key.") from exc
        except anthropic.RateLimitError as exc:
            raise AgentError("The AI service is busy. Try again in a minute.") from exc
        except anthropic.APIStatusError as exc:
            log.error("Claude API error", extra={"fields": {"status": exc.status_code, "anthropic_request_id": exc.request_id}})
            raise AgentError("The AI service returned an error. Try again shortly.") from exc
        except anthropic.APIConnectionError as exc:
            raise AgentError("The AI service could not be reached.") from exc
        for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            usage[k] = usage.get(k, 0) + (getattr(r.usage, k, 0) or 0)
        if r.stop_reason == "refusal":
            raise AgentError("The AI service declined this request. Try rephrasing it as a question about sales data.")
        if r.stop_reason == "max_tokens":
            raise AgentError("The answer was too long to finish. Ask a narrower question.")
        return r

    async def converse(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], recorder: Recorder | None, usage: dict[str, int]) -> tuple[str, str]:
        """Loop until Claude answers in text. Appends every turn to messages."""
        for _ in range(self.settings.ai_max_turns):
            r = await self._create(system, messages, tools, usage)
            messages.append({"role": "assistant", "content": r.content})
            if r.stop_reason == "pause_turn":
                continue
            uses = [b for b in r.content if b.type == "tool_use"]
            if not uses or recorder is None:
                text = "\n\n".join(b.text for b in r.content if b.type == "text").strip()
                if not text:
                    raise AgentError("The AI service returned an empty answer. Try again.")
                return text, r.model
            results: dict[str, ToolResult] = {}

            async def one(block: Any, results: dict[str, ToolResult] = results) -> None:
                results[block.id] = await recorder.call(block.name, dict(block.input))

            async with anyio.create_task_group() as tg:
                for block in uses:
                    tg.start_soon(one, block)
            messages.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": b.id, "content": results[b.id].text, "is_error": results[b.id].is_error} for b in uses]})
        raise AgentError("The question needed too many steps. Ask something narrower.")

    async def grounded(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], recorder: Recorder | None, evidence: list[Any], question: str,
                       usage: dict[str, int]) -> tuple[str, str, Grounding]:
        """Get an answer, and give Claude one chance to correct figures that the evidence does not contain."""
        def verdict(text: str) -> Grounding:
            return check(text, evidence + (recorder.evidence if recorder else []), question)

        text, model = await self.converse(system, messages, tools, recorder, usage)
        g = verdict(text)
        if not g.ok:
            log.warning("ungrounded figures, asking for a correction", extra={"fields": {"figures": g.unsupported}})
            messages.append({"role": "user", "content": "These figures in your answer do not match any tool result: " + ", ".join(g.unsupported) +
                             ". Rewrite the full answer using only figures the tools returned, and leave out anything you cannot support. Do not mention this correction."})
            text, model = await self.converse(system, messages, tools, recorder, usage)
            g = verdict(text)
        return text, model, g


class AgentService:
    def __init__(self, settings: Settings, gateway: ToolGateway, claude: ClaudeRunner | None = None) -> None:
        self.settings, self.gateway = settings, gateway
        self.claude = claude or (ClaudeRunner(settings) if settings.use_claude else None)

    @property
    def mode(self) -> str:
        return "claude" if self.claude else "offline"

    async def ask(self, agent: AgentDefinition, principal: Principal, question: str, history: list[dict[str, str]] | None = None) -> AgentAnswer:
        principal.require(agent.permission)
        bounds = self.gateway.repo.bounds()
        async with self.gateway.session(principal, agent.tools) as session:
            rec = Recorder(session)
            if self.claude is None:
                from agents.offline import answer

                text = await answer(agent.key, question, rec, bounds)
                return AgentAnswer(text, "offline", rec.calls, check(text, rec.evidence, question))
            usage: dict[str, int] = {}
            messages: list[dict[str, Any]] = [{"role": m["role"], "content": m["content"]} for m in history or []]
            messages.append({"role": "user", "content": f"{context(bounds, principal)}\n\n{question}"})
            text, model, g = await self.claude.grounded(agent.system, messages, await session.definitions(), rec, [], question, usage)
            return AgentAnswer(text, "claude", rec.calls, g, usage, model)
