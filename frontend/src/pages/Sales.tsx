import { useApi } from "../api";
import { SmallMultiples } from "../components/charts";
import { CategoryBars, DiscountTile, MarginTile, MarketBars, MarketTable, MonthlyCard, RevenueTile, TargetTile, versus } from "../components/dashboard";
import { Filters, useFilterQuery } from "../components/Filters";
import { Badge, Card, Data, Delta, Page, Table, Tile } from "../components/ui";
import { day, money, month, num, pct } from "../format";
import type { Sales as Response } from "../types";

export default function Sales() {
  const res = useApi<Response>(`/dashboards/sales${useFilterQuery()}`);
  return (
    <Page title="Sales analytics" intro="Markets, distributors and promotions">
      <Filters period={res.data?.summary.period} />
      <Data of={res}>{({ summary: s, monthly, markets, market_trend, categories, distributors, promotions: p }) => <>
        <div className="tiles">
          <RevenueTile s={s} /><TargetTile s={s} />
          <Tile label="Transactions" value={num(s.transactions)}>in the period</Tile><Tile label="Units sold" value={num(s.units)}><Delta value={s.units_growth} label={versus(s)} /></Tile>
          <DiscountTile s={s} /><MarginTile s={s} />
        </div>
        <div className="grid">
          <MonthlyCard rows={monthly} /><CategoryBars rows={categories} />
          <Card span="two" title="Monthly revenue by market" note="All panels share one scale" table={<Table caption="Monthly revenue by market" rows={market_trend} rowKey={(r) => r.sale_month + r.market_id} columns={[
            { head: "Month", cell: (r) => month(r.sale_month) }, { head: "Market", cell: (r) => r.market_name }, { head: "Revenue", right: true, cell: (r) => money(r.revenue_usd) }]} />}>
            <SmallMultiples panels={markets.map((m) => ({ id: m.market_id, title: m.market_name, note: <Delta value={m.growth} />, data: market_trend.filter((r) => r.market_id === m.market_id) }))} />
          </Card>
          <MarketBars rows={markets} />
          <Card wide title="Market comparison"><MarketTable rows={markets} /></Card>
          <Card wide title="Distributors" note="Flagged when growth trails the distributor's own market by 10 points or more. Worst gap first.">
            <Table first={10} caption="Distributors" rows={distributors} rowKey={(r) => r.distributor_id} columns={[
              { head: "Distributor", cell: (r) => r.distributor_name }, { head: "Market", cell: (r) => r.market_id }, { head: "Revenue", right: true, cell: (r) => money(r.revenue_usd) }, { head: "Growth", right: true, cell: (r) => <Delta value={r.growth} /> },
              { head: "Market growth", right: true, cell: (r) => pct(r.market_growth, true) }, { head: "Gap (points)", right: true, cell: (r) => (r.gap_to_market == null ? "–" : (r.gap_to_market * 100).toFixed(1).replace("-", "−")) },
              { head: "Status", cell: (r) => (r.underperforming ? <Badge tone="critical">Underperforming</Badge> : r.gap_to_market == null ? "–" : <Badge tone="good">In line with market</Badge>) }]} />
          </Card>
          <Card wide title="Promotions" note={p.summary.method}>
            <p style={{ marginBottom: 10 }}>{num(p.summary.promotions)} promotions started in this period; {num(p.summary.promotions_with_positive_uplift)} had a positive uplift. Spend {money(p.summary.spend_usd)}, estimated incremental revenue {money(p.summary.incremental_revenue_usd)}.</p>
            <Table caption="Recent promotions" rows={p.recent} rowKey={(r) => r.promotion_id} columns={[
              { head: "Promotion", cell: (r) => r.promotion_name }, { head: "Market", cell: (r) => r.market_id }, { head: "Dates", cell: (r) => `${day(r.start_date)} – ${day(r.end_date)}` }, { head: "Discount", right: true, cell: (r) => pct(r.discount_pct) },
              { head: "Spend", right: true, cell: (r) => money(r.spend_usd) }, { head: "Uplift", right: true, cell: (r) => <Delta value={r.revenue_uplift} /> }, { head: "Incremental", right: true, cell: (r) => money(r.incremental_revenue_usd) }]} />
          </Card>
        </div></>}</Data>
    </Page>
  );
}
