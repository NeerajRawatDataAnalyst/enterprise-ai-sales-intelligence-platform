"""Tests against real services. Each is skipped unless you opt in, and costs a little money when it runs.

    RUN_LIVE_CLAUDE=1    needs a Claude credential (ANTHROPIC_API_KEY, or a sign-in made with `ant auth login`)
    RUN_LIVE_BIGQUERY=1  needs GCP_PROJECT and application default credentials; creates sip_livetest_* datasets, then drops them
"""
import os
import uuid

import pytest

from agents.gateway import ToolGateway
from agents.registry import AGENTS
from agents.runtime import AgentService, ClaudeRunner
from core.config import Settings
from tests.conftest import ADMIN


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.skipif(not os.environ.get("RUN_LIVE_CLAUDE"), reason="set RUN_LIVE_CLAUDE=1 to call the Claude API")
async def test_claude_answers_with_grounded_figures(repo, audit):
    s = Settings(_env_file=None, environment="test", ai_mode="claude", anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""))
    a = await AgentService(s, ToolGateway(s, repo, audit), ClaudeRunner(s)).ask(AGENTS["sales"], ADMIN, "Which markets generated the highest revenue?")
    assert a.mode == "claude" and a.calls and a.grounding.checked and a.grounding.ok, a.grounding.unsupported


@pytest.mark.skipif(not os.environ.get("RUN_LIVE_BIGQUERY"), reason="set RUN_LIVE_BIGQUERY=1 to use a real BigQuery project")
def test_pipeline_on_bigquery(tmp_path):
    from google.cloud import bigquery

    from core.engine import BigQueryEngine
    from core.repository import AnalyticsRepository, default_filters
    from data_generator.generate import generate
    from pipelines.ingestion.landing import LocalLanding
    from pipelines.runner import Pipeline

    project, location, prefix = os.environ["GCP_PROJECT"], os.environ.get("BQ_LOCATION", "EU"), f"sip_livetest_{uuid.uuid4().hex[:6]}_"
    client = bigquery.Client(project=project, location=location)
    datasets = [f"{project}.{prefix}{d}" for d in ("raw", "staging", "analytics", "ops")]
    try:
        for d in datasets:
            ds = bigquery.Dataset(d)
            ds.location = location
            client.create_dataset(ds)
        manifest = generate(tmp_path, n_sales=3000, n_products=60)
        engine = BigQueryEngine(project, location, prefix)
        run = Pipeline(engine, LocalLanding(tmp_path)).run("live-test")
        assert run.status == "SUCCESS", run.error
        assert engine.query("SELECT COUNT(*) AS n FROM analytics.fact_sales")[0]["n"] == manifest["expected_quality"]["loaded_sales"]
        repo = AnalyticsRepository(engine)
        f = default_filters(repo.bounds())
        assert repo.markets(ADMIN, f) and repo.attention(ADMIN, f) is not None and repo.price_anomalies(ADMIN, f) is not None
    finally:
        for d in datasets:
            client.delete_dataset(d, delete_contents=True, not_found_ok=True)
