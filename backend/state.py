"""Objects shared by the request handlers, built once per application."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request

from agents.gateway import ToolGateway
from agents.reporting_agent.report import ReportStore
from agents.runtime import AgentService, ClaudeRunner
from backend.auth import Auth, RateLimiter
from backend.trigger import CloudRunJobTrigger, LocalTrigger, make_trigger
from core.audit import Audit
from core.config import Settings
from core.engine import Engine
from core.periods import Period
from core.rbac import Perm, Principal
from core.repository import AnalyticsRepository, Filters, default_filters
from core.users import UserStore
from pipelines.ingestion.landing import Landing, make_landing


@dataclass
class State:
    settings: Settings
    engine: Engine
    repo: AnalyticsRepository
    audit: Audit
    users: UserStore
    auth: Auth
    agents: AgentService
    reports: ReportStore
    landing: Landing
    trigger: LocalTrigger | CloudRunJobTrigger
    limiter: RateLimiter


def build_state(s: Settings, engine: Engine, claude: ClaudeRunner | None = None) -> State:
    repo, audit, users, landing = AnalyticsRepository(engine), Audit(engine), UserStore(engine), make_landing(s)
    return State(s, engine, repo, audit, users, Auth(s, users), AgentService(s, ToolGateway(s, repo, audit), claude), ReportStore(engine), landing,
                 make_trigger(s, engine, landing, repo.refresh), RateLimiter(s.ai_requests_per_minute))


def get_state(request: Request) -> State:
    return request.app.state.app


St = Annotated[State, Depends(get_state)]


def current_user(request: Request, st: St) -> Principal:
    who = st.auth.principal(request.cookies.get(st.auth.session_cookie))
    if who is None:
        raise HTTPException(401, "Sign in to continue.")
    return who


User = Annotated[Principal, Depends(current_user)]


def allow(perm: Perm):
    """Route-level check. The data layer repeats it, so forgetting one does not open the data."""
    def check(request: Request, user: User, st: St) -> Principal:
        if not user.can(perm):
            st.audit.write(user, "access.denied", request.url.path, "denied", permission=str(perm))
            raise HTTPException(403, "Your role does not include this area.")
        return user
    return Depends(check)


def filters(st: St, start: str | None = None, end: str | None = None, compare: Annotated[str, Query(pattern="^(yoy|prior)$")] = "yoy",
            market: Annotated[list[str] | None, Query(max_length=20)] = None, category: Annotated[str, Query(max_length=40)] = "") -> Filters:
    from datetime import date

    try:
        base = default_filters(st.repo.bounds())
        period = Period(date.fromisoformat(start) if start else base.period.start, date.fromisoformat(end) if end else base.period.end)
    except ValueError as exc:
        raise HTTPException(422, f"Invalid period: {exc}") from exc
    return Filters(period, compare, tuple(market or ()), category)  # type: ignore[arg-type]


F = Annotated[Filters, Depends(filters)]
