const DASH = "–";
type N = number | null | undefined;
const sign = (v: number) => (v < 0 ? "−" : "");

export function money(v: N, compact = true): string {
  if (v == null) return DASH;
  const a = Math.abs(v);
  if (compact && a >= 999_500) return `${sign(v)}$${(a / 1e6).toFixed(2)}M`;
  if (compact && a >= 1000) return `${sign(v)}$${(a / 1000).toFixed(a >= 100_000 ? 0 : 1)}K`;
  return `${sign(v)}$${a.toLocaleString("en-US", { minimumFractionDigits: a < 1000 ? 2 : 0, maximumFractionDigits: a < 1000 ? 2 : 0 })}`;
}
export const num = (v: N) => (v == null ? DASH : v.toLocaleString("en-US"));
export const pct = (v: N, signed = false) => (v == null ? DASH : `${signed && v > 0 ? "+" : sign(v)}${Math.abs(v * 100).toFixed(1)}%`);
export const axisMoney = (v: number) => (v === 0 ? "$0" : Math.abs(v) >= 1e6 ? `$${+(v / 1e6).toFixed(1)}M` : `$${+(v / 1000).toFixed(1)}K`);
const at = (d: string) => new Date(d.length === 10 ? `${d}T00:00:00Z` : d);
export const month = (d: string) => at(d).toLocaleDateString("en-GB", { month: "short", year: "2-digit", timeZone: "UTC" });
export const day = (d: string | null) => (d ? at(d).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : DASH);
export const time = (d: string | null) => (d ? at(d).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : DASH);
export const words = (s: string) => { const t = s.replaceAll("_", " ").toLowerCase(); return t.charAt(0).toUpperCase() + t.slice(1); };
