"""Repository rules, and whether the planted business events can be found."""
import pytest

from core.metrics import DIMENSIONS, METRICS, MetricQuery, run_metric_query
from core.rbac import Forbidden
from core.repository import Filters
from tests.conftest import ADMIN, ANALYST, LEADER, MANAGER


def test_planted_market_decline(repo, year, truth):
    worst = min(repo.markets(ADMIN, year), key=lambda m: m["growth"])
    assert worst["market_id"] == truth["weak_market"] and worst["growth"] < 0


def test_totals_agree_between_views(repo, year):
    total = repo.summary(ADMIN, year)["revenue_usd"]
    assert sum(m["revenue_usd"] for m in repo.markets(ADMIN, year)) == pytest.approx(total, rel=1e-6)
    assert sum(c["revenue_usd"] for c in repo.categories(ADMIN, year)) == pytest.approx(total, rel=1e-6)
    assert sum(m["revenue_usd"] for m in repo.monthly(ADMIN, year)) == pytest.approx(total, rel=1e-6)
    assert sum(m["share"] for m in repo.markets(ADMIN, year)) == pytest.approx(1, abs=1e-3)


def test_kpis_match_an_independent_calculation(repo, year):
    """The dashboard figures again, straight from the fact table and without the views or the repository."""
    s = repo.summary(ADMIN, year)
    raw = repo.engine.query("""SELECT SUM(net_sales_usd) AS revenue, SUM(quantity) AS units, COUNT(*) AS n, COUNT(DISTINCT account_id) AS accounts, SUM(margin_usd) AS margin,
        SUM(discount_usd) AS discount, SUM(gross_sales_usd) AS gross FROM analytics.fact_sales WHERE sale_date BETWEEN @a AND @b""", {"a": year.period.start, "b": year.period.end})[0]
    assert s["revenue_usd"] == pytest.approx(raw["revenue"], abs=0.01) and (s["units"], s["transactions"], s["active_accounts"]) == (raw["units"], raw["n"], raw["accounts"])
    assert s["margin_rate"] == pytest.approx(raw["margin"] / raw["revenue"], abs=1e-4) and s["discount_rate"] == pytest.approx(raw["discount"] / raw["gross"], abs=1e-4)
    months = repo.product_months(ANALYST, year)
    assert len(months) == 12 and sum(m["units"] for m in months) == raw["units"] and sum(m["revenue_usd"] for m in months) == pytest.approx(raw["revenue"], rel=1e-6)


def test_manager_sees_only_their_markets(repo, year):
    assert {m["market_id"] for m in repo.markets(MANAGER, year)} == {"GB", "DE"}
    assert {a["market_id"] for a in repo.accounts(MANAGER, year, limit=1000)} <= {"GB", "DE"}
    assert {m["market_id"] for m in repo.reference(MANAGER)["markets"]} == {"GB", "DE"}
    with pytest.raises(Forbidden):
        repo.markets(MANAGER, Filters(year.period, markets=("US",)))


def test_margin_is_removed_for_roles_without_it(repo, year):
    assert "margin_usd" in repo.summary(LEADER, year)
    for who in (MANAGER, ANALYST):
        for row in [repo.summary(who, year), *repo.markets(who, year), *repo.products(who, year), *repo.promotions(who, year)]:
            assert not [k for k in row if "margin" in k or "cost" in k]
    with pytest.raises(Forbidden):
        run_metric_query(repo, ANALYST, MetricQuery(metrics=["margin"]), year)


def test_analyst_has_no_account_data(repo, year):
    for call in (lambda: repo.accounts(ANALYST, year), lambda: repo.attention(ANALYST, year), lambda: repo.account_trend(ANALYST, "A0001"), lambda: repo.discount_outliers(ANALYST, year)):
        with pytest.raises(Forbidden):
            call()


def test_every_metric_and_dimension_runs(repo, year):
    for dim in DIMENSIONS:
        assert run_metric_query(repo, ADMIN, MetricQuery(metrics=["revenue"], dimensions=[dim]), year)["rows"], dim
    for metric in METRICS:
        assert run_metric_query(repo, ADMIN, MetricQuery(metrics=[metric], dimensions=["market"]), year)["rows"], metric


def test_no_growth_without_a_comparison_period(repo):
    from datetime import date

    from core.periods import Period
    s = repo.summary(ADMIN, Filters(Period(date(2025, 1, 1), date(2025, 3, 31)), "yoy"))
    assert s["growth"] is None and s["previous_revenue_usd"] is None and s["period"]["note"]


def test_values_are_bound_not_interpolated(repo, year):
    assert repo.categories(ADMIN, Filters(year.period, category="x' OR '1'='1")) == []
