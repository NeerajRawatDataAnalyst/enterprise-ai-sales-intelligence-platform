from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field

from backend.state import St, allow
from core.rbac import PERMISSIONS, Perm, Principal, Role

router = APIRouter(prefix="/api/admin", tags=["admin"])


class UserIn(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=120)
    role: Role
    markets: list[str] | None = Field(None, description="None means every market")
    active: bool = True


@router.get("/users")
def users(st: St, user: Principal = allow(Perm.ADMIN)) -> list[dict]:
    return [{k: v for k, v in u.items() if k != "session_version"} for u in st.users.list()]


@router.put("/users")
def save_user(body: UserIn, st: St, user: Principal = allow(Perm.ADMIN)) -> dict:
    email = body.email.lower()
    if email == user.email and (body.role != Role.ADMIN or not body.active):
        raise HTTPException(409, "You cannot remove your own administrator access.")
    if st.settings.domains and email.split("@")[1] not in st.settings.domains:
        raise HTTPException(422, "This address is outside the allowed Workspace domains.")
    if body.markets is not None:
        known = {m["market_id"] for m in st.repo.reference(user)["markets"]}
        if not body.markets or set(body.markets) - known:
            raise HTTPException(422, "Choose at least one valid market, or all markets.")
    st.users.save(email, body.display_name, body.role, "*" if body.markets is None else ",".join(sorted(set(body.markets))), body.active, user.email)
    st.audit.write(user, "admin.user_saved", email, role=body.role, markets=body.markets, active=body.active)
    return {"ok": True}


@router.get("/roles")
def roles(user: Principal = allow(Perm.ADMIN)) -> dict:
    return {"permissions": list(Perm), "roles": {r: sorted(p) for r, p in PERMISSIONS.items()}}


@router.get("/audit")
def audit(st: St, user: Principal = allow(Perm.ADMIN)) -> list[dict]:
    return st.audit.recent()


@router.get("/system")
def system(st: St, user: Principal = allow(Perm.ADMIN)) -> dict:
    s = st.settings
    return {"environment": s.environment, "warehouse": st.engine.name, "auth_mode": s.auth_mode, "ai_mode": st.agents.mode, "ai_model": s.anthropic_model if st.agents.claude else None,
            "mcp": "remote service" if s.mcp_url else "in process", "landing": "Cloud Storage" if s.landing_bucket else "local folder", "session_hours": s.session_max_age_seconds / 3600}
