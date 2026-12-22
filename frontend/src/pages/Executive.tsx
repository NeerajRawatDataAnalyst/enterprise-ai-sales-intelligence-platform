import { useApi } from "../api";
import { AccountsTile, AccountTable, CategoryBars, DiscountTile, MarginTile, MarketBars, MonthlyCard, ProductBars, RevenueTile, TargetTile, versus } from "../components/dashboard";
import { Filters, useFilterQuery } from "../components/Filters";
import { Card, Data, Delta, Page, Tile } from "../components/ui";
import { num } from "../format";
import type { Executive as Response } from "../types";

export default function Executive() {
  const res = useApi<Response>(`/dashboards/executive${useFilterQuery()}`);
  return (
    <Page title="Executive dashboard" intro="Company performance at a glance">
      <Filters period={res.data?.summary.period} />
      <Data of={res}>{({ summary: s, monthly, markets, top_products, categories, attention }) => <>
        <div className="tiles">
          <RevenueTile s={s} /><TargetTile s={s} />
          <AccountsTile s={s} />
          <Tile label="Units sold" value={num(s.units)}><Delta value={s.units_growth} label={versus(s)} /></Tile>
          <MarginTile s={s} /><DiscountTile s={s} />
        </div>
        <div className="grid">
          <MonthlyCard rows={monthly} /><MarketBars rows={markets} />
          <CategoryBars rows={categories} /><ProductBars rows={top_products} />
          <Card span="third" title="Accounts needing attention" note="Largest concerns first"><AccountTable brief caption="Accounts needing attention" rows={attention} empty="No account meets the attention rules in this period." /></Card>
        </div></>}</Data>
    </Page>
  );
}
