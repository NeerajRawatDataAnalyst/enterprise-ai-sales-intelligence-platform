/** Pieces shared by the four dashboards. */
import { money, month, num, pct } from "../format";
import type { Account, CategoryRow, MarketRow, Month, Product, Summary } from "../types";
import { Bars, Trend } from "./charts";
import { Badge, Card, Delta, Table, Tile, type Column } from "./ui";

export const versus = (s: Summary) => (s.period.comparison === "yoy" ? "vs last year" : "vs previous period");

export function RevenueTile({ s }: { s: Summary }) {
  return <Tile hero label="Total revenue" value={money(s.revenue_usd)}><Delta value={s.growth} label={versus(s)} /></Tile>;
}
export function TargetTile({ s }: { s: Summary }) {
  return <Tile label="Target achievement" value={pct(s.target_attainment)}>{s.target_revenue_usd ? `Target ${money(s.target_revenue_usd)}` : "Targets cover whole months only"}</Tile>;
}

export function MonthlyCard({ rows }: { rows: Month[] }) {
  return (
    <Card wide title="Monthly revenue" note="Against target and the same month last year" table={
      <Table caption="Monthly revenue" rows={rows} rowKey={(r) => r.sale_month} columns={[
        { head: "Month", cell: (r) => month(r.sale_month) }, { head: "Revenue", right: true, cell: (r) => money(r.revenue_usd) }, { head: "Target", right: true, cell: (r) => money(r.target_revenue_usd) },
        { head: "Last year", right: true, cell: (r) => money(r.same_month_last_year_usd) }, { head: "Month on month", right: true, cell: (r) => <Delta value={r.growth_mom} /> }, { head: "Year on year", right: true, cell: (r) => <Delta value={r.growth_yoy} /> }]} />}>
      <Trend data={rows} series={[{ key: "revenue_usd", name: "Revenue", color: "var(--c1)" }, { key: "target_revenue_usd", name: "Target", color: "var(--ink)", dashed: true }, { key: "same_month_last_year_usd", name: "Same month last year", color: "var(--axis)" }]} />
    </Card>
  );
}

export function MarketTable({ rows }: { rows: MarketRow[] }) {
  const margin: Column<MarketRow>[] = rows.some((r) => r.margin_rate !== undefined) ? [{ head: "Margin", right: true, cell: (r) => pct(r.margin_rate) }] : [];
  return <Table caption="Markets" rows={rows} rowKey={(r) => r.market_id} columns={[
    { head: "Market", cell: (r) => r.market_name }, { head: "Region", cell: (r) => r.region }, { head: "Revenue", right: true, cell: (r) => money(r.revenue_usd) }, { head: "Growth", right: true, cell: (r) => <Delta value={r.growth} /> },
    { head: "Contribution", right: true, cell: (r) => pct(r.share) }, { head: "Target achieved", right: true, cell: (r) => pct(r.target_attainment) }, ...margin]} />;
}

export function MarketBars({ rows }: { rows: MarketRow[] }) {
  return <Card title="Revenue by market" note="Hover for growth and share" table={<MarketTable rows={rows} />}><Bars label="Revenue" items={rows.map((r) => ({ name: r.market_name, value: r.revenue_usd, growth: r.growth, share: r.share }))} /></Card>;
}

function itemColumns<T extends Product | CategoryRow>(rows: T[]): Column<T>[] {
  return [
    { head: "Revenue", right: true, cell: (r) => money(r.revenue_usd) }, { head: "Growth", right: true, cell: (r) => <Delta value={r.growth} /> }, { head: "Units", right: true, cell: (r) => num(r.units) },
    { head: "Avg price", right: true, cell: (r) => money(r.average_selling_price_usd) }, { head: "Discount", right: true, cell: (r) => pct(r.discount_rate) },
    ...(rows.some((r) => r.margin_rate !== undefined) ? [{ head: "Margin", right: true, cell: (r: T) => pct(r.margin_rate) }] : [])];
}
export const CategoryTable = ({ rows }: { rows: CategoryRow[] }) => <Table caption="Categories" rows={rows} rowKey={(r) => r.category} columns={[{ head: "Category", cell: (r) => r.category }, ...itemColumns(rows)]} />;
export const ProductTable = ({ rows }: { rows: Product[] }) => <Table caption="Top products" rows={rows} rowKey={(r) => r.product_id} columns={[{ head: "Product", cell: (r) => <>{r.product_name}<br /><small className="muted">{r.category}</small></> }, ...itemColumns(rows)]} />;
export function CategoryBars({ rows }: { rows: CategoryRow[] }) {
  return <Card title="Revenue by category" table={<CategoryTable rows={rows} />}><Bars label="Revenue" items={rows.map((r) => ({ name: r.category, value: r.revenue_usd, growth: r.growth }))} /></Card>;
}

export function AccountTable({ rows, onRow, selected, caption, empty }: { rows: Account[]; onRow?: (a: Account) => void; selected?: string; caption: string; empty?: string }) {
  const reasons: Column<Account>[] = rows.some((r) => r.reasons) ? [{ head: "Why", cell: (r) => r.reasons?.map((x) => <Badge key={x} tone="warning">{x}</Badge>) }] : [];
  return <Table caption={caption} rows={rows} rowKey={(r) => r.account_id} onRow={onRow} selected={selected} empty={empty} columns={[
    { head: "Account", cell: (r) => r.account_name }, { head: "Market", cell: (r) => r.market_id }, { head: "Revenue", right: true, cell: (r) => money(r.revenue_usd) }, { head: "Change", right: true, cell: (r) => money(r.change_usd) },
    { head: "Growth", right: true, cell: (r) => <Delta value={r.growth} /> }, { head: "Discount", right: true, cell: (r) => pct(r.discount_rate) }, ...reasons]} />;
}
