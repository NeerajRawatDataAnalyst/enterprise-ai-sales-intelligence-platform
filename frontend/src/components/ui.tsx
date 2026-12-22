import { useState, type ReactNode } from "react";
import type { Loaded } from "../api";
import { pct } from "../format";

export function Page({ title, intro, actions, children }: { title: string; intro?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return <><header className="page-head"><div><h1>{title}</h1>{intro && <p className="muted">{intro}</p>}</div>{actions}</header>{children}</>;
}

/** Loading, error and refetching states for one request. */
export function Data<T>({ of, children }: { of: Loaded<T>; children: (data: T) => ReactNode }) {
  if (of.error) return <Problem message={of.error} retry={of.reload} />;
  if (!of.data) return <div className="loading" role="status"><span className="spinner" aria-hidden />Loading…</div>;
  return <div className={of.loading ? "stale" : undefined} aria-busy={of.loading}>{children(of.data)}</div>;
}

export function Problem({ message, retry }: { message: string; retry?: () => void }) {
  return <div className="notice critical" role="alert"><b>✕</b><span>{message}</span>{retry && <button onClick={retry}>Try again</button>}</div>;
}

type Tone = "good" | "warning" | "critical" | "neutral";
const ICON: Record<Tone, string> = { good: "✓", warning: "!", critical: "✕", neutral: "•" };
export const Badge = ({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) => <span className={`badge ${tone}`}><i aria-hidden>{ICON[tone]}</i>{children}</span>;
export const statusTone = (s: string): Tone => (["SUCCESS", "LOADED", "ok"].includes(s) ? "good" : ["PARTIAL", "RUNNING"].includes(s) ? "warning" : ["FAILED", "QUALITY_FAILED", "REJECTED", "denied", "error"].includes(s) ? "critical" : "neutral");

export function Delta({ value, label }: { value: number | null | undefined; label?: string }) {
  if (value == null) return <span className="muted">–</span>;
  return <span className={value >= 0 ? "up" : "down"}><i aria-hidden>{value >= 0 ? "▲" : "▼"} </i>{pct(value, true)}{label && <span className="muted"> {label}</span>}</span>;
}

export function Tile({ label, value, children, meter }: { label: string; value: ReactNode; children?: ReactNode; meter?: number | null }) {
  return <div className="card tile"><span className="tile-label">{label}</span><strong>{value}</strong>{meter != null && <div className="meter" aria-hidden><i style={{ width: `${Math.min(100, Math.max(0, meter * 100))}%` }} /></div>}<small>{children}</small></div>;
}

export interface Column<T> { head: string; cell: (row: T) => ReactNode; right?: boolean }
export function Table<T>({ columns, rows, rowKey, onRow, selected, empty = "Nothing to show for these filters.", caption, first }: {
  columns: Column<T>[]; rows: T[]; rowKey: (row: T) => string; onRow?: (row: T) => void; selected?: string; empty?: string; caption: string; first?: number;
}) {
  const [all, setAll] = useState(false);
  if (!rows.length) return <p className="muted empty">{empty}</p>;
  const more = first !== undefined && rows.length > first;
  const shown = more && !all ? rows.slice(0, first) : rows;
  return <>
    <div className="table-wrap" tabIndex={0} role="region" aria-label={caption}>
      <table>
        <caption className="sr">{caption}</caption>
        <thead><tr>{columns.map((c) => <th key={c.head} scope="col" className={c.right ? "right" : undefined}>{c.head}</th>)}</tr></thead>
        <tbody>
          {shown.map((r) => (
            <tr key={rowKey(r)} className={selected === rowKey(r) ? "selected" : undefined}>
              {columns.map((c, i) => <td key={c.head} className={c.right ? "right" : undefined}>{onRow && i === 0 ? <button className="link" onClick={() => onRow(r)}>{c.cell(r)}</button> : c.cell(r)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
    {more && <button className="quiet" aria-expanded={all} onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${rows.length}`}</button>}
  </>;
}

export function Card({ title, note, children, table, wide, span }: { title: string; note?: ReactNode; children: ReactNode; table?: ReactNode; wide?: boolean; span?: "third" | "two" }) {
  const [asTable, setAsTable] = useState(false);
  return (
    <section className={wide ? "card wide" : span ? `card ${span}` : "card"} aria-label={title}>
      <header className="card-head"><div><h2>{title}</h2>{note && <p className="muted">{note}</p>}</div>
        {table && <button className="quiet" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>{asTable ? "Show chart" : "Show table"}</button>}
      </header>
      {asTable ? table : children}
    </section>
  );
}
