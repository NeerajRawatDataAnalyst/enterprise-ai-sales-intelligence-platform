"""Structured query compiler: the only route from a natural-language question to new SQL.

The model supplies metric and dimension *names*. This module looks the names up in fixed dictionaries,
builds the SQL, and hands it to the repository, which validates and scopes it like any other query.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from core.rbac import Forbidden, Perm, Principal
from core.repository import CATEGORY, CUR, SCOPE, AnalyticsRepository, Filters

Metric = Literal["revenue", "units", "transactions", "active_accounts", "average_selling_price", "discount_rate", "margin", "margin_rate"]
Dimension = Literal["month", "week", "market", "region", "category", "subcategory", "brand", "product", "account", "account_type", "distributor", "source_channel", "promoted"]

METRICS: dict[str, str] = {
    "revenue": "SUM(revenue_usd)", "units": "SUM(units)", "transactions": "COUNT(*)", "active_accounts": "COUNT(DISTINCT account_id)",
    "average_selling_price": "SAFE_DIVIDE(SUM(revenue_usd), SUM(units))", "discount_rate": "SAFE_DIVIDE(SUM(discount_usd), SUM(gross_sales_usd))",
    "margin": "SUM(margin_usd)", "margin_rate": "SAFE_DIVIDE(SUM(margin_usd), SUM(revenue_usd))"}
DIMENSIONS: dict[str, str] = {
    "month": "sale_month", "week": "DATE_TRUNC(sale_date, ISOWEEK)", "market": "market_name", "region": "region", "category": "category", "subcategory": "subcategory",
    "brand": "brand", "product": "product_name", "account": "account_name", "account_type": "account_type", "distributor": "distributor_name",
    "source_channel": "source_channel", "promoted": "CASE WHEN promotion_id IS NULL THEN 'Not promoted' ELSE 'Promoted' END"}


class MetricQuery(BaseModel):
    metrics: list[Metric] = Field(min_length=1, max_length=4)
    dimensions: list[Dimension] = Field(default_factory=list, max_length=2)
    order: Literal["asc", "desc"] = "desc"
    limit: int = Field(25, ge=1, le=100)

    @field_validator("metrics", "dimensions")
    @classmethod
    def _unique(cls, v: list) -> list:
        return list(dict.fromkeys(v))


def compile_query(q: MetricQuery) -> str:
    dims = [f"{DIMENSIONS[d]} AS {d}" for d in q.dimensions]
    mets = [f"{METRICS[m]} AS {m}" for m in q.metrics]
    group = f" GROUP BY {', '.join(str(i + 1) for i in range(len(dims)))}" if dims else ""
    timed = next((d for d in q.dimensions if d in ("month", "week")), None)
    order = f" ORDER BY {timed if timed else q.metrics[0] + ' ' + q.order.upper()}" if dims else ""
    # Names come from the two dictionaries above, never from the caller.
    return f"SELECT {', '.join(dims + mets)} FROM analytics.v_sales_enriched WHERE {CUR} AND {SCOPE} AND {CATEGORY}{group}{order} LIMIT @n"  # nosec B608


def run_metric_query(repo: AnalyticsRepository, p: Principal, q: MetricQuery, f: Filters) -> dict[str, Any]:
    if {"margin", "margin_rate"} & set(q.metrics) and not p.can(Perm.MARGIN):
        raise Forbidden("margin figures are restricted for this role")
    if "account" in q.dimensions:
        p.require(Perm.ACCOUNTS)
    sql = compile_query(q)
    return {"rows": repo._run(p, Perm.SALES, sql, {**repo._params(f), "n": q.limit}, f.markets), "sql": sql}
