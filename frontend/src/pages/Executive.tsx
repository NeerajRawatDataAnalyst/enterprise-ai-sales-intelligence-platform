import { useApi } from "../api";
import { AccountTable, CategoryBars, MarketBars, MonthlyCard, ProductTable, RevenueTile, TargetTile, versus } from "../components/dashboard";
import { Filters, useFilterQuery } from "../components/Filters";
import { Card, Data, Delta, Page, Tile } from "../components/ui";
import { num, pct } from "../format";
import type { Executive as Response } from "../types";

export default function Executive() {
  const res = useApi<Response>(`/dashboards/executive${useFilterQuery()}`);
  return (
    <Page title="Executive dashboard" intro="Company performance at a glance">
      <Filters period={res.data?.summary.period} />
      <Data of={res}>{({ summary: s, monthly, markets, top_products, categories, attention }) => <>
        <div className="tiles">
          <RevenueTile s={s} /><TargetTile s={s} />
          <Tile label="Active accounts" value={num(s.active_accounts)}>{s.previous_active_accounts != null && `${num(s.previous_active_accounts)} in the comparison period`}</Tile>
          <Tile label="Units sold" value={num(s.units)}><Delta value={s.units_growth} label={versus(s)} /></Tile>
          {s.margin_rate !== undefined && <Tile label="Gross margin" value={pct(s.margin_rate)}>of revenue</Tile>}
        </div>
        <div className="grid">
          <MonthlyCard rows={monthly} /><MarketBars rows={markets} /><CategoryBars rows={categories} />
          <Card wide title="Accounts needing attention" note="Revenue down 20% or more, or unusually deep discounts"><AccountTable caption="Accounts needing attention" rows={attention} empty="No account meets the attention rules in this period." /></Card>
          <Card wide title="Top products"><ProductTable rows={top_products} /></Card>
        </div></>}</Data>
    </Page>
  );
}
