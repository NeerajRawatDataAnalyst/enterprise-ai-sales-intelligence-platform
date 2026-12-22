"""Offline demonstration mode. This is NOT an AI model.

Without an Anthropic credential the platform still has to be demonstrable, so keyword rules pick a tool and
a template prints the result. It uses the same MCP tools, permissions and grounding check as Claude. Answers are
labelled as offline in the API and the interface.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from agents.formatting import money, pct, table
from agents.runtime import Recorder
from core.periods import Period, add_months, month_end

MARKETS = {"US": ("united states", "usa", "america"), "GB": ("united kingdom", "uk", "britain"), "DE": ("germany",), "FR": ("france",), "IN": ("india",),
           "AE": ("emirates", "uae"), "AU": ("australia",), "BR": ("brazil",)}
CATEGORIES = ("Beverages", "Snacks", "Personal Care", "Household", "Dairy & Chilled", "Health & Wellness")
HELP = ("Offline mode understands questions about total sales, markets, distributors, accounts, products, categories, pricing, discounts and promotions, "
        "for example \"Which market declined last quarter?\". Connect Claude for free-form questions.")


def period_args(q: str, bounds: Period) -> tuple[dict[str, Any], str]:
    """Dates for phrases such as 'last quarter', relative to the end of the data."""
    end = bounds.end if bounds.end == month_end(bounds.end) else month_end(add_months(bounds.end, -1))
    first = end.replace(day=1)

    def span(a: date, b: date) -> dict[str, Any]:
        return {"start_date": a.isoformat(), "end_date": b.isoformat()}

    if "week" in q:
        sunday = bounds.end - timedelta(days=(bounds.end.weekday() + 1) % 7)
        return {**span(sunday - timedelta(days=6), sunday), "compare": "prior"}, "the latest complete week"
    if "quarter" in q:
        while end.month % 3:
            end = month_end(add_months(end.replace(day=1), -1))
        return {**span(add_months(end.replace(day=1), -2), end), "compare": "prior"}, f"Q{end.month // 3} {end.year}"
    if "month" in q and "month over month" not in q and "month-over-month" not in q:
        return {**span(first, end), "compare": "prior"}, f"{end:%B %Y}"
    if m := re.search(r"\b(20\d\d)\b", q):
        y = int(m[1])
        a, b = max(date(y, 1, 1), bounds.start), min(date(y, 12, 31), end)
        if a <= b:
            return span(a, b), f"{a:%b %Y} to {b:%b %Y}"
    return {}, "the latest 12 months"


def _growth(rows: list[dict[str, Any]], name: str, n: int = 10) -> str:
    return table([name.replace("_name", "").capitalize(), "Revenue", "Change", "Growth"], [[r[name], money(r["revenue_usd"]), money(r["change_usd"]), pct(r["growth"], True)] for r in rows[:n]])


async def answer(agent: str, question: str, rec: Recorder, bounds: Period) -> str:
    q = question.lower()
    args, label = period_args(q, bounds)
    if found := [m for m, words in MARKETS.items() if any(re.search(rf"\b{w}\b", q) for w in words)]:
        args["markets"] = found
    if cat := next((c for c in CATEGORIES if c.lower() in q or c.split()[0].lower() in q), None):
        args["category"] = cat
    down = bool(re.search(r"declin|drop|fall|fell|losing|worst|down", q))
    up = bool(re.search(r"grow|gain|improv", q)) and not down
    n = int(m[1]) if (m := re.search(r"\btop (\d{1,2})\b", q)) else 10
    dated = {k: v for k, v in args.items() if k != "compare"}

    async def ask(tool: str, a: dict[str, Any]) -> dict[str, Any] | str:
        res = await rec.call(tool, a)
        return f"The data could not be retrieved. {res.data['error'].split(': ', 1)[-1]}" if res.is_error else res.data

    if re.search(r"promot|campaign", q):
        d = await ask("get_promotion_analysis", {**dated, "order": "worst" if down else "best" if re.search(r"best|top", q) else "recent", "limit": n})
        if isinstance(d, str):
            return d
        s = d["summary"]
        if not d["promotions"]:
            return f"No promotions started in {label}."
        return (f"{s['promotions_with_positive_uplift']} of {s['promotions']} promotions that started in {label} sold more per day than the 28 days before them. Overall daily revenue was {pct(s['overall_uplift'], True)} "
                f"against that baseline, on {money(s['spend_usd'])} of spend. This shows association, not proof of cause.\n\n"
                + table(["Promotion", "Market", "Discount", "Uplift", "Incremental revenue"], [[r["promotion_name"], r["market_id"], pct(r["discount_pct"]), pct(r["revenue_uplift"], True), money(r["incremental_revenue_usd"])] for r in d["promotions"]]))
    if re.search(r"pric|discount|margin", q) and agent != "reporting":
        if agent == "sales":
            return "Pricing questions belong to the Pricing & Promotion Agent. " + HELP
        d = await ask("get_pricing_changes", dated)
        if isinstance(d, str):
            return d
        odd, deep = d["invoice_price_anomalies"], d.get("discount_outliers")
        prices = [f"{len(odd)} product and market combinations were invoiced 10% or more away from list price in {label}."]
        if odd:
            prices.append(table(["Product", "Market", "Invoiced", "List", "Invoiced as % of list", "Sales"], [[r["product_name"], r["market_id"], f"${r['invoice_price_usd']:.2f}", f"${r['list_price_usd']:.2f}", pct(r["price_to_list"]), r["transactions"]] for r in odd]))
        if deep is None:
            discounts = [d["discount_outliers_note"]]
        else:
            discounts = [f"{len(deep)} accounts received unusually deep discounts in {label}."]
            if deep:
                discounts.append(table(["Account", "Market", "Discount", "Market average", "Margin"], [[r["account_name"], r["market_id"], pct(r["discount_rate"]), pct(r["market_discount_rate"]), pct(r.get("margin_rate"))] for r in deep]))
        out = discounts + prices if "discount" in q else prices + discounts
        out.append("To investigate: who approved these prices and discounts, and whether they were entered correctly.")
        return "\n\n".join(out)
    if re.search(r"distributor", q):
        d = await ask("get_market_performance", {**args, "include_distributors": True})
        if isinstance(d, str):
            return d
        weak = [r for r in d["distributors"] if r["underperforming"]]
        if not weak:
            return f"No distributor trails its market's growth by 10 points or more in {label}."
        return (f"{len(weak)} distributors trail their own market's growth by 10 points or more in {label}.\n\n"
                + table(["Distributor", "Market", "Revenue", "Growth", "Market growth"], [[r["distributor_name"], r["market_id"], money(r["revenue_usd"]), pct(r["growth"], True), pct(r["market_growth"], True)] for r in weak]))
    if re.search(r"account|customer|attention", q):
        view = "attention" if "attention" in q else "declining" if down else "growing" if up else "top"
        d = await ask("get_account_performance", {**args, "view": view, "limit": n})
        if isinstance(d, str):
            return d
        rows = d["accounts"]
        if not rows:
            return f"No accounts match that for {label}."
        lead = {"attention": f"{len(rows)} accounts are flagged for attention in {label}, starting with {rows[0]['account_name']} ({', '.join(rows[0].get('reasons', [])).lower()}).",
                "declining": f"{rows[0]['account_name']} fell the most in {label}, down {money(abs(rows[0]['change_usd'] or 0))} ({pct(rows[0]['growth'], True)}).",
                "growing": f"{rows[0]['account_name']} grew the most in {label}, up {money(rows[0]['change_usd'])} ({pct(rows[0]['growth'], True)}).",
                "top": f"{rows[0]['account_name']} is the largest account in {label}, with {money(rows[0]['revenue_usd'])}."}[view]
        return lead + "\n\n" + _growth(rows, "account_name", n)
    if re.search(r"product|categor|sku", q):
        view = "categories" if "categor" in q else "declining" if down else "growing" if up else "top"
        d = await ask("get_product_performance", {**args, "view": view, "limit": n})
        if isinstance(d, str):
            return d
        rows, name = (d["categories"], "category") if view == "categories" else (d["products"], "product_name")
        if not rows:
            return f"No products match that for {label}."
        return f"{rows[0][name]} leads this list for {label}, with revenue of {money(rows[0]['revenue_usd'])}.\n\n" + _growth(rows, name, n)
    if re.search(r"market|countr|region", q):
        d = await ask("get_market_performance", args)
        if isinstance(d, str):
            return d
        rows, basis = d["markets"], "the period before" if args.get("compare") == "prior" else "a year earlier"
        if down:
            fell = sorted((r for r in rows if (r["growth"] or 0) < 0), key=lambda r: r["growth"])
            if not fell:
                return f"No market declined in {label} against {basis}."
            return f"{fell[0]['market_name']} declined the most in {label}: {pct(fell[0]['growth'], True)} against {basis}.\n\n" + _growth(fell, "market_name")
        return f"{rows[0]['market_name']} generates the most revenue in {label}: {money(rows[0]['revenue_usd'])}, {pct(rows[0]['share'])} of the total. Growth is against {basis}.\n\n" + _growth(rows, "market_name")
    if re.search(r"sales|revenue|perform|doing|trend|summar|target|month|week|chang", q):
        d = await ask("get_sales_summary", args)
        if isinstance(d, str):
            return d
        s = d["summary"]
        target = f" Target attainment is {pct(s['target_attainment'])}." if s["target_attainment"] else ""
        return (f"Revenue in {label} was {money(s['revenue_usd'])}, {pct(s['growth'], True)} against the comparison period, from {s['transactions']:,} transactions and {s['active_accounts']} active accounts.{target}\n\n"
                + table(["Month", "Revenue", "Month over month", "Year over year"], [[r["sale_month"][:7], money(r["revenue_usd"]), pct(r["growth_mom"], True), pct(r["growth_yoy"], True)] for r in d["monthly"]]))
    return HELP
