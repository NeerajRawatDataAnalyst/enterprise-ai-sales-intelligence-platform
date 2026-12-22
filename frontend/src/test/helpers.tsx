import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import App from "../App";

type Reply = unknown | ((init: RequestInit, url: string) => unknown);
export class Status { constructor(public code: number, public detail: string) {} }

/** A stand-in for the API. Longest matching path wins. */
export function mockApi(routes: Record<string, Reply>) {
  const calls: { url: string; init: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    calls.push({ url, init });
    const path = url.replace("/api", "").split("?")[0]!;
    const key = Object.keys(routes).filter((k) => path === k || path.startsWith(k + "/")).sort((a, b) => b.length - a.length)[0];
    let r: unknown = key ? routes[key] : new Status(404, `no mock for ${path}`);
    if (typeof r === "function") r = (r as (i: RequestInit, u: string) => unknown)(init, url);
    const [code, body] = r instanceof Status ? [r.code, { detail: r.detail }] : [200, r];
    return new Response(JSON.stringify(body), { status: code, headers: { "Content-Type": "application/json" } });
  }));
  return calls;
}

const PERMS = {
  administrator: ["dashboard:executive", "analytics:sales", "analytics:accounts", "analytics:products", "data:margin", "ai:sales", "ai:reporting", "ai:pricing", "data:upload", "pipeline:view", "admin:manage"],
  analyst: ["analytics:sales", "analytics:products", "ai:sales", "ai:pricing", "data:upload", "pipeline:view"],
};
export const me = (role: keyof typeof PERMS) => ({ email: `${role}@grdg.example`, name: "Test User", role, markets: null, permissions: PERMS[role], ai_mode: "offline" });

export const filters = { first_date: "2024-12-01", last_date: "2026-11-30", markets: [{ market_id: "US", market_name: "United States", region: "North America" }, { market_id: "GB", market_name: "United Kingdom", region: "Europe" }], categories: ["Snacks"] };
const growth = { revenue_usd: 1_240_000, previous_revenue_usd: 1_000_000, change_usd: 240_000, growth: 0.24 };
export const executive = {
  summary: { ...growth, period: { start: "2025-12-01", end: "2026-11-30", comparison: "yoy", previous_start: "2024-12-01", previous_end: "2025-11-30", note: null }, units: 5000, units_growth: -0.1, transactions: 10, active_accounts: 7, previous_active_accounts: 6, discount_rate: 0.06, average_selling_price_usd: 6.5, target_revenue_usd: 1_300_000, target_attainment: 0.954 },
  monthly: [{ sale_month: "2026-10-01", revenue_usd: 600_000, target_revenue_usd: 650_000, same_month_last_year_usd: 500_000, growth_mom: null, growth_yoy: 0.2 }, { sale_month: "2026-11-01", revenue_usd: 640_000, target_revenue_usd: 650_000, same_month_last_year_usd: 500_000, growth_mom: 0.067, growth_yoy: 0.28 }],
  markets: [{ ...growth, market_id: "US", market_name: "United States", region: "North America", units: 5000, share: 1, target_attainment: 0.954 }],
  top_products: [{ ...growth, product_id: "P1", product_name: "Test Crisps", category: "Snacks", brand: "B", units: 5000, discount_rate: 0.06, average_selling_price_usd: 6.5 }],
  categories: [{ ...growth, category: "Snacks", units: 5000, discount_rate: 0.06, average_selling_price_usd: 6.5 }],
  attention: [{ revenue_usd: 10, previous_revenue_usd: 20_000, change_usd: -19_990, growth: -0.9995, account_id: "A1", account_name: "Falling Foods", account_type: "Retail", market_id: "US", units: 1, discount_rate: 0, reasons: ["Revenue down 20% or more"] }],
};
export const open = (path = "/") => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
