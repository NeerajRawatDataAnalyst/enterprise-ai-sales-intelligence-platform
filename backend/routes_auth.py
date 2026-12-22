from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr

from backend.auth import OAUTH_MAX_AGE, SignInError
from backend.state import St, State, User
from core.users import DEMO_USERS

router = APIRouter(prefix="/api", tags=["auth"])


def _set(st: State, res: Response, name: str, value: str, max_age: int) -> None:
    res.set_cookie(name, value, max_age=max_age, httponly=True, secure=st.settings.deployed, samesite="lax", path="/")


@router.get("/auth/config")
def config(st: St) -> dict:
    dev = st.settings.auth_mode == "dev"
    return {"mode": st.settings.auth_mode, "demo_users": [{"email": e, "name": n, "role": r} for e, n, r, _ in DEMO_USERS] if dev else []}


@router.get("/auth/login")
def login(st: St) -> RedirectResponse:
    if st.settings.auth_mode != "google":
        raise HTTPException(404, "Google sign-in is not enabled.")
    url, tx = st.auth.begin()
    res = RedirectResponse(url, 302)
    _set(st, res, st.auth.oauth_cookie, tx, OAUTH_MAX_AGE)
    return res


@router.get("/auth/callback")
def callback(request: Request, st: St, code: str = "", state: str = "", error: str = "") -> RedirectResponse:
    if st.settings.auth_mode != "google":
        raise HTTPException(404, "Google sign-in is not enabled.")
    base = st.settings.app_base_url.rstrip("/")
    try:
        if error or not code:
            raise SignInError("cancelled", error[:100])
        user = st.auth.complete(code, state, request.cookies.get(st.auth.oauth_cookie))
    except SignInError as exc:
        st.audit.write("anonymous", "auth.sign_in", outcome="denied", reason=str(exc))
        res = RedirectResponse(f"{base}/login?error={exc.code}", 303)
    else:
        st.audit.write(user["email"], "auth.sign_in", method="google")
        res = RedirectResponse(base + "/", 303)
        _set(st, res, st.auth.session_cookie, st.auth.issue(user), st.settings.session_max_age_seconds)
    res.delete_cookie(st.auth.oauth_cookie, path="/", secure=st.settings.deployed, httponly=True, samesite="lax")
    return res


class DevLogin(BaseModel):
    email: EmailStr


@router.post("/auth/dev-login")
def dev_login(body: DevLogin, st: St, response: Response) -> dict:
    """Local development only. check_api_auth() refuses to start a deployed service in dev mode."""
    if st.settings.auth_mode != "dev" or st.settings.deployed:
        raise HTTPException(404, "Not found")
    user = st.users.get(body.email)
    if not user or not user["active"]:
        raise HTTPException(403, "This user is not registered.")
    st.audit.write(user["email"], "auth.sign_in", method="dev")
    _set(st, response, st.auth.session_cookie, st.auth.issue(user), st.settings.session_max_age_seconds)
    return {"ok": True}


@router.post("/auth/logout")
def logout(user: User, st: St, response: Response) -> dict:
    """Ends the session on every device, so a copied cookie stops working too."""
    st.users.end_sessions(user.email)
    st.audit.write(user, "auth.sign_out")
    response.delete_cookie(st.auth.session_cookie, path="/", secure=st.settings.deployed, httponly=True, samesite="lax")
    return {"ok": True}


@router.get("/me")
def me(user: User, st: St) -> dict:
    return {"email": user.email, "name": user.name, "role": user.role, "markets": user.markets, "permissions": sorted(user.permissions), "ai_mode": st.agents.mode}
