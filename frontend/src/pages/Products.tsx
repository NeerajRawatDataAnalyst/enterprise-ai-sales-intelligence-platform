import { useApi } from "../api";
import { CategoryBars, CategoryTable, ProductTable, RevenueTile, versus } from "../components/dashboard";
import { Filters, useFilterQuery } from "../components/Filters";
import { Card, Data, Delta, Page, Table, Tile } from "../components/ui";
import { day, money, month, num, pct } from "../format";
import type { Products as Response } from "../types";

const span = (a: string, b: string) => (a === b ? month(a) : `${month(a)} – ${month(b)}`);
const local = (v: number, currency: string) => `${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${currency}`;

export default function Products() {
  const res = useApi<Response>(`/dashboards/products${useFilterQuery()}`);
  return (
    <Page title="Product analytics" intro="Products, categories, prices and discounts">
      <Filters period={res.data?.summary.period} />
      <Data of={res}>{({ summary: s, categories, top, price_anomalies, price_changes }) => <>
        <div className="tiles">
          <RevenueTile s={s} /><Tile label="Units sold" value={num(s.units)}><Delta value={s.units_growth} label={versus(s)} /></Tile>
          <Tile label="Average selling price" value={money(s.average_selling_price_usd)}>per unit, after discount</Tile><Tile label="Average discount" value={pct(s.discount_rate)}>of list value</Tile>
        </div>
        <div className="grid">
          <CategoryBars rows={categories} /><Card title="Category detail"><CategoryTable rows={categories} /></Card>
          <Card wide title="Top products"><ProductTable rows={top} /></Card>
          <Card wide title="Unusual invoice prices" note="Months with three or more sales invoiced 10% or more away from list price, before discount">
            <Table caption="Unusual invoice prices" rows={price_anomalies} rowKey={(r) => r.product_id + r.market_id} empty="No unusual prices in this period." columns={[
              { head: "Product", cell: (r) => r.product_name }, { head: "Market", cell: (r) => r.market_id }, { head: "When", cell: (r) => span(r.first_month, r.last_month) }, { head: "Invoiced", right: true, cell: (r) => money(r.invoice_price_usd) },
              { head: "List", right: true, cell: (r) => money(r.list_price_usd) }, { head: "Gap", right: true, cell: (r) => pct(r.price_to_list - 1, true) }, { head: "Revenue affected", right: true, cell: (r) => money(r.revenue_usd) }]} />
          </Card>
          <Card wide title="Largest list price changes">
            <Table caption="List price changes" rows={price_changes} rowKey={(r) => r.product_id + r.market_id + r.effective_from} columns={[
              { head: "Product", cell: (r) => r.product_name }, { head: "Market", cell: (r) => r.market_id }, { head: "Effective", cell: (r) => day(r.effective_from) }, { head: "Before", right: true, cell: (r) => local(r.previous_price_local, r.currency_code) },
              { head: "After", right: true, cell: (r) => local(r.list_price_local, r.currency_code) }, { head: "Change", right: true, cell: (r) => pct(r.price_change, true) }]} />
          </Card>
        </div></>}</Data>
    </Page>
  );
}
