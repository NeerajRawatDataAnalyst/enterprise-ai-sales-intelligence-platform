"""Approved analytics tools exposed over MCP. All are read-only and none accepts SQL.

build_server() takes a function that says who the caller is, so the same tools serve both the HTTP
deployment (identity from a verified token) and the in-process mode used in local development.
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from datetime import date
from typing import Annotated, Any, Literal

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field, ValidationError

from core.audit import Audit
from core.engine import QueryTimeout, ResultTooLarge
from core.metrics import Dimension, Metric, MetricQuery, run_metric_query
from core.periods import Period
from core.rbac import Forbidden, Perm, Principal
from core.repository import AnalyticsRepository, Filters, default_filters

log = logging.getLogger("mcp")
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
MAX_ROWS = 50
MAX_BYTES = 60_000

# What each tool needs. The repository checks again; this list also decides which tools an agent is offered.
TOOL_PERMISSIONS: dict[str, Perm] = {
    "get_sales_summary": Perm.SALES,
    "get_market_performance": Perm.SALES,
    "get_account_performance": Perm.ACCOUNTS,
    "get_product_performance": Perm.PRODUCTS,
    "get_pricing_changes": Perm.PRODUCTS,
    "get_promotion_analysis": Perm.SALES,
    "query_sales_metrics": Perm.SALES,
}

Start = Annotated[date | None, Field(description="First day, YYYY-MM-DD. Omit both dates for the latest 12 complete months.")]
End = Annotated[date | None, Field(description="Last day, YYYY-MM-DD.")]
Compare = Annotated[Literal["yoy", "prior"], Field(description="yoy = same period last year; prior = the period of equal length immediately before.")]
Markets = Annotated[list[str] | None, Field(description="Market ids: US, GB, DE, FR, IN, AE, AU, BR. Omit for every market the user may see.", max_length=8)]
Category = Annotated[Literal["", "Beverages", "Snacks", "Personal Care", "Household", "Dairy & Chilled", "Health & Wellness"], Field(description="Product category, or empty for all.")]
Limit = Annotated[int, Field(ge=1, le=MAX_ROWS, description="Maximum rows.")]


def build_server(repo: AnalyticsRepository, audit: Audit, caller: Callable[[], Principal], **server_args: Any) -> MCPServer:
    server = MCPServer("sales-intelligence", instructions=(
        "Read-only sales analytics for Global Retail Distribution Group (fictional, synthetic data). Amounts are US dollars unless a field ends in _local. "
        "Rates and growth are fractions: 0.12 means 12%. A null growth means there is no comparison period."), **server_args)

    def filters(start: date | None, end: date | None, compare: str, markets: list[str] | None, category: str) -> Filters:
        base = default_filters(repo.bounds())
        if (start is None) != (end is None):
            raise ValueError("give both start_date and end_date, or neither")
        period = Period(start, end) if start and end else base.period
        return Filters(period, compare, tuple(markets or ()), category)  # type: ignore[arg-type]

    async def run(name: str, args: dict[str, Any], work: Callable[[Principal], dict[str, Any]]) -> dict[str, Any]:
        """Authorise, execute off the event loop, cap the size, and log every call."""
        t0, who, outcome = time.perf_counter(), caller(), "ok"
        try:
            who.require(TOOL_PERMISSIONS[name])
            result = await anyio.to_thread.run_sync(work, who)
            for key, value in result.items():
                if isinstance(value, list) and len(value) > MAX_ROWS:
                    result[key] = value[:MAX_ROWS]
                    result["truncated"] = f"{key} limited to {MAX_ROWS} rows"
            if len(json.dumps(result, default=str)) > MAX_BYTES:
                raise ResultTooLarge("result is too large; narrow the filters or lower the limit")
            return result
        except Forbidden as exc:
            outcome = "denied"
            raise ToolError(f"Not permitted: {exc}") from exc
        except (ValueError, ValidationError, LookupError, QueryTimeout, ResultTooLarge) as exc:
            outcome = "error"
            raise ToolError(str(exc)) from exc
        except Exception as exc:  # never hand internals to the model
            outcome = "error"
            log.exception("tool failed")
            raise ToolError("The tool failed unexpectedly.") from exc
        finally:
            await anyio.to_thread.run_sync(lambda: audit.write(who, "mcp.tool_call", name, outcome, args=args, ms=round((time.perf_counter() - t0) * 1000)))

    @server.tool(annotations=READ_ONLY)
    async def get_sales_summary(start_date: Start = None, end_date: End = None, compare: Compare = "yoy", markets: Markets = None, category: Category = "") -> dict[str, Any]:
        """Headline figures for a period: revenue, growth, units, transactions, active accounts, discount rate and target attainment, plus the monthly trend.
        Works for any date range, including single weeks. Use this first for 'how are we doing' questions."""
        def work(p: Principal) -> dict[str, Any]:
            f = filters(start_date, end_date, compare, markets, category)
            return {"summary": repo.summary(p, f), "monthly": repo.monthly(p, f)}
        return await run("get_sales_summary", {"start": start_date, "end": end_date, "compare": compare, "markets": markets, "category": category}, work)

    @server.tool(annotations=READ_ONLY)
    async def get_market_performance(start_date: Start = None, end_date: End = None, compare: Compare = "yoy", markets: Markets = None, category: Category = "",
                                     include_distributors: Annotated[bool, Field(description="Also return distributors, worst gap to their market first.")] = False) -> dict[str, Any]:
        """Revenue, growth, share and target attainment for each market. Use for questions about countries, regions or distributors."""
        def work(p: Principal) -> dict[str, Any]:
            f = filters(start_date, end_date, compare, markets, category)
            out: dict[str, Any] = {"period": repo.describe(f), "markets": repo.markets(p, f)}
            if include_distributors:
                out["distributors"] = repo.distributors(p, f)
                out["rules"] = {"underperforming_when_growth_trails_market_by": 0.10}
            return out
        return await run("get_market_performance", {"start": start_date, "end": end_date, "compare": compare, "markets": markets, "category": category, "distributors": include_distributors}, work)

    @server.tool(annotations=READ_ONLY)
    async def get_account_performance(view: Annotated[Literal["top", "declining", "growing", "attention"], Field(description="top = highest revenue; declining / growing = largest change in dollars; attention = accounts flagged for management.")] = "top",
                                      start_date: Start = None, end_date: End = None, compare: Compare = "yoy", markets: Markets = None, category: Category = "", limit: Limit = 10) -> dict[str, Any]:
        """Customer accounts ranked by revenue, decline or growth, or flagged for attention."""
        def work(p: Principal) -> dict[str, Any]:
            f = filters(start_date, end_date, compare, markets, category)
            rows = repo.attention(p, f, limit) if view == "attention" else repo.accounts(p, f, {"top": "revenue", "declining": "decline", "growing": "growth"}[view], limit)
            out: dict[str, Any] = {"period": repo.describe(f), "view": view, "accounts": rows}
            if view == "attention":
                out["rules"] = {"revenue_decline_at_least": 0.20, "minimum_previous_revenue_usd": 10_000, "discount_at_least": 0.25}
            return out
        return await run("get_account_performance", {"view": view, "start": start_date, "end": end_date, "compare": compare, "markets": markets, "category": category, "limit": limit}, work)

    @server.tool(annotations=READ_ONLY)
    async def get_product_performance(view: Annotated[Literal["top", "declining", "growing", "categories"], Field(description="categories returns one row per product category.")] = "top",
                                      start_date: Start = None, end_date: End = None, compare: Compare = "yoy", markets: Markets = None, category: Category = "", limit: Limit = 10) -> dict[str, Any]:
        """Products or product categories with revenue, growth, units, average selling price and discount rate."""
        def work(p: Principal) -> dict[str, Any]:
            f = filters(start_date, end_date, compare, markets, category)
            if view == "categories":
                return {"period": repo.describe(f), "categories": repo.categories(p, f)}
            return {"period": repo.describe(f), "view": view, "products": repo.products(p, f, limit, {"top": "revenue", "declining": "decline", "growing": "growth"}[view])}
        return await run("get_product_performance", {"view": view, "start": start_date, "end": end_date, "compare": compare, "markets": markets, "category": category, "limit": limit}, work)

    @server.tool(annotations=READ_ONLY)
    async def get_pricing_changes(start_date: Start = None, end_date: End = None, markets: Markets = None, category: Category = "", limit: Limit = 10) -> dict[str, Any]:
        """Pricing review: the largest list-price changes, products invoiced 10% or more away from list price, and accounts with unusually deep discounts."""
        def work(p: Principal) -> dict[str, Any]:
            f = filters(start_date, end_date, "yoy", markets, category)
            out: dict[str, Any] = {"period": repo.describe(f), "list_price_changes": repo.price_changes(p, f, limit), "invoice_price_anomalies": repo.price_anomalies(p, f, limit),
                                   "rules": {"price_gap_from_list_at_least": 0.10, "minimum_sales_in_month": 3, "discount_at_least": 0.25, "discount_multiple_of_market_average": 2}}
            if p.can(Perm.ACCOUNTS):
                out["discount_outliers"] = repo.discount_outliers(p, f, limit)
            else:
                out["discount_outliers_note"] = "Not shown: this user's role has no access to account data."
            return out
        return await run("get_pricing_changes", {"start": start_date, "end": end_date, "markets": markets, "category": category, "limit": limit}, work)

    @server.tool(annotations=READ_ONLY)
    async def get_promotion_analysis(start_date: Start = None, end_date: End = None, markets: Markets = None, category: Category = "",
                                     order: Annotated[Literal["recent", "best", "worst"], Field(description="recent, or by revenue uplift.")] = "recent", limit: Limit = 10) -> dict[str, Any]:
        """Promotions that started in the period: revenue uplift against the 28 days before, spend and incremental revenue."""
        def work(p: Principal) -> dict[str, Any]:
            f = filters(start_date, end_date, "yoy", markets, category)
            return {"period": repo.describe(f), "summary": repo.promotion_summary(p, f), "promotions": repo.promotions(p, f, limit, order)}
        return await run("get_promotion_analysis", {"start": start_date, "end": end_date, "markets": markets, "category": category, "order": order, "limit": limit}, work)

    @server.tool(annotations=READ_ONLY)
    async def query_sales_metrics(metrics: Annotated[list[Metric], Field(min_length=1, max_length=4)], dimensions: Annotated[list[Dimension] | None, Field(max_length=2, description="Up to two groupings.")] = None,
                                  start_date: Start = None, end_date: End = None, markets: Markets = None, category: Category = "",
                                  order: Literal["asc", "desc"] = "desc", limit: Limit = 25) -> dict[str, Any]:
        """Custom breakdown when no other tool fits, for example discount rate by account type and month. Takes metric and dimension names, builds a validated query and returns its rows."""
        def work(p: Principal) -> dict[str, Any]:
            f = filters(start_date, end_date, "yoy", markets, category)
            q = MetricQuery(metrics=metrics, dimensions=dimensions or [], order=order, limit=limit)
            return {"period": {"start": f.period.start.isoformat(), "end": f.period.end.isoformat()}, "rows": run_metric_query(repo, p, q, f)["rows"]}
        return await run("query_sales_metrics", {"metrics": metrics, "dimensions": dimensions, "start": start_date, "end": end_date, "markets": markets, "category": category}, work)

    return server
