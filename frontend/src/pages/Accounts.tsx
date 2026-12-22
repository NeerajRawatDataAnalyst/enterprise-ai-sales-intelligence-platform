import { useState } from "react";
import { useApi } from "../api";
import { Bars, Trend } from "../components/charts";
import { AccountsTile, AccountTable, DiscountTile, RevenueTile, TargetTile } from "../components/dashboard";
import { Filters, useFilterQuery } from "../components/Filters";
import { Card, Data, Delta, Page, Table, Tile } from "../components/ui";
import { money, month, num } from "../format";
import type { Account, AccountMonth, Accounts as Response } from "../types";

function AccountTrend({ id }: { id: string }) {
  const res = useApi<AccountMonth[]>(`/accounts/${id}/trend`);
  return <Data of={res}>{(rows) => (
    <Card title={`Monthly revenue: ${rows[0]?.account_name ?? id}`} note="Every month in the data, all categories" table={<Table caption="Account by month" rows={rows} rowKey={(r) => r.sale_month} columns={[
      { head: "Month", cell: (r) => month(r.sale_month) }, { head: "Revenue", right: true, cell: (r) => money(r.revenue_usd) }, { head: "Units", right: true, cell: (r) => num(r.units) }, { head: "Year on year", right: true, cell: (r) => <Delta value={r.growth_yoy} /> }]} />}>
      <Trend height={206} data={rows} series={[{ key: "revenue_usd", name: "Revenue", color: "var(--c1)" }]} />
    </Card>)}</Data>;
}

export default function Accounts() {
  const res = useApi<Response>(`/dashboards/accounts${useFilterQuery()}`);
  const [picked, setPicked] = useState<string>();
  const pick = (a: Account) => setPicked(a.account_id);
  return (
    <Page title="Account analytics" intro="Select an account to see its monthly trend">
      <Filters period={res.data?.summary.period} />
      <Data of={res}>{({ summary: s, top, declining, growing, attention }) => {
        const id = picked ?? top[0]?.account_id;
        const list = { onRow: pick, selected: id };
        return <>
          <div className="tiles">
            <RevenueTile s={s} /><TargetTile s={s} /><AccountsTile s={s} />
            <Tile label="Revenue per account" value={money(s.active_accounts ? s.revenue_usd / s.active_accounts : null)}>on average</Tile><DiscountTile s={s} />
          </div>
          <div className="grid">
            {id && <div className="two"><AccountTrend id={id} /></div>}
            <Card span="third" title="Top accounts" note="By revenue. Details are in the table below."><Bars label="Revenue" width={178} row={26} items={top.slice(0, 8).map((a) => ({ name: a.account_name, value: a.revenue_usd, growth: a.growth }))} /></Card>
            <Card title="Largest declines"><AccountTable first={5} caption="Largest declines" rows={declining} empty="No declines, or no comparison period." {...list} /></Card>
            <Card title="Largest gains"><AccountTable first={5} caption="Largest gains" rows={growing} empty="No gains, or no comparison period." {...list} /></Card>
            <Card wide title="Needs attention" note="Revenue down 20% or more, or unusually deep discounts"><AccountTable caption="Needs attention" rows={attention} empty="No account meets the attention rules in this period." {...list} /></Card>
            <Card wide title="Top accounts by revenue"><AccountTable caption="Top accounts" rows={top} {...list} /></Card>
          </div></>;
      }}</Data>
    </Page>
  );
}
