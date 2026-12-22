from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from agents.registry import AGENTS
from agents.reporting_agent import report
from backend.state import St, State, User, allow
from core.periods import Period
from core.rbac import Perm, Principal
from mcp_server.tools import TOOL_PERMISSIONS

router = APIRouter(prefix="/api", tags=["ai"])


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(min_length=1, max_length=8000)]


class Ask(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=2000)]
    # Kept by the browser. Editing it only changes what a user tells the model about their own chat; data access is decided per tool call.
    history: list[Turn] = Field(default_factory=list, max_length=12)


def _throttle(st: State, user: Principal) -> None:
    if not st.limiter.allow(user.email):
        raise HTTPException(429, "Too many AI requests. Wait a minute and try again.")


@router.get("/agents")
def list_agents(user: User, st: St) -> dict:
    return {"mode": st.agents.mode, "agents": [{"key": a.key, "title": a.title, "description": a.description, "examples": a.examples,
                                                      "tools": [t for t in a.tools if user.can(TOOL_PERMISSIONS[t])]} for a in AGENTS.values() if user.can(a.permission)]}


@router.post("/agents/{key}/ask")
async def ask(key: str, body: Ask, user: User, st: St) -> dict:
    agent = AGENTS.get(key)
    if agent is None:
        raise HTTPException(404, "Unknown agent.")
    user.require(agent.permission)
    _throttle(st, user)
    history = [t.model_dump() for t in body.history]
    while history and history[0]["role"] != "user":
        history.pop(0)
    a = await st.agents.ask(agent, user, body.question, history)
    await run_in_threadpool(lambda: st.audit.write(user, "ai.ask", key, mode=a.mode, question=body.question[:500], tools=[c.tool for c in a.calls], ungrounded=a.grounding.unsupported, usage=a.usage))
    return {"text": a.text, "mode": a.mode, "model": a.model, "grounding": {**asdict(a.grounding), "ok": a.grounding.ok}, "calls": [asdict(c) for c in a.calls]}


class ReportRequest(BaseModel):
    week_ending: date | None = None


@router.post("/reports", status_code=201)
async def create_report(body: ReportRequest, st: St, user: Principal = allow(Perm.AI_REPORTING)) -> dict:
    _throttle(st, user)
    week = Period(body.week_ending - timedelta(days=6), body.week_ending) if body.week_ending else None
    try:
        r = await report.generate(st.agents, user, week)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    await run_in_threadpool(st.reports.save, r, user)
    await run_in_threadpool(lambda: st.audit.write(user, "report.create", r.title, mode=r.mode, ungrounded=r.grounding.unsupported))
    return {"report_id": r.report_id, "title": r.title, "mode": r.mode, "markdown": r.markdown, "grounded": r.grounding.ok}


@router.get("/reports")
def list_reports(st: St, user: Principal = allow(Perm.AI_REPORTING)) -> list[dict]:
    return st.reports.list(user)


@router.get("/reports/{report_id}")
def get_report(report_id: str, st: St, user: Principal = allow(Perm.AI_REPORTING)) -> dict:
    r = st.reports.get(report_id, user)
    return {"report_id": r["report_id"], "title": r["title"], "mode": r["mode"], "markdown": r["body_markdown"]}


@router.get("/reports/{report_id}/download")
def download(report_id: str, st: St, format: Literal["md", "html", "xlsx"] = "html", user: Principal = allow(Perm.AI_REPORTING)) -> Response:
    r = st.reports.get(report_id, user)
    body, mime = {"md": lambda: (r["body_markdown"].encode(), "text/markdown; charset=utf-8"), "html": lambda: (report.to_html(r["title"], r["body_markdown"]).encode(), "text/html; charset=utf-8"),
                  "xlsx": lambda: (report.to_xlsx(json.loads(r["facts_json"])), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}[format]()
    st.audit.write(user, "report.download", r["title"], format=format)
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="weekly-sales-{r["period_end"]}.{format}"'})
