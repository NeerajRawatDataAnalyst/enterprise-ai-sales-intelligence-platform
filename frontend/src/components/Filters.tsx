import { useSearchParams } from "react-router-dom";
import { useApi } from "../api";
import { day } from "../format";
import type { FilterOptions, PeriodInfo } from "../types";
import { Problem } from "./ui";

const KEYS = ["start", "end", "compare", "market", "category"] as const;
const iso = (y: number, m: number, d: number) => new Date(Date.UTC(y, m, d)).toISOString().slice(0, 10);

/** Whole-month presets, counted back from the last date in the data rather than from today. */
export function presets(last: string): Record<string, { name: string; start: string; end: string }> {
  const d = new Date(`${last}T00:00:00Z`);
  const y = d.getUTCFullYear();
  const m = d.getUTCDate() === new Date(Date.UTC(y, d.getUTCMonth() + 1, 0)).getUTCDate() ? d.getUTCMonth() : d.getUTCMonth() - 1;
  const end = iso(y, m + 1, 0);
  const q = Math.floor((m + 1) / 3) * 3; // months in complete quarters
  return {
    year: { name: "Last 12 months", start: iso(y, m - 11, 1), end }, quarter: { name: "Last complete quarter", start: iso(y, q - 3, 1), end: iso(y, q, 0) },
    ytd: { name: "Year to date", start: iso(y, 0, 1), end }, month: { name: "Last month", start: iso(y, m, 1), end },
  };
}

/** Filters live in the address bar, so a filtered view can be bookmarked and survives navigation. */
export function useFilterQuery(): string {
  const [params] = useSearchParams();
  const q = new URLSearchParams();
  for (const k of KEYS) { const v = params.get(k); if (v) q.set(k, v); }
  const s = q.toString();
  return s ? `?${s}` : "";
}

export function Filters({ period }: { period?: PeriodInfo }) {
  const options = useApi<FilterOptions>("/filters");
  const [params, setParams] = useSearchParams();
  const set = (values: Record<string, string>) => setParams((prev) => {
    const next = new URLSearchParams(prev);
    for (const [k, v] of Object.entries(values)) { if (v) next.set(k, v); else next.delete(k); }
    return next;
  }, { replace: true });
  if (options.error) return <Problem message={options.error} retry={options.reload} />;
  const o = options.data;
  if (!o) return <div className="filters" aria-busy />;
  const list = presets(o.last_date);
  const start = params.get("start") || list.year!.start, end = params.get("end") || list.year!.end;
  const active = Object.entries(list).find(([, p]) => p.start === start && p.end === end)?.[0] ?? "custom";
  const choose = (key: string) => { const p = list[key]; if (p) set({ start: p.start, end: p.end }); };
  return (
    <div className="filters" role="group" aria-label="Filters">
      <label>Period<select value={active} onChange={(e) => choose(e.target.value)}>{Object.entries(list).map(([k, p]) => <option key={k} value={k}>{p.name}</option>)}{active === "custom" && <option value="custom">Custom</option>}</select></label>
      <label>From<input type="date" value={start} min={o.first_date} max={end} onChange={(e) => e.target.value && set({ start: e.target.value, end })} /></label>
      <label>To<input type="date" value={end} min={start} max={o.last_date} onChange={(e) => e.target.value && set({ start, end: e.target.value })} /></label>
      <label>Compare with<select value={params.get("compare") ?? "yoy"} onChange={(e) => set({ compare: e.target.value })}><option value="yoy">Same period last year</option><option value="prior">Previous period</option></select></label>
      <label>Market<select value={params.get("market") ?? ""} onChange={(e) => set({ market: e.target.value })}><option value="">{o.markets.length > 1 ? "All my markets" : "My market"}</option>{o.markets.map((m) => <option key={m.market_id} value={m.market_id}>{m.market_name}</option>)}</select></label>
      <label>Category<select value={params.get("category") ?? ""} onChange={(e) => set({ category: e.target.value })}><option value="">All categories</option>{o.categories.map((c) => <option key={c}>{c}</option>)}</select></label>
      {period && <p className="muted">{period.note ?? <>Compared with<br />{day(period.previous_start)} to {day(period.previous_end)}</>}</p>}
    </div>
  );
}
