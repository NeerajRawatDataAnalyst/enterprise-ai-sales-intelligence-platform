import { useApi } from "../api";
import { Columns, Trend } from "../components/charts";
import { CategoryBars, CategoryTable, DiscountTile, MarginTile, ProductBars, ProductTable, RevenueTile, versus } from "../components/dashboard";
import { Filters, useFilterQuery } from "../components/Filters";
import { Card, Data, Delta, Page, Table, Tile } from "../components/ui";
import { day, money, month, num, pct } from "../format";
import type { ProductMonth, Products as Response } from "../types";

const span = (a: string, b: string) => (a === b ? month(a) : `${month(a)} – ${month(b)}`);
const local = (v: number, currency: string) => `${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${currency}`;

const MonthTable = ({ rows }: { rows: ProductMonth[] }) => <Table caption="Units and price by month" rows={rows} rowKey={(r) => r.sale_month} columns={[
  { head: "Month", cell: (r) => month(r.sale_month) }, { head: "Units", right: true, cell: (r) => num(r.units) }, { head: "Average price", right: true, cell: (r) => money(r.average_selling_price_usd) }]} />;

export default function Products() {
  const res = useApi<Response>(`/dashboards/products${useFilterQuery()}`);
  return (
    <Page title="Product analytics" intro="Products, categories, prices and discounts">
      <Filters period={res.data?.summary.period} />
      <Data of={res}>{({ summary: s, categories, top, monthly, price_anomalies, price_changes }) => <>
        <div className="tiles">
          <RevenueTile s={s} /><Tile label="Units sold" value={num(s.units)}><Delta value={s.units_growth} label={versus(s)} /></Tile>
          <Tile label="Average selling price" value={money(s.average_selling_price_usd)}>per unit, after discount</Tile><DiscountTile s={s} /><MarginTile s={s} />
        </div>
        <div className="grid">
          <CategoryBars rows={categories} /><ProductBars rows={top} />
          <Card span="third" title="Units sold by month" table={<MonthTable rows={monthly} />}><Columns data={monthly} field="units" label="Units" height={200} /></Card>
          <Card span="third" title="Average selling price" note="Per unit, after discount. Axis does not start at zero." table={<MonthTable rows={monthly} />}><Trend zoom height={212} data={monthly} series={[{ key: "average_selling_price_usd", name: "Average price", color: "var(--c1)" }]} /></Card>
          <Card span="two" title="Unusual invoice prices" note="Months with three or more sales invoiced 10% or more away from list price, before discount">
            <Table first={6} caption="Unusual invoice prices" rows={price_anomalies} rowKey={(r) => r.product_id + r.market_id} empty="No unusual prices in this period." columns={[
              { head: "Product", cell: (r) => r.product_name }, { head: "Market", cell: (r) => r.market_id }, { head: "When", cell: (r) => span(r.first_month, r.last_month) }, { head: "Invoiced", right: true, cell: (r) => money(r.invoice_price_usd) },
              { head: "List", right: true, cell: (r) => money(r.list_price_usd) }, { head: "Gap", right: true, cell: (r) => pct(r.price_to_list - 1, true) }, { head: "Revenue affected", right: true, cell: (r) => money(r.revenue_usd) }]} />
          </Card>
          <Card wide title="Category detail"><CategoryTable rows={categories} /></Card>
          <Card wide title="Product detail"><ProductTable rows={top} /></Card>
          <Card wide title="Largest list price changes">
            <Table caption="List price changes" rows={price_changes} rowKey={(r) => r.product_id + r.market_id + r.effective_from} columns={[
              { head: "Product", cell: (r) => r.product_name }, { head: "Market", cell: (r) => r.market_id }, { head: "Effective", cell: (r) => day(r.effective_from) }, { head: "Before", right: true, cell: (r) => local(r.previous_price_local, r.currency_code) },
              { head: "After", right: true, cell: (r) => local(r.list_price_local, r.currency_code) }, { head: "Change", right: true, cell: (r) => pct(r.price_change, true) }]} />
          </Card>
        </div></>}</Data>
    </Page>
  );
}
