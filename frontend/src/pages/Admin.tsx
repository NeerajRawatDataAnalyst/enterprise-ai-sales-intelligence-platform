import { useState, type FormEvent } from "react";
import { api, useApi } from "../api";
import { Badge, Card, Data, Page, Problem, statusTone, Table } from "../components/ui";
import { time, words } from "../format";
import type { AuditRow, FilterOptions, PortalUser } from "../types";

const ROLES = ["administrator", "leadership", "sales_manager", "analyst"];
interface Draft { email: string; display_name: string; role: string; markets: string[] | null; active: boolean }
const NEW: Draft = { email: "", display_name: "", role: "analyst", markets: null, active: true };

function Users() {
  const users = useApi<PortalUser[]>("/admin/users");
  const options = useApi<FilterOptions>("/filters");
  const [draft, setDraft] = useState<Draft>(NEW);
  const [editing, setEditing] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const set = (d: Partial<Draft>) => setDraft((x) => ({ ...x, ...d }));
  const edit = (u: PortalUser) => { setEditing(true); setMessage(null); setDraft({ ...u, markets: u.markets === "*" ? null : u.markets.split(",") }); };
  async function save(e: FormEvent) {
    e.preventDefault();
    const { email, display_name, role, markets, active } = draft;
    try { await api("/admin/users", { method: "PUT", json: { email, display_name, role, markets, active } }); setMessage({ ok: true, text: `Saved ${email}. Any open session of this user has ended.` }); setDraft(NEW); setEditing(false); users.reload(); }
    catch (err) { setMessage({ ok: false, text: (err as Error).message }); }
  }
  return <div className="grid">
    <Card wide title={editing ? `Edit ${draft.email}` : "Add a user"} note="Only people listed here can sign in">
      <form className="form" onSubmit={(e) => void save(e)}>
        <label>Email<input type="email" required disabled={editing} value={draft.email} onChange={(e) => set({ email: e.target.value })} /></label>
        <label>Name<input required maxLength={120} value={draft.display_name} onChange={(e) => set({ display_name: e.target.value })} /></label>
        <label>Role<select value={draft.role} onChange={(e) => set({ role: e.target.value })}>{ROLES.map((r) => <option key={r} value={r}>{words(r)}</option>)}</select></label>
        <label className="check"><input type="checkbox" checked={draft.active} onChange={(e) => set({ active: e.target.checked })} />Active</label>
        <label className="check"><input type="checkbox" checked={draft.markets === null} onChange={(e) => set({ markets: e.target.checked ? null : [] })} />All markets</label>
        {draft.markets && <fieldset aria-label="Markets">{options.data?.markets.map((m) => <label key={m.market_id}><input type="checkbox" checked={draft.markets!.includes(m.market_id)} onChange={(e) => set({ markets: e.target.checked ? [...draft.markets!, m.market_id] : draft.markets!.filter((x) => x !== m.market_id) })} />{m.market_name}</label>)}</fieldset>}
        <button className="primary">Save</button>{editing && <button type="button" onClick={() => { setEditing(false); setDraft(NEW); }}>Cancel</button>}
      </form>
      {message && (message.ok ? <div className="notice good" role="status"><b>✓</b><span>{message.text}</span></div> : <Problem message={message.text} />)}
    </Card>
    <Card wide title="Users"><Data of={users}>{(rows) => <Table caption="Users" rows={rows} rowKey={(r) => r.email} onRow={edit} columns={[{ head: "Email", cell: (r) => r.email }, { head: "Name", cell: (r) => r.display_name }, { head: "Role", cell: (r) => words(r.role) },
      { head: "Markets", cell: (r) => (r.markets === "*" ? "All" : r.markets) }, { head: "Status", cell: (r) => <Badge tone={r.active ? "good" : "neutral"}>{r.active ? "Active" : "Inactive"}</Badge> }, { head: "Changed", cell: (r) => `${time(r.updated_at)} by ${r.updated_by}` }]} />}</Data></Card>
  </div>;
}

const LABELS: Record<string, string> = {
  "dashboard:executive": "Executive dashboard", "analytics:sales": "Sales analytics", "analytics:accounts": "Account analytics", "analytics:products": "Product analytics", "data:margin": "Margin and cost figures",
  "ai:sales": "Sales assistant", "ai:reporting": "Weekly reports", "ai:pricing": "Pricing assistant", "data:upload": "Upload files and run the pipeline", "pipeline:view": "Pipeline monitoring", "admin:manage": "Users, roles and audit log",
  environment: "Environment", warehouse: "Data warehouse", auth_mode: "Sign-in method", ai_mode: "Assistant mode", ai_model: "Claude model", mcp: "MCP tool server", landing: "File landing zone", session_hours: "Session length (hours)",
};

const Roles = () => <Card title="What each role may do" note="Enforced by the API and again by the data layer"><Data of={useApi<{ permissions: string[]; roles: Record<string, string[]> }>("/admin/roles")}>{({ permissions, roles }) => <Table caption="Role permissions" rows={permissions} rowKey={(p) => p} columns={[
  { head: "Permission", cell: (p) => <>{LABELS[p] ?? words(p)} <code className="muted">{p}</code></> }, ...ROLES.map((r) => ({ head: words(r), cell: (p: string) => (roles[r]?.includes(p) ? <Badge tone="good">Yes</Badge> : <span className="muted">No</span>) }))]} />}</Data></Card>;

const AuditLog = () => <Card title="Audit log" note="Latest 200 events"><Data of={useApi<AuditRow[]>("/admin/audit")}>{(rows) => <Table caption="Audit log" rows={rows.map((r, i) => ({ ...r, key: String(i) }))} rowKey={(r) => r.key} columns={[
  { head: "Time", cell: (r) => time(r.event_time) }, { head: "User", cell: (r) => r.actor }, { head: "Action", cell: (r) => <code>{r.action}</code> }, { head: "Target", cell: (r) => r.target }, { head: "Outcome", cell: (r) => <Badge tone={statusTone(r.outcome)}>{r.outcome}</Badge> }, { head: "Detail", cell: (r) => <code>{r.detail.slice(0, 160)}</code> }]} />}</Data></Card>;

const Settings = () => <Card title="Application settings" note="Read only. Settings come from the environment, so they are changed at deployment."><Data of={useApi<Record<string, string | number | null>>("/admin/system")}>{(s) => <Table caption="Application settings" rows={Object.entries(s)} rowKey={([k]) => k} columns={[{ head: "Setting", cell: ([k]) => LABELS[k] ?? words(k) }, { head: "Value", cell: ([, v]) => String(v ?? "–") }]} />}</Data></Card>;

const TABS = { Users, Roles, "Audit log": AuditLog, Settings };
export default function Admin() {
  const [tab, setTab] = useState<keyof typeof TABS>("Users");
  const Tab = TABS[tab];
  return <Page title="Administration" intro="Users, roles, audit trail and system status">
    <div className="tabs" role="tablist">{(Object.keys(TABS) as (keyof typeof TABS)[]).map((t) => <button key={t} role="tab" aria-selected={t === tab} onClick={() => setTab(t)}>{t}</button>)}</div><Tab />
  </Page>;
}
