"""Governed data access. Dashboards and MCP tools both go through this class and nothing else.

Each method: checks the permission, resolves the caller's market scope, runs one validated, parameterised
template, and strips margin fields from callers who may not see them.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date
from typing import Any

from core.engine import Engine
from core.periods import Comparison, Period, month_end
from core.rbac import Perm, Principal
from core.sqlguard import validate_sql

SCOPE = "(@all_markets OR market_id IN UNNEST(@markets))"
CATEGORY = "(@category = '' OR category = @category)"
CUR = "sale_date BETWEEN @start AND @end"
PREV = "sale_date BETWEEN @prev_start AND @prev_end"
SENSITIVE = ("margin", "cost")
Row = dict[str, Any]


@dataclass(frozen=True)
class Filters:
    period: Period
    compare: Comparison = "yoy"
    markets: tuple[str, ...] = ()
    category: str = ""


def ratio(a: float | None, b: float | None) -> float | None:
    return a / b if a is not None and b else None


def growth(cur: float | None, prev: float | None) -> float | None:
    r = ratio(cur, prev)
    return None if r is None else r - 1


def _sum(col: str, when: str) -> str:
    return f"SUM(CASE WHEN {when} THEN {col} ELSE 0 END)"


def tidy(v: Any) -> Any:
    return round(v, 4) if isinstance(v, float) else v.isoformat() if isinstance(v, date) else v


class AnalyticsRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self._bounds: Period | None = None
        self._bounds_at = 0.0

    # ---- plumbing -------------------------------------------------------------------------
    def _run(self, p: Principal, perm: Perm, sql: str, params: dict[str, Any], markets: tuple[str, ...] = ()) -> list[Row]:
        p.require(perm)
        scope = p.scope(list(markets))
        validate_sql(sql)
        rows = self.engine.query(sql, {**params, "all_markets": scope is None, "markets": scope if scope is not None else []})
        hide = not p.can(Perm.MARGIN)
        return [{k: tidy(v) for k, v in r.items() if not (hide and any(s in k for s in SENSITIVE))} for r in rows]

    def bounds(self) -> Period:
        """First and last sale date held. Cached for five minutes, because a separate job may load data."""
        if self._bounds is None or time.monotonic() - self._bounds_at > 300:
            r = self.engine.query("SELECT MIN(sale_date) AS lo, MAX(sale_date) AS hi FROM analytics.v_sales_enriched")[0]
            if r["lo"] is None:
                raise LookupError("the warehouse holds no sales yet; run the pipeline first")
            self._bounds, self._bounds_at = Period(r["lo"], r["hi"]), time.monotonic()
        return self._bounds

    def refresh(self) -> None:
        self._bounds = None

    def _params(self, f: Filters) -> dict[str, Any]:
        prev = f.period.previous(f.compare)
        return {"start": f.period.start, "end": f.period.end, "prev_start": prev.start, "prev_end": prev.end, "category": f.category}

    def _month_params(self, f: Filters) -> dict[str, Any]:
        return {**self._params(f), "first_month": f.period.start.replace(day=1)}

    def has_previous(self, f: Filters) -> bool:
        return f.period.previous(f.compare).start >= self.bounds().start

    def describe(self, f: Filters) -> Row:
        prev = f.period.previous(f.compare)
        ok = self.has_previous(f)
        return {"start": f.period.start.isoformat(), "end": f.period.end.isoformat(), "comparison": f.compare,
                "previous_start": prev.start.isoformat() if ok else None, "previous_end": prev.end.isoformat() if ok else None,
                "note": None if ok else "No complete comparison period in the data, so growth is not available."}

    def _with_growth(self, f: Filters, rows: list[Row]) -> list[Row]:
        ok = self.has_previous(f)
        for r in rows:
            if not ok:
                r["previous_revenue_usd"] = None
            r["change_usd"] = tidy(r["revenue_usd"] - r["previous_revenue_usd"]) if ok else None
            r["growth"] = tidy(growth(r["revenue_usd"], r["previous_revenue_usd"]))
        return rows

    # ---- sales ----------------------------------------------------------------------------
    def reference(self, p: Principal) -> Row:
        b = self.bounds()
        markets = self._run(p, Perm.SALES, f"SELECT market_id, market_name, region FROM analytics.dim_market WHERE {SCOPE} ORDER BY market_name", {})
        cats = self._run(p, Perm.SALES, f"SELECT DISTINCT category FROM analytics.v_product_sales_trends WHERE {SCOPE} ORDER BY category", {})
        return {"first_date": b.start.isoformat(), "last_date": b.end.isoformat(), "markets": markets, "categories": [c["category"] for c in cats]}

    def summary(self, p: Principal, f: Filters) -> Row:
        sql = f"""SELECT {_sum('revenue_usd', CUR)} AS revenue_usd, {_sum('revenue_usd', PREV)} AS previous_revenue_usd,
          {_sum('gross_sales_usd', CUR)} AS gross_sales_usd, {_sum('discount_usd', CUR)} AS discount_usd, {_sum('margin_usd', CUR)} AS margin_usd,
          {_sum('units', CUR)} AS units, {_sum('units', PREV)} AS previous_units, COUNTIF({CUR}) AS transactions,
          COUNT(DISTINCT CASE WHEN {CUR} THEN account_id END) AS active_accounts, COUNT(DISTINCT CASE WHEN {PREV} THEN account_id END) AS previous_active_accounts
        FROM analytics.v_sales_enriched WHERE ({CUR} OR {PREV}) AND {SCOPE} AND {CATEGORY}"""
        r = self._run(p, Perm.SALES, sql, self._params(f), f.markets)[0]
        r = {k: v or 0 for k, v in r.items()}
        r = self._with_growth(f, [r])[0]
        if not self.has_previous(f):
            r["previous_units"] = r["previous_active_accounts"] = None
        r["units_growth"] = tidy(growth(r["units"], r["previous_units"]))
        r["discount_rate"] = tidy(ratio(r["discount_usd"], r["gross_sales_usd"]))
        r["average_selling_price_usd"] = tidy(ratio(r["revenue_usd"], r["units"]))
        if "margin_usd" in r:
            r["margin_rate"] = tidy(ratio(r["margin_usd"], r["revenue_usd"]))
        r["target_revenue_usd"] = r["target_attainment"] = None
        if f.period.whole_months:  # targets are monthly, so a part-month period has none
            t = self._run(p, Perm.SALES, f"""SELECT SUM(target_revenue_usd) AS target FROM analytics.fact_sales_targets
              WHERE target_month BETWEEN @start AND @end AND {SCOPE} AND {CATEGORY}""", self._params(f), f.markets)[0]["target"]
            r["target_revenue_usd"], r["target_attainment"] = t, tidy(ratio(r["revenue_usd"], t))
        return {"period": self.describe(f), **r}

    def monthly(self, p: Principal, f: Filters) -> list[Row]:
        rows = self._run(p, Perm.SALES, f"""SELECT sale_month, SUM(revenue_usd) AS revenue_usd, SUM(target_revenue_usd) AS target_revenue_usd
          FROM analytics.v_budget_vs_actual WHERE {SCOPE} AND {CATEGORY} AND sale_month BETWEEN @lo AND @end GROUP BY sale_month ORDER BY sale_month""",
                         {**self._params(f), "lo": self.bounds().start.replace(day=1)}, f.markets)
        by = {r["sale_month"]: r["revenue_usd"] for r in rows}
        last = None
        for r in rows:
            d = date.fromisoformat(r["sale_month"])
            r["same_month_last_year_usd"] = by.get(d.replace(year=d.year - 1).isoformat())
            r["growth_mom"], last = tidy(growth(r["revenue_usd"], last)), r["revenue_usd"]
            r["growth_yoy"] = tidy(growth(r["revenue_usd"], r["same_month_last_year_usd"]))
        return [r for r in rows if r["sale_month"] >= f.period.start.replace(day=1).isoformat()]

    def markets(self, p: Principal, f: Filters) -> list[Row]:
        rows = self._run(p, Perm.SALES, f"""SELECT market_id, market_name, region, {_sum('revenue_usd', CUR)} AS revenue_usd, {_sum('revenue_usd', PREV)} AS previous_revenue_usd,
          {_sum('units', CUR)} AS units, {_sum('margin_usd', CUR)} AS margin_usd FROM analytics.v_sales_enriched
          WHERE ({CUR} OR {PREV}) AND {SCOPE} AND {CATEGORY} GROUP BY market_id, market_name, region ORDER BY revenue_usd DESC""", self._params(f), f.markets)
        targets: dict[str, float] = {}
        if f.period.whole_months:
            targets = {r["market_id"]: r["target"] for r in self._run(p, Perm.SALES, f"""SELECT market_id, SUM(target_revenue_usd) AS target FROM analytics.fact_sales_targets
              WHERE target_month BETWEEN @start AND @end AND {SCOPE} AND {CATEGORY} GROUP BY market_id""", self._params(f), f.markets)}
        total = sum(r["revenue_usd"] for r in rows)
        for r in self._with_growth(f, rows):
            r["share"] = tidy(ratio(r["revenue_usd"], total))
            r["target_attainment"] = tidy(ratio(r["revenue_usd"], targets.get(r["market_id"])))
            if "margin_usd" in r:
                r["margin_rate"] = tidy(ratio(r["margin_usd"], r["revenue_usd"]))
        return rows

    def market_trend(self, p: Principal, f: Filters) -> list[Row]:
        return self._run(p, Perm.SALES, f"""SELECT sale_month, market_id, market_name, SUM(revenue_usd) AS revenue_usd FROM analytics.v_budget_vs_actual
          WHERE sale_month BETWEEN @start AND @end AND {SCOPE} AND {CATEGORY} GROUP BY sale_month, market_id, market_name ORDER BY sale_month, market_id""",
                         {**self._params(f), "start": f.period.start.replace(day=1)}, f.markets)

    def distributors(self, p: Principal, f: Filters) -> list[Row]:
        """A distributor is flagged when it trails its own market's growth by 10 points or more."""
        rows = self._run(p, Perm.SALES, f"""SELECT distributor_id, distributor_name, market_id, {_sum('revenue_usd', CUR)} AS revenue_usd, {_sum('revenue_usd', PREV)} AS previous_revenue_usd
          FROM analytics.v_sales_enriched WHERE ({CUR} OR {PREV}) AND {SCOPE} AND {CATEGORY} GROUP BY distributor_id, distributor_name, market_id""", self._params(f), f.markets)
        market = {m["market_id"]: m["growth"] for m in self.markets(p, f)}
        for r in self._with_growth(f, rows):
            r["market_growth"] = market.get(r["market_id"])
            r["gap_to_market"] = tidy(r["growth"] - r["market_growth"]) if r["growth"] is not None and r["market_growth"] is not None else None
            r["underperforming"] = r["gap_to_market"] is not None and r["gap_to_market"] <= -0.10
        return sorted(rows, key=lambda r: (r["gap_to_market"] is None, r["gap_to_market"] or 0))

    # ---- accounts -------------------------------------------------------------------------
    def accounts(self, p: Principal, f: Filters, order: str = "revenue", limit: int = 20) -> list[Row]:
        sort = {"revenue": "revenue_usd DESC", "decline": "revenue_usd - previous_revenue_usd", "growth": "previous_revenue_usd - revenue_usd"}[order]
        if order != "revenue" and not self.has_previous(f):
            return []
        # Wrapped so the sort can use the aliases; account_id breaks ties for stable paging.
        rows = self._run(p, Perm.ACCOUNTS, f"""SELECT account_id, account_name, account_type, market_id, revenue_usd, previous_revenue_usd, units, margin_usd, gross_sales_usd, discount_usd FROM (
            SELECT account_id, account_name, account_type, market_id, {_sum('revenue_usd', CUR)} AS revenue_usd, {_sum('revenue_usd', PREV)} AS previous_revenue_usd,
              {_sum('units', CUR)} AS units, {_sum('margin_usd', CUR)} AS margin_usd, {_sum('gross_sales_usd', CUR)} AS gross_sales_usd, {_sum('discount_usd', CUR)} AS discount_usd
            FROM analytics.v_sales_enriched WHERE ({CUR} OR {PREV}) AND {SCOPE} AND {CATEGORY} GROUP BY account_id, account_name, account_type, market_id
          ) a ORDER BY {sort}, account_id LIMIT @n""", {**self._params(f), "n": limit}, f.markets)
        for r in self._with_growth(f, rows):
            r["discount_rate"] = tidy(ratio(r.pop("discount_usd"), r.pop("gross_sales_usd")))
        if order == "decline":
            rows = [r for r in rows if r["change_usd"] < 0]
        if order == "growth":
            rows = [r for r in rows if r["change_usd"] > 0]
        return rows

    def attention(self, p: Principal, f: Filters, limit: int = 15) -> list[Row]:
        """Accounts that need a conversation, with the rule that flagged them."""
        out = []
        deep = {r["account_id"] for r in self.discount_outliers(p, f, 1000)}
        for r in self.accounts(p, f, "revenue", 1000):
            reasons = []
            if r["growth"] is not None and r["growth"] <= -0.20 and (r["previous_revenue_usd"] or 0) >= 10_000:
                reasons.append("Revenue down 20% or more")
            if r["account_id"] in deep:
                reasons.append("Unusually deep discounts")
            if reasons:
                out.append({**r, "reasons": reasons})
        return sorted(out, key=lambda r: ("Unusually deep discounts" not in r["reasons"], r["change_usd"] or 0))[:limit]

    def account_trend(self, p: Principal, account_id: str) -> list[Row]:
        return self._run(p, Perm.ACCOUNTS, f"""SELECT sale_month, account_id, account_name, market_id, revenue_usd, units, growth_yoy FROM analytics.v_account_performance
          WHERE account_id = @account AND {SCOPE} ORDER BY sale_month""", {"account": account_id.upper()})

    # ---- products and pricing -------------------------------------------------------------
    def products(self, p: Principal, f: Filters, limit: int = 20, order: str = "revenue") -> list[Row]:
        sort = {"revenue": "revenue_usd DESC", "decline": "revenue_usd - previous_revenue_usd", "growth": "previous_revenue_usd - revenue_usd"}[order]
        if order != "revenue" and not self.has_previous(f):
            return []
        rows = self._run(p, Perm.PRODUCTS, f"""SELECT product_id, product_name, category, brand, revenue_usd, previous_revenue_usd, units, margin_usd, gross_sales_usd, discount_usd FROM (
            SELECT product_id, product_name, category, brand, {_sum('revenue_usd', CUR)} AS revenue_usd, {_sum('revenue_usd', PREV)} AS previous_revenue_usd,
              {_sum('units', CUR)} AS units, {_sum('margin_usd', CUR)} AS margin_usd, {_sum('gross_sales_usd', CUR)} AS gross_sales_usd, {_sum('discount_usd', CUR)} AS discount_usd
            FROM analytics.v_sales_enriched WHERE ({CUR} OR {PREV}) AND {SCOPE} AND {CATEGORY} GROUP BY product_id, product_name, category, brand
          ) a ORDER BY {sort}, product_id LIMIT @n""", {**self._params(f), "n": limit}, f.markets)
        return self._product_ratios(f, rows)

    def _product_ratios(self, f: Filters, rows: list[Row]) -> list[Row]:
        for r in self._with_growth(f, rows):
            r["discount_rate"] = tidy(ratio(r.pop("discount_usd"), r.pop("gross_sales_usd")))
            r["average_selling_price_usd"] = tidy(ratio(r["revenue_usd"], r["units"]))
            if "margin_usd" in r:
                r["margin_rate"] = tidy(ratio(r["margin_usd"], r["revenue_usd"]))
        return rows

    def categories(self, p: Principal, f: Filters) -> list[Row]:
        return self._product_ratios(f, self._run(p, Perm.PRODUCTS, f"""SELECT category, {_sum('revenue_usd', CUR)} AS revenue_usd, {_sum('revenue_usd', PREV)} AS previous_revenue_usd,
          {_sum('units', CUR)} AS units, {_sum('margin_usd', CUR)} AS margin_usd, {_sum('gross_sales_usd', CUR)} AS gross_sales_usd, {_sum('discount_usd', CUR)} AS discount_usd
          FROM analytics.v_sales_enriched WHERE ({CUR} OR {PREV}) AND {SCOPE} AND {CATEGORY} GROUP BY category ORDER BY revenue_usd DESC""", self._params(f), f.markets))

    def product_months(self, p: Principal, f: Filters) -> list[Row]:
        """Units and average selling price by month, for the months the period touches."""
        return self._run(p, Perm.PRODUCTS, f"""SELECT sale_month, SUM(revenue_usd) AS revenue_usd, SUM(units) AS units, SAFE_DIVIDE(SUM(revenue_usd), SUM(units)) AS average_selling_price_usd
          FROM analytics.v_product_sales_trends WHERE sale_month BETWEEN @first_month AND @end AND {SCOPE} AND {CATEGORY} GROUP BY sale_month ORDER BY sale_month""",
                         self._month_params(f), f.markets)

    def price_changes(self, p: Principal, f: Filters, limit: int = 20) -> list[Row]:
        """Largest list-price changes that took effect inside the period."""
        return self._run(p, Perm.PRODUCTS, f"""SELECT product_id, product_name, category, market_id, effective_from, previous_price_local, list_price_local, currency_code, price_change
          FROM analytics.v_price_changes WHERE effective_from BETWEEN @start AND @end AND {SCOPE} AND {CATEGORY} ORDER BY ABS(price_change) DESC, product_id, market_id LIMIT @n""",
                         {**self._params(f), "n": limit}, f.markets)

    def price_anomalies(self, p: Principal, f: Filters, limit: int = 20) -> list[Row]:
        """Products invoiced 10% or more away from list price. Judged month by month (three sales or more), so a
        short episode is not averaged away inside a long period."""
        return self._run(p, Perm.PRODUCTS, f"""SELECT product_id, product_name, category, market_id, COUNT(*) AS months_flagged, MIN(sale_month) AS first_month, MAX(sale_month) AS last_month,
            SUM(transactions) AS transactions, SUM(revenue_usd) AS revenue_usd, SAFE_DIVIDE(SUM(average_invoice_price_usd * units), SUM(units)) AS invoice_price_usd,
            SAFE_DIVIDE(SUM(average_list_price_usd * units), SUM(units)) AS list_price_usd,
            SAFE_DIVIDE(SUM(average_invoice_price_usd * units), SUM(average_list_price_usd * units)) AS price_to_list, SAFE_DIVIDE(SUM(margin_rate * revenue_usd), SUM(revenue_usd)) AS margin_rate
          FROM analytics.v_pricing_discounts
          WHERE sale_month BETWEEN @first_month AND @end AND {SCOPE} AND {CATEGORY} AND transactions >= 3 AND ABS(price_to_list - 1) >= 0.10
          GROUP BY product_id, product_name, category, market_id ORDER BY revenue_usd DESC, product_id LIMIT @n""", {**self._month_params(f), "n": limit}, f.markets)

    def discount_outliers(self, p: Principal, f: Filters, limit: int = 20) -> list[Row]:
        """Accounts that, in at least one month (three sales or more), averaged a discount of 25% or more and at least twice their market's average."""
        return self._run(p, Perm.ACCOUNTS, f"""SELECT account_id, account_name, market_id, COUNT(*) AS months_flagged, MIN(sale_month) AS first_month, MAX(sale_month) AS last_month,
            SUM(transactions) AS transactions, SUM(revenue_usd) AS revenue_usd, SAFE_DIVIDE(SUM(discount_usd), SUM(gross_usd)) AS discount_rate,
            AVG(market_discount_rate) AS market_discount_rate, SAFE_DIVIDE(SUM(margin_usd), SUM(revenue_usd)) AS margin_rate
          FROM (
            SELECT account_id, account_name, market_id, sale_month, COUNT(*) AS transactions, SUM(revenue_usd) AS revenue_usd, SUM(discount_usd) AS discount_usd,
              SUM(gross_sales_usd) AS gross_usd, SUM(margin_usd) AS margin_usd,
              SAFE_DIVIDE(SUM(SUM(discount_usd)) OVER (PARTITION BY market_id, sale_month), SUM(SUM(gross_sales_usd)) OVER (PARTITION BY market_id, sale_month)) AS market_discount_rate
            FROM analytics.v_sales_enriched WHERE sale_date BETWEEN @first_month AND @end AND {SCOPE} AND {CATEGORY} GROUP BY account_id, account_name, market_id, sale_month
          ) a WHERE transactions >= 3 AND discount_usd >= 0.25 * gross_usd AND discount_usd >= 2 * market_discount_rate * gross_usd
          GROUP BY account_id, account_name, market_id ORDER BY discount_rate DESC, account_id LIMIT @n""", {**self._month_params(f), "n": limit}, f.markets)

    def promotions(self, p: Principal, f: Filters, limit: int = 20, order: str = "recent") -> list[Row]:
        sort = {"recent": "start_date DESC", "best": "revenue_uplift DESC", "worst": "revenue_uplift"}[order]
        return self._run(p, Perm.SALES, f"""SELECT promotion_id, promotion_name, market_id, category, start_date, end_date, discount_pct, spend_usd, promo_revenue_usd,
            baseline_daily_revenue_usd, promo_daily_revenue_usd, revenue_uplift, unit_uplift, incremental_revenue_usd, net_margin_impact_usd
          FROM analytics.v_promotional_performance WHERE start_date BETWEEN @start AND @end AND {SCOPE} AND {CATEGORY} ORDER BY {sort}, promotion_id LIMIT @n""",
                         {**self._params(f), "n": limit}, f.markets)

    def promotion_summary(self, p: Principal, f: Filters) -> Row:
        r = self._run(p, Perm.SALES, f"""SELECT COUNT(*) AS promotions, COUNTIF(revenue_uplift > 0) AS promotions_with_positive_uplift, SUM(spend_usd) AS spend_usd,
            SUM(incremental_revenue_usd) AS incremental_revenue_usd, SUM(net_margin_impact_usd) AS net_margin_impact_usd,
            SAFE_DIVIDE(SUM(promo_daily_revenue_usd * duration_days), SUM(baseline_daily_revenue_usd * duration_days)) - 1 AS overall_uplift
          FROM analytics.v_promotional_performance WHERE start_date BETWEEN @start AND @end AND {SCOPE} AND {CATEGORY}""", self._params(f), f.markets)[0]
        r["method"] = "Uplift compares average daily revenue during the promotion with the 28 days before it. It shows association, not proof of cause."
        return r


def default_filters(bounds: Period, months: int = 12) -> Filters:
    """The latest complete months."""
    from core.periods import add_months

    end = bounds.end if bounds.end == month_end(bounds.end) else month_end(add_months(bounds.end, -1))
    return Filters(Period(add_months(end.replace(day=1), -(months - 1)), end))
