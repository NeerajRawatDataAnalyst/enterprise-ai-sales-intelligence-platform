import time
from datetime import UTC, date, datetime

import jwt
import pandas as pd
import pytest

from core import tokens
from core.config import ROOT, Settings
from core.engine import BigQueryEngine, DuckDBEngine, QueryTimeout, ResultTooLarge, read_sql, to_duckdb
from core.metrics import DIMENSIONS, METRICS, MetricQuery, compile_query
from core.periods import Period
from core.rbac import PERMISSIONS, Forbidden, Perm, Principal, Role
from core.sqlguard import UnsafeQuery, validate_sql
from data_generator import reference
from pipelines.runner import FX_USD
from tests.conftest import ADMIN, MANAGER

SCOPED = "(@all_markets OR market_id IN UNNEST(@markets))"


# ---- periods
def test_previous_periods():
    q3 = Period(date(2026, 7, 1), date(2026, 9, 30))
    assert q3.previous("prior") == Period(date(2026, 4, 1), date(2026, 6, 30))
    assert q3.previous("yoy") == Period(date(2025, 7, 1), date(2025, 9, 30))
    assert Period(date(2024, 2, 1), date(2024, 2, 29)).previous("yoy").end == date(2023, 2, 28)
    week = Period(date(2026, 11, 23), date(2026, 11, 29))
    assert week.previous("prior") == Period(date(2026, 11, 16), date(2026, 11, 22))
    assert week.previous("yoy").start.weekday() == week.start.weekday()


def test_bad_periods():
    with pytest.raises(ValueError):
        Period(date(2026, 2, 1), date(2026, 1, 1))
    with pytest.raises(ValueError):
        Period(date(2000, 1, 1), date(2026, 1, 1))


# ---- roles
def test_role_matrix():
    assert PERMISSIONS[Role.ADMIN] == frozenset(Perm)
    for role in (Role.SALES_MANAGER, Role.ANALYST):
        assert Perm.MARGIN not in PERMISSIONS[role] and Perm.ADMIN not in PERMISSIONS[role] and Perm.EXECUTIVE not in PERMISSIONS[role]


def test_scope():
    assert ADMIN.scope() is None
    assert MANAGER.scope() == ["GB", "DE"]
    assert MANAGER.scope(["gb"]) == ["GB"]
    with pytest.raises(Forbidden):
        MANAGER.scope(["GB", "US"])
    assert Principal("x", Role.ANALYST, markets=()).scope() == []  # no markets means no data, never all data


# ---- SQL policy
@pytest.mark.parametrize("sql", [
    f"DELETE FROM analytics.v_sales_enriched WHERE {SCOPED}", "DROP TABLE analytics.fact_sales", f"SELECT market_id FROM analytics.v_months WHERE {SCOPED}; SELECT 1",
    f"SELECT * FROM analytics.v_sales_enriched WHERE {SCOPED}", f"SELECT email FROM ops.app_users WHERE {SCOPED}", f"SELECT payload FROM raw.source_records WHERE {SCOPED}",
    f"SELECT x FROM other_project.analytics.v_sales_enriched WHERE {SCOPED}", "SELECT market_id FROM analytics.v_sales_enriched",
    f"SELECT (SELECT MAX(email) FROM ops.app_users) AS e FROM analytics.v_sales_enriched WHERE {SCOPED}", "not sql at all ((", f"SELECT x FROM v_sales_enriched WHERE {SCOPED}"])
def test_guard_blocks(sql):
    with pytest.raises(UnsafeQuery):
        validate_sql(sql)


def test_compiler_output_always_passes_the_guard():
    for metric in METRICS:
        for dim in DIMENSIONS:
            validate_sql(compile_query(MetricQuery(metrics=[metric], dimensions=[dim])))


@pytest.mark.parametrize("kw", [{"metrics": ["revenue; DROP TABLE x"]}, {"metrics": ["revenue"], "dimensions": ["1=1"]}, {"metrics": []}, {"metrics": ["revenue"], "limit": 10_000}])
def test_compiler_rejects_unknown_names(kw):
    with pytest.raises(ValueError):
        MetricQuery(**kw)


# ---- engines
def test_every_sql_file_transpiles():
    statements = [s for f in ("raw", "staging", "analytics/tables", "analytics/transform", "analytics/views", "ops", "quality") for _, s in read_sql(f)]
    assert len(statements) > 50
    for s in statements:
        assert to_duckdb(s)


def test_duckdb_limits():
    e = DuckDBEngine(max_rows=5)
    with pytest.raises(ResultTooLarge):
        e.query("SELECT x FROM UNNEST(GENERATE_ARRAY(1, 10)) AS x")
    slow = DuckDBEngine(timeout=0.2)
    with pytest.raises(QueryTimeout):
        slow.query("SELECT SUM(a * b) AS s FROM UNNEST(GENERATE_ARRAY(1, 300000)) AS a CROSS JOIN UNNEST(GENERATE_ARRAY(1, 300000)) AS b")


class FakeJob:
    def __init__(self, rows):
        self.rows = rows

    def result(self, timeout=None, max_results=None):
        return self.rows[:max_results]


class FakeBigQuery:
    """Records what the engine would send. This is a mock: no BigQuery service is involved."""

    def __init__(self, rows=()):
        self.rows, self.queries, self.streamed, self.loads = list(rows), [], [], []

    def query(self, sql, job_config):
        self.queries.append((sql, job_config))
        return FakeJob(self.rows)

    def insert_rows_json(self, table, rows):
        self.streamed.append((table, rows))
        return []

    def get_table(self, ref):
        from google.cloud import bigquery
        return type("T", (), {"schema": [bigquery.SchemaField("a", "INT64"), bigquery.SchemaField("b", "STRING")]})

    def load_table_from_dataframe(self, df, ref, job_config):
        self.loads.append((ref, job_config))
        return FakeJob([])


def test_bigquery_requests_mocked():
    fake = FakeBigQuery([{"n": 1}, {"n": 2}, {"n": 3}])
    e = BigQueryEngine("proj", "EU", "sip_", max_rows=5, max_bytes=1000, client=fake)
    e.query("SELECT n FROM analytics.v_months WHERE d = @d AND m IN UNNEST(@ms) AND b = @flag", {"d": date(2026, 1, 1), "ms": ["GB"], "flag": True, "unused": 1})
    sql, cfg = fake.queries[0]
    assert "`proj.sip_analytics.v_months`" in sql
    assert cfg.maximum_bytes_billed == 1000 and int(cfg.job_timeout_ms) == 30_000
    assert {p.name: getattr(p, "type_", None) or p.array_type for p in cfg.query_parameters} == {"d": "DATE", "ms": "STRING", "flag": "BOOL"}
    with pytest.raises(ResultTooLarge):
        e.query("SELECT 1 AS n", max_rows=2)
    e.append("ops.audit_log", {"event_time": datetime(2026, 1, 1, tzinfo=UTC), "actor": "a"})
    assert fake.streamed == [("proj.sip_ops.audit_log", [{"event_time": "2026-01-01T00:00:00+00:00", "actor": "a"}])]
    e.load(pd.DataFrame({"a": [1]}), "staging.x", replace=True)
    ref, load = fake.loads[0]
    assert ref == "proj.sip_staging.x" and load.write_disposition == "WRITE_TRUNCATE" and [f.name for f in load.schema] == ["a"]


# ---- tokens and configuration
def test_token_round_trip_and_rejections():
    s = Settings(_env_file=None, mcp_token_secret="x" * 40)
    assert tokens.verify(tokens.mint(MANAGER, s), s)[0] == Principal(MANAGER.email, MANAGER.role, markets=MANAGER.markets)
    with pytest.raises(jwt.InvalidSignatureError):
        tokens.verify(tokens.mint(MANAGER, s), Settings(_env_file=None, mcp_token_secret="y" * 40))
    with pytest.raises(jwt.InvalidAudienceError):
        tokens.verify(tokens.mint(MANAGER, s), s.model_copy(update={"mcp_audience": "other"}))
    now = int(time.time())
    base = {"iss": tokens.ISSUER, "aud": s.mcp_audience, "sub": "a", "role": "analyst", "iat": now}
    with pytest.raises(jwt.ExpiredSignatureError):
        tokens.verify(jwt.encode({**base, "markets": None, "exp": now - 60}, "x" * 40, "HS256"), s)
    with pytest.raises(ValueError, match="market scope"):
        tokens.verify(jwt.encode({**base, "exp": now + 60}, "x" * 40, "HS256"), s)


def test_deployed_services_refuse_unsafe_settings():
    s = Settings(_env_file=None, environment="production")
    with pytest.raises(ValueError, match=r"AUTH_MODE must be google.*ALLOWED_DOMAINS.*https.*SESSION_SECRET"):
        s.check_api_auth()
    with pytest.raises(ValueError, match="MCP_TOKEN_SECRET"):
        s.check_mcp_auth()
    Settings(_env_file=None, environment="production", auth_mode="google", google_client_id="i", google_client_secret="s", allowed_domains="grdg.example",
             app_base_url="https://portal.example", session_secret="s" * 40, mcp_token_secret="m" * 40).check_api_auth()


def test_exchange_rates_match_the_generator():
    assert FX_USD == reference.FX_USD


def test_example_env_file_is_safe_to_copy():
    """Blank entries must fall back to defaults, never to an empty signing secret."""
    s = Settings(_env_file=ROOT / ".env.example")
    assert s.session_secret.get_secret_value() and s.mcp_token_secret.get_secret_value()
    assert (s.auth_mode, s.warehouse, s.use_claude) == ("dev", "duckdb", False)
