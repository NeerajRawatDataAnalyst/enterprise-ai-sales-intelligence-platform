"""AST-level SQL policy, applied to every analytics query before it runs.

Adapted from the author's ai-conversational-bi-platform project. No caller, human or model, can submit SQL
here; queries come from templates or from the structured query compiler. The guard is a second line of
defence that also catches mistakes in those templates.
"""
from __future__ import annotations

from functools import lru_cache

import sqlglot
from sqlglot import exp

ALLOWED_TABLES = frozenset({
    "v_sales_enriched", "v_months", "v_budget_vs_actual", "v_market_revenue", "v_executive_sales", "v_account_performance", "v_product_sales_trends",
    "v_distributor_performance", "v_promotional_performance", "v_pricing_discounts", "v_price_changes", "fact_sales_targets", "fact_inventory",
    "dim_market", "dim_product", "dim_account", "dim_distributor"})
_WRITES = tuple(getattr(exp, n) for n in ("Insert", "Update", "Delete", "Drop", "Create", "Alter", "Merge", "Command", "Copy", "Set", "Use", "Grant", "TruncateTable", "Export")
                if hasattr(exp, n))


class UnsafeQuery(ValueError):
    pass


@lru_cache(maxsize=512)
def validate_sql(sql: str) -> None:
    try:
        statements = [s for s in sqlglot.parse(sql, read="bigquery") if s is not None]
    except sqlglot.errors.ParseError as exc:
        raise UnsafeQuery("query could not be parsed") from exc
    if len(statements) != 1:
        raise UnsafeQuery("exactly one statement is allowed")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise UnsafeQuery("only SELECT is allowed")
    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for node in tree.walk():
        if isinstance(node, _WRITES):
            raise UnsafeQuery(f"forbidden operation: {node.key}")
        if isinstance(node, exp.Star) and not isinstance(node.parent, exp.Count):
            raise UnsafeQuery("SELECT * is not allowed")
        if isinstance(node, exp.Table):
            name, dataset = node.name.lower(), (node.db or "").lower()
            if name in ctes and not dataset:
                continue
            if dataset != "analytics" or node.catalog or name not in ALLOWED_TABLES:
                raise UnsafeQuery(f"table not allowed: {node.sql()}")
    params = {p.name for p in tree.find_all(exp.Parameter)}
    if not {"all_markets", "markets"} <= params:
        raise UnsafeQuery("query is missing the market scope filter")
