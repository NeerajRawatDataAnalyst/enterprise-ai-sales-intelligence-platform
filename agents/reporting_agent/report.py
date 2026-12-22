"""Weekly report. Code collects the facts, finds the variances and builds every table; the model only writes commentary."""
from __future__ import annotations

import html
import io
import json
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pandas as pd

from agents.formatting import money, pct, table
from agents.grounding import Grounding, check
from agents.reporting_agent.agent import REPORTING_AGENT
from agents.runtime import AgentError, AgentService, Recorder
from core.engine import Engine
from core.periods import Period
from core.rbac import Forbidden, Principal

NOTICE = "Portfolio demonstration. All figures come from synthetic data."
GROWTH_FLAG, SHARE_FLAG = 0.10, 0.01


@dataclass
class Report:
    report_id: str
    title: str
    period: Period
    mode: str
    markdown: str
    facts: dict[str, Any]
    grounding: Grounding
    usage: dict[str, int]


def latest_week(bounds: Period) -> Period:
    sunday = bounds.end - timedelta(days=(bounds.end.weekday() + 1) % 7)
    return Period(sunday - timedelta(days=6), sunday)


async def collect(rec: Recorder, week: Period) -> dict[str, Any]:
    async def get(tool: str, start: date, end: date, **kw: Any) -> dict[str, Any]:
        res = await rec.call(tool, {"start_date": start.isoformat(), "end_date": end.isoformat(), **kw})
        if res.is_error:
            raise AgentError(f"The report could not be built: {res.data['error']}")
        return res.data

    month_ago = week.end - timedelta(days=27)  # accounts are compared over four weeks because one week is too noisy
    return {
        "week_vs_prior": (await get("get_sales_summary", week.start, week.end, compare="prior"))["summary"],
        "week_vs_last_year": (await get("get_sales_summary", week.start, week.end, compare="yoy"))["summary"],
        "markets": (await get("get_market_performance", week.start, week.end, compare="prior"))["markets"],
        "categories": (await get("get_product_performance", week.start, week.end, compare="prior", view="categories"))["categories"],
        "accounts_down_4_weeks": (await get("get_account_performance", month_ago, week.end, compare="prior", view="declining", limit=5))["accounts"],
        "accounts_up_4_weeks": (await get("get_account_performance", month_ago, week.end, compare="prior", view="growing", limit=5))["accounts"],
        "promotions_started_4_weeks": (await get("get_promotion_analysis", month_ago, week.end, limit=5))["promotions"],
    }


def variances(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """Significant = moved 10% or more, and by at least 1% of last week's total revenue."""
    floor = SHARE_FLAG * (facts["week_vs_prior"]["previous_revenue_usd"] or 0)
    out = [{"kind": kind, "name": r[key], "change_usd": r["change_usd"], "growth": r["growth"]}
           for kind, key, rows in (("Market", "market_name", facts["markets"]), ("Category", "category", facts["categories"])) for r in rows
           if r["growth"] is not None and abs(r["growth"]) >= GROWTH_FLAG and abs(r["change_usd"]) >= floor]
    return sorted(out, key=lambda v: -abs(v["change_usd"]))


def offline_commentary(f: dict[str, Any]) -> str:
    s, y, v = f["week_vs_prior"], f["week_vs_last_year"], f["variances"]
    parts = [f"Revenue for the week was {money(s['revenue_usd'])}, {pct(s['growth'], True)} on the week before" + (f" and {pct(y['growth'], True)} on the same week last year." if y["growth"] is not None else ".")]
    if v:
        parts.append(f"The largest movement was in {v[0]['name']}: {money(v[0]['change_usd'])} ({pct(v[0]['growth'], True)}). One week is not a trend; check whether it continues.")
    if f["accounts_down_4_weeks"]:
        a = f["accounts_down_4_weeks"][0]
        parts.append(f"Over four weeks, {a['account_name']} fell furthest, by {money(abs(a['change_usd']))}. Worth a call from the account manager.")
    return "\n\n".join(parts)


def render(title: str, week: Period, commentary: str, f: dict[str, Any], mode: str, g: Grounding) -> str:
    s, y = f["week_vs_prior"], f["week_vs_last_year"]
    origin = "written by Claude from the figures below" if mode == "claude" else "produced from a template in offline mode; no AI model was used"
    parts = [f"# {title}", f"*{week.start:%d %B %Y} to {week.end:%d %B %Y}. {NOTICE}*", "## Commentary", commentary, f"*Commentary {origin}.*"]
    if not g.ok:
        parts.append(f"> Check before use: these figures in the commentary were not found in the report data: {', '.join(g.unsupported)}.")
    parts += ["## Headline figures", table(["Measure", "This week", "Previous week", "Change", "Against last year"], [
        ["Revenue", money(s["revenue_usd"]), money(s["previous_revenue_usd"]), pct(s["growth"], True), pct(y["growth"], True)],
        ["Units", f"{s['units']:,}", f"{s['previous_units'] or 0:,}", pct(s["units_growth"], True), pct(y["units_growth"], True)],
        ["Active accounts", s["active_accounts"], s["previous_active_accounts"], "", ""], ["Discount rate", pct(s["discount_rate"]), "", "", ""]])]
    parts += ["## Significant variances", table(["Area", "Name", "Change", "Growth"], [[v["kind"], v["name"], money(v["change_usd"]), pct(v["growth"], True)] for v in f["variances"]]) if f["variances"]
              else "Nothing moved by 10% or more and by at least 1% of total revenue."]

    def growth_table(rows: list[dict[str, Any]], key: str, head: str) -> str:
        return table([head, "Revenue", "Change", "Growth"], [[r[key], money(r["revenue_usd"]), money(r["change_usd"]), pct(r["growth"], True)] for r in rows]) if rows else "None."

    parts += ["## Markets", growth_table(f["markets"], "market_name", "Market"), "## Accounts down most, last four weeks", growth_table(f["accounts_down_4_weeks"], "account_name", "Account"),
              "## Accounts up most, last four weeks", growth_table(f["accounts_up_4_weeks"], "account_name", "Account")]
    return "\n\n".join(parts) + "\n"


async def generate(service: AgentService, principal: Principal, week: Period | None = None) -> Report:
    principal.require(REPORTING_AGENT.permission)
    bounds = service.gateway.repo.bounds()
    week = week or latest_week(bounds)
    if week.start < bounds.start or week.end > bounds.end:
        raise ValueError(f"the week must fall between {bounds.start} and {bounds.end}")
    async with service.gateway.session(principal, REPORTING_AGENT.tools) as session:
        rec = Recorder(session)
        facts = await collect(rec, week)
    facts["variances"] = variances(facts)
    usage: dict[str, int] = {}
    if service.claude:
        ask = ("Write the commentary section of the weekly sales report from the data below: three short paragraphs covering the headline, the significant variances, and what needs management attention. "
               "The report prints the tables itself, so do not repeat them and do not add headings.\n\n<report_data>" + json.dumps(facts, default=str) + "</report_data>")
        text, _, g = await service.claude.grounded(REPORTING_AGENT.system, [{"role": "user", "content": ask}], [], None, [facts], "", usage)
    else:
        text = offline_commentary(facts)
        g = check(text, [facts])
    title = f"Weekly sales summary, week ending {week.end:%d %B %Y}"
    return Report(uuid.uuid4().hex, title, week, service.mode, render(title, week, text, facts, service.mode, g), facts, g, usage)


class ReportStore:
    _COLS = "report_id, title, period_start, period_end, created_by, scope, created_at, mode"

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def save(self, r: Report, p: Principal) -> None:
        self.engine.append("ops.reports", {"report_id": r.report_id, "title": r.title, "period_start": r.period.start, "period_end": r.period.end, "created_by": p.email,
                                           "scope": "*" if p.markets is None else ",".join(p.markets), "created_at": datetime.now(UTC), "mode": r.mode,
                                           "body_markdown": r.markdown, "facts_json": json.dumps(r.facts, default=str)})

    @staticmethod
    def _visible(row: dict[str, Any], p: Principal) -> bool:
        """A report may be read only by someone who could see all the data inside it."""
        return p.markets is None or (row["scope"] != "*" and set(row["scope"].split(",")) <= set(p.markets))

    def list(self, p: Principal) -> list[dict[str, Any]]:
        p.require(REPORTING_AGENT.permission)
        rows = self.engine.query(f"SELECT {self._COLS} FROM ops.reports ORDER BY created_at DESC LIMIT 100")
        return [r for r in rows if self._visible(r, p)]

    def get(self, report_id: str, p: Principal) -> dict[str, Any]:
        p.require(REPORTING_AGENT.permission)
        rows = self.engine.query(f"SELECT {self._COLS}, body_markdown, facts_json FROM ops.reports WHERE report_id = @id", {"id": report_id})
        if not rows:
            raise LookupError("report not found")
        if not self._visible(rows[0], p):
            raise Forbidden("this report covers markets outside your scope")
        return rows[0]


def to_html(title: str, markdown: str) -> str:
    """Small converter for the subset render() emits. Everything is escaped first, so model text cannot inject markup."""
    out, rows = [], []

    def inline(t: str) -> str:
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(t))
        return re.sub(r"\*(.+?)\*", r"<em>\1</em>", t)

    def flush() -> None:
        if rows:
            head, *body = rows
            out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body) + "</tbody></table>")
            rows.clear()

    for line in markdown.splitlines():
        if line.startswith("|"):
            if not re.fullmatch(r"\|(\s*:?-+:?\s*\|)+", line):
                rows.append([c.strip() for c in line.strip("|").split("|")])
            continue
        flush()
        if m := re.match(r"(#{1,3}) (.+)", line):
            out.append(f"<h{len(m[1])}>{inline(m[2])}</h{len(m[1])}>")
        elif line.startswith("> "):
            out.append(f"<blockquote>{inline(line[2:])}</blockquote>")
        elif line.startswith(("- ", "* ")):
            out.append(f"<p>&bull; {inline(line[2:])}</p>")
        elif line.strip():
            out.append(f"<p>{inline(line)}</p>")
    flush()
    css = "body{font:15px/1.5 'Segoe UI',system-ui,sans-serif;max-width:820px;margin:40px auto;padding:0 20px;color:#191919}table{border-collapse:collapse;width:100%;margin:12px 0}th,td{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left}blockquote{border-left:3px solid #dc3c3d;margin:12px 0;padding:4px 12px}"
    return f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>{css}</style></head><body>{''.join(out)}</body></html>"


def to_xlsx(facts: dict[str, Any]) -> bytes:
    def safe(v: Any) -> Any:  # a leading = + - @ in text would run as a formula
        return "'" + v if isinstance(v, str) and v[:1] in "=+-@" else ", ".join(v) if isinstance(v, list) else v

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xl:
        head = [{"comparison": k, **{a: b for a, b in facts[k].items() if a != "period"}} for k in ("week_vs_prior", "week_vs_last_year")]
        for sheet, rows in {"Headline": head, "Variances": facts["variances"], "Markets": facts["markets"], "Categories": facts["categories"], "Accounts down": facts["accounts_down_4_weeks"],
                            "Accounts up": facts["accounts_up_4_weeks"], "Promotions": facts["promotions_started_4_weeks"]}.items():
            pd.DataFrame([{k: safe(v) for k, v in r.items()} for r in rows]).to_excel(xl, sheet_name=sheet, index=False)
    return buf.getvalue()
