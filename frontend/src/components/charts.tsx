import type { ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { axisMoney, money, month, num, pct } from "../format";

const tick = { fill: "var(--muted)", fontSize: 12 };
const axis = { stroke: "var(--axis)" };

interface TipProps { active?: boolean; label?: string | number; payload?: readonly { name?: string | number; value?: unknown; color?: string; payload?: unknown }[] }
function Tip({ active, label, payload, title, extra, format = money }: TipProps & { title?: (l: string) => string; extra?: (row: never) => ReactNode; format?: (v: number) => string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="tip"><b>{title ? title(String(label)) : label}</b>
      {payload.map((p) => <div key={String(p.name)}><i style={{ background: p.color }} />{p.name}<span>{format(p.value as number)}</span></div>)}
      {extra?.(payload[0]?.payload as never)}
    </div>
  );
}

export interface Series { key: string; name: string; color: string; dashed?: boolean }

/** Money over months on one axis. Dollars only, so there is never a second scale. zoom starts the axis near the data; the card must say so. */
export function Trend<T extends { sale_month: string }>({ data, series, height = 180, zoom }: { data: T[]; series: Series[]; height?: number; zoom?: boolean }) {
  return (
    <figure className="chart" aria-label={`Line chart of ${series.map((s) => s.name).join(", ")} by month`}>
      {series.length > 1 && <ul className="legend">{series.map((s) => <li key={s.key}><i className={s.dashed ? "dash" : undefined} style={{ borderColor: s.color }} />{s.name}</li>)}</ul>}
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--grid)" vertical={false} />
          <XAxis dataKey="sale_month" tickFormatter={month} tick={tick} axisLine={axis} tickLine={false} minTickGap={28} />
          <YAxis tickFormatter={zoom ? (v: number) => money(v) : axisMoney} tick={tick} axisLine={false} tickLine={false} width={58} domain={zoom ? ["auto", "auto"] : [0, "auto"]} />
          <Tooltip cursor={{ stroke: "var(--axis)" }} content={<Tip title={month} />} />
          {series.map((s) => <Line key={s.key} dataKey={s.key} name={s.name} stroke={s.color} strokeWidth={2} strokeDasharray={s.dashed ? "5 4" : undefined} dot={false} activeDot={{ r: 5, stroke: "var(--surface)", strokeWidth: 2 }} isAnimationActive={false} />)}
        </LineChart>
      </ResponsiveContainer>
    </figure>
  );
}

/** One quantity per month as columns from zero. */
export function Columns<T extends { sale_month: string }>({ data, field, label, height = 180 }: { data: T[]; field: string; label: string; height?: number }) {
  return (
    <figure className="chart" aria-label={`Column chart of ${label} by month`}>
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={data} margin={{ top: 8, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--grid)" vertical={false} />
          <XAxis dataKey="sale_month" tickFormatter={month} tick={tick} axisLine={axis} tickLine={false} minTickGap={12} />
          <YAxis tickFormatter={(v: number) => (v >= 1000 ? `${v / 1000}K` : String(v))} tick={tick} axisLine={false} tickLine={false} width={44} />
          <Tooltip cursor={{ fill: "var(--hover)" }} content={<Tip title={month} format={num} />} />
          <Bar dataKey={field} name={label} fill="var(--c1)" maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </figure>
  );
}

export interface BarItem { name: string; value: number; growth?: number | null; share?: number | null }

/** Ranked horizontal bars in one hue, because length already carries the value. */
export function Bars({ items, label, row = 24, width = 132 }: { items: BarItem[]; label: string; row?: number; width?: number }) {
  return (
    <figure className="chart" aria-label={`Bar chart of ${label}`}>
      <ResponsiveContainer width="100%" height={items.length * row + 8}>
        <BarChart data={items} layout="vertical" margin={{ top: 0, right: 64, bottom: 0, left: 0 }}>
          <XAxis type="number" hide domain={[0, "dataMax"]} />
          <YAxis type="category" dataKey="name" tick={{ ...tick, fill: "var(--ink)" }} axisLine={axis} tickLine={false} width={width} interval={0} />
          <Tooltip cursor={{ fill: "var(--hover)" }} content={<Tip extra={(r: BarItem) => <>{r.growth != null && <div>Growth<span>{pct(r.growth, true)}</span></div>}{r.share != null && <div>Share<span>{pct(r.share)}</span></div>}</>} />} />
          <Bar dataKey="value" name={label} fill="var(--c1)" barSize={15} radius={[0, 4, 4, 0]} isAnimationActive={false} label={{ position: "right", formatter: (v: unknown) => money(v as number), fill: "var(--ink)", fontSize: 12 }} />
        </BarChart>
      </ResponsiveContainer>
    </figure>
  );
}

/** One small line per entity on a shared scale: readable where eight coloured lines on one chart are not. */
export function SmallMultiples({ panels }: { panels: { id: string; title: string; note: ReactNode; data: { sale_month: string; revenue_usd: number }[] }[] }) {
  const max = Math.max(1, ...panels.flatMap((p) => p.data.map((d) => d.revenue_usd)));
  return (
    <div className="multiples">
      {panels.map((p) => (
        <figure key={p.id} className="chart" aria-label={`Monthly revenue, ${p.title}`}>
          <figcaption><b>{p.title}</b><span>{p.note}</span></figcaption>
          <ResponsiveContainer width="100%" height={72}>
            <LineChart data={p.data} margin={{ top: 4, right: 6, bottom: 0, left: 6 }}>
              <XAxis dataKey="sale_month" hide /><YAxis hide domain={[0, max]} />
              <CartesianGrid stroke="var(--grid)" vertical={false} horizontalValues={[0]} />
              <Tooltip cursor={{ stroke: "var(--axis)" }} content={<Tip title={month} />} />
              <Line dataKey="revenue_usd" name="Revenue" stroke="var(--c1)" strokeWidth={2} dot={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </figure>
      ))}
    </div>
  );
}
