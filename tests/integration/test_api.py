import io
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import openpyxl
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient

from backend.main import create_app
from core.config import Settings
from core.engine import DuckDBEngine
from data_generator.generate import generate

H = {"X-Requested-With": "sales-portal"}


@pytest.fixture
def app(settings, warehouse):
    return create_app(settings, warehouse)


def sign_in(app, email):
    c = TestClient(app, headers=H)
    assert c.post("/api/auth/dev-login", json={"email": email}).status_code == 200
    return c


ACCESS = {  # path: (admin, leader, manager, analyst)
    "/api/me": (200, 200, 200, 200), "/api/filters": (200, 200, 200, 200), "/api/dashboards/executive": (200, 200, 403, 403), "/api/dashboards/sales": (200, 200, 200, 200),
    "/api/dashboards/accounts": (200, 200, 200, 403), "/api/dashboards/products": (200, 200, 200, 200), "/api/pipeline/runs": (200, 403, 403, 200), "/api/uploads/formats": (200, 403, 403, 200),
    "/api/agents": (200, 200, 200, 200), "/api/reports": (200, 200, 403, 403), "/api/admin/users": (200, 403, 403, 403), "/api/admin/audit": (200, 403, 403, 403),
    "/api/admin/roles": (200, 403, 403, 403), "/api/admin/system": (200, 403, 403, 403)}


@pytest.mark.parametrize("n,email", [(0, "admin@grdg.example"), (1, "leader@grdg.example"), (2, "manager.uk@grdg.example"), (3, "analyst@grdg.example")])
def test_role_access(app, n, email):
    c = sign_in(app, email)
    assert {p: c.get(p).status_code for p in ACCESS} == {p: codes[n] for p, codes in ACCESS.items()}


def test_every_data_route_needs_a_session(app):
    c = TestClient(app, headers=H)
    open_routes = {"/api/health", "/api/ready", "/api/auth/config", "/api/auth/login", "/api/auth/callback", "/api/auth/dev-login", "/api/docs", "/api/openapi.json"}
    paths = app.openapi()["paths"]
    assert len(paths) > 20
    for path, methods in paths.items():
        if path in open_routes:
            continue
        for method in methods:
            url = path.replace("{key}", "sales").replace("{account_id}", "A0001").replace("{batch_id}", "x").replace("{report_id}", "x")
            assert c.request(method, url).status_code == 401, (method, path)


def test_scope_and_validation(app):
    m = sign_in(app, "manager.uk@grdg.example")
    assert m.get("/api/dashboards/sales?market=US").status_code == 403
    assert {r["market_id"] for r in m.get("/api/dashboards/sales").json()["markets"]} == {"GB", "DE"}
    assert m.get("/api/dashboards/sales?start=nonsense").status_code == 422
    assert m.get("/api/dashboards/sales?start=2026-05-01&end=2026-01-01").status_code == 422
    assert m.get("/api/dashboards/sales?compare=xyz").status_code == 422


def test_cross_site_requests_and_headers(app):
    c = TestClient(app)
    r = c.post("/api/auth/dev-login", json={"email": "admin@grdg.example"})
    assert r.status_code == 403
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY" and r.headers["x-request-id"]


def test_logout_revokes_a_copied_cookie(app):
    c = sign_in(app, "leader@grdg.example")
    stolen = dict(c.cookies)
    assert c.post("/api/auth/logout").status_code == 200
    assert TestClient(app, headers=H, cookies=stolen).get("/api/me").status_code == 401


def test_forged_cookie(app):
    assert TestClient(app, cookies={"sip_session": "eyJlbWFpbCI6ImFkbWluQGdyZGcuZXhhbXBsZSIsInYiOjF9.x.y"}).get("/api/me").status_code == 401


def test_role_change_applies_at_once(app):
    admin, user = sign_in(app, "admin@grdg.example"), {"email": "temp@grdg.example", "display_name": "Temp", "role": "leadership"}
    assert admin.put("/api/admin/users", json=user).status_code == 200
    c = sign_in(app, "temp@grdg.example")
    assert c.get("/api/dashboards/executive").status_code == 200
    assert admin.put("/api/admin/users", json={**user, "active": False}).status_code == 200
    assert c.get("/api/me").status_code == 401
    assert admin.put("/api/admin/users", json={"email": "admin@grdg.example", "display_name": "A", "role": "analyst"}).status_code == 409
    assert admin.put("/api/admin/users", json={**user, "markets": ["ZZ"]}).status_code == 422


def test_unexpected_errors_hide_details(app, monkeypatch):
    c = sign_in(app, "admin@grdg.example")
    monkeypatch.setattr(app.state.app.repo, "summary", lambda *a: 1 / 0)
    r = c.get("/api/dashboards/sales")
    assert r.status_code == 500 and "ZeroDivision" not in r.text and r.json()["request_id"]


def test_ask_offline_and_rate_limit(app):
    c = sign_in(app, "analyst@grdg.example")
    r = c.post("/api/agents/sales/ask", json={"question": "Which markets generated the highest revenue?"}).json()
    assert r["mode"] == "offline" and r["calls"] and r["grounding"]["ok"]
    tools = {a["key"]: a["tools"] for a in c.get("/api/agents").json()["agents"]}
    assert "get_market_performance" in tools["sales"] and "get_account_performance" not in tools["sales"]  # not permitted for analysts
    assert c.post("/api/agents/reporting/ask", json={"question": "Summarise the week"}).status_code == 403
    assert c.post("/api/agents/nope/ask", json={"question": "hello"}).status_code == 404
    codes = [c.post("/api/agents/sales/ask", json={"question": "Which markets generated the highest revenue?"}).status_code for _ in range(12)]
    assert codes[-1] == 429


def test_reports(app):
    c = sign_in(app, "leader@grdg.example")
    r = c.post("/api/reports", json={})
    assert r.status_code == 201
    rid = r.json()["report_id"]
    assert "synthetic" in r.json()["markdown"].lower() and "no AI model was used" in r.json()["markdown"]
    assert rid in [x["report_id"] for x in c.get("/api/reports").json()]
    book = openpyxl.load_workbook(io.BytesIO(c.get(f"/api/reports/{rid}/download?format=xlsx").content))
    assert "Markets" in book.sheetnames
    page = c.get(f"/api/reports/{rid}/download?format=html")
    assert page.text.startswith("<!doctype html>") and "attachment" in page.headers["content-disposition"]
    assert c.get("/api/reports/missing").status_code == 404
    assert c.post("/api/reports", json={"week_ending": "2001-01-01"}).status_code == 422


def test_upload_then_pipeline(tmp_path, settings):
    generate(tmp_path / "landing", n_sales=3000, n_products=60)
    app = create_app(settings.model_copy(update={"max_upload_mb": 1}), DuckDBEngine())
    c = sign_in(app, "analyst@grdg.example")
    assert c.post("/api/pipeline/run").status_code == 202
    app.state.app.trigger.wait()
    assert c.get("/api/pipeline/runs").json()["runs"][0]["status"] == "SUCCESS"
    good = b"txn_id,txn_date,distributor_code,account_code,sku,qty,unit_price,discount_pct,currency\nN1,2026-11-30,D001,A0001,NOPE,1,2,0,USD\n"
    r = c.post("/api/uploads", files=[("files", ("../../evil.csv", good)), ("files", ("virus.exe", b"MZ")), ("files", ("odd.csv", b"a,b\n1,2\n")), ("files", ("big.csv", b"x" * 1_100_000))])
    out = r.json()["files"]
    assert [f["accepted"] for f in out] == [True, False, False, False] and "larger than 1 MB" in out[3]["error"]
    stored = [p for p in app.state.app.landing.list() if p.startswith("uploads/")]
    assert len(stored) == 1 and ".." not in stored[0]
    assert c.post("/api/pipeline/run").status_code == 202
    app.state.app.trigger.wait()
    run = c.get("/api/pipeline/runs").json()["runs"][0]
    assert run["files_processed"] == 1 and run["records_rejected"] == 1
    detail = c.get(f"/api/pipeline/runs/{run['batch_id']}").json()
    assert "UNKNOWN_PRODUCT" in detail["rejected_sample"][0]["reason_codes"]


# ---- Google sign-in, with a locally made signing key in place of Google's -------------------
@pytest.fixture(scope="module")
def signer():
    key = rsa.generate_private_key(65537, 2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    now = datetime.now(UTC)
    cert = x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1)).sign(key, hashes.SHA256())
    return key, {"k1": cert.public_bytes(serialization.Encoding.PEM).decode()}


@pytest.fixture
def google(monkeypatch, signer, warehouse, tmp_path):
    key, certs = signer
    s = Settings(_env_file=None, environment="staging", auth_mode="google", google_client_id="client-1", google_client_secret="s", allowed_domains="grdg.example", bootstrap_admin_emails="boss@grdg.example",
                 app_base_url="https://portal.example", session_secret="s" * 40, mcp_token_secret="m" * 40, ai_mode="offline", landing_dir=str(tmp_path))
    app = create_app(s, warehouse)
    monkeypatch.setattr("google.oauth2.id_token._fetch_certs", lambda request, url: certs)
    seen = {}

    def go(signing_key=None, tamper_state=False, **claims):
        c = TestClient(app, base_url="https://portal.example", follow_redirects=False)
        q = {k: v[0] for k, v in parse_qs(urlparse(c.get("/api/auth/login").headers["location"]).query).items()}
        now = int(time.time())
        body = {"iss": "https://accounts.google.com", "aud": "client-1", "sub": "1", "iat": now, "exp": now + 600, "email": "boss@grdg.example", "email_verified": True, "hd": "grdg.example",
                "name": "Boss", "nonce": q["nonce"], **claims}
        token = jwt.encode({k: v for k, v in body.items() if v is not None}, signing_key or key, "RS256", headers={"kid": "k1"})

        def post(url, **kw):
            seen.update(kw["data"], query=q)
            return httpx.Response(200, json={"id_token": token}, request=httpx.Request("POST", url))
        monkeypatch.setattr("backend.auth.httpx.post", post)
        r = c.get("/api/auth/callback", params={"code": "abc", "state": "wrong" if tamper_state else q["state"]})
        return c, r, seen
    return go


def test_google_sign_in(google):
    c, r, seen = google()
    assert r.status_code == 303 and r.headers["location"] == "https://portal.example/"
    assert c.get("/api/me").json()["role"] == "administrator"
    cookie = next(v for v in r.headers.get_list("set-cookie") if v.startswith("__Host-sip_session"))
    assert all(x in cookie for x in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"))
    assert seen["query"]["code_challenge_method"] == "S256" and seen["code_verifier"]
    assert c.post("/api/auth/dev-login", json={"email": "admin@grdg.example"}, headers=H).status_code == 404


def test_callback_survives_hostile_input(google):
    c, _, _ = google()
    c.get("/api/auth/login")
    r = c.get("/api/auth/callback", params={"code": "abc", "state": "é\u2603"})  # used to raise TypeError and return 500
    assert r.status_code == 303 and r.headers["location"].endswith("/login?error=invalid")


@pytest.mark.parametrize("claims,code", [
    ({"hd": "evil.example"}, "domain"), ({"hd": None}, "domain"), ({"email_verified": False}, "domain"), ({"aud": "someone-else"}, "invalid"), ({"iss": "https://evil.example"}, "invalid"),
    ({"exp": 1, "iat": 0}, "invalid"), ({"nonce": "replayed"}, "invalid"), ({"email": "stranger@grdg.example"}, "not_registered"), ({"tamper_state": True}, "invalid"),
    ({"signing_key": rsa.generate_private_key(65537, 2048)}, "invalid")])
def test_google_sign_in_refusals(google, claims, code):
    c, r, _ = google(**claims)
    assert r.headers["location"] == f"https://portal.example/login?error={code}"
    assert c.get("/api/me").status_code == 401
