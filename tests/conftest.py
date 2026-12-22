"""Shared fixtures. No test here touches a real external service; see tests/live for those that do."""
from __future__ import annotations

import json

import pytest

from core.audit import Audit
from core.config import Settings
from core.engine import DuckDBEngine
from core.rbac import Principal, Role
from core.repository import AnalyticsRepository, default_filters
from data_generator.generate import generate
from pipelines.ingestion.landing import LocalLanding
from pipelines.runner import Pipeline


def pytest_collection_modifyitems(items):
    for item in items:
        if "integration" in item.path.parts:
            item.add_marker(pytest.mark.integration)
        if "live" in item.path.parts:
            item.add_marker(pytest.mark.live)


@pytest.fixture(scope="session")
def dataset(tmp_path_factory):
    out = tmp_path_factory.mktemp("synthetic")
    return out, generate(out, n_sales=12_000)


@pytest.fixture(scope="session")
def truth(dataset):
    return json.loads((dataset[0] / "ground_truth.json").read_text())


@pytest.fixture(scope="session")
def warehouse(dataset):
    """The whole generated dataset, loaded once through the real pipeline into in-memory DuckDB."""
    engine = DuckDBEngine()
    summary = Pipeline(engine, LocalLanding(dataset[0])).run("test")
    assert summary.status == "SUCCESS", summary.error
    engine.summary = summary
    yield engine
    engine.close()


@pytest.fixture(scope="session")
def repo(warehouse):
    return AnalyticsRepository(warehouse)


@pytest.fixture(scope="session")
def audit(warehouse):
    return Audit(warehouse)


@pytest.fixture
def year(repo):
    return default_filters(repo.bounds())


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, environment="test", ai_mode="offline", landing_dir=str(tmp_path / "landing"))


ADMIN = Principal("admin@grdg.example", Role.ADMIN, "Admin")
LEADER = Principal("leader@grdg.example", Role.LEADERSHIP, "Leader")
MANAGER = Principal("manager.uk@grdg.example", Role.SALES_MANAGER, "Manager", ("GB", "DE"))
ANALYST = Principal("analyst@grdg.example", Role.ANALYST, "Analyst")
