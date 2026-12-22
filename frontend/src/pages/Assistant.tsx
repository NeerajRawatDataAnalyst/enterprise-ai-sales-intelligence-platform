import { useEffect, useRef, useState, type FormEvent } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api, useApi } from "../api";
import { Badge, Card, Data, Page, Problem, Table } from "../components/ui";
import { day, num, time, words } from "../format";
import type { Agent, Answer, Report, ReportInfo, ToolCall } from "../types";

type Message = { role: "user"; content: string } | { role: "assistant"; content: string; answer: Answer };

/** Answers never load remote images or carry links: a manipulated answer could use either to send data to another site. */
const Answered = ({ children }: { children: string }) => <div className="md"><Markdown remarkPlugins={[remarkGfm]} disallowedElements={["img", "a"]} unwrapDisallowed>{children}</Markdown></div>;

const TOOLS: Record<string, string> = {
  get_sales_summary: "Sales summary", get_market_performance: "Market performance", get_account_performance: "Account performance", get_product_performance: "Product performance",
  get_pricing_changes: "Pricing changes", get_promotion_analysis: "Promotion analysis", query_sales_metrics: "Sales metrics",
};
const HIDDEN = ["start_date", "end_date"];
/** The filters a tool was called with, in words. */
function request({ args, data }: ToolCall): string {
  const period = (data.period ?? (data.summary as { period?: unknown } | undefined)?.period) as { start?: string; end?: string } | undefined;
  const start = args.start_date ?? period?.start, end = args.end_date ?? period?.end;
  const parts = typeof start === "string" && typeof end === "string" ? [`${day(start)} to ${day(end)}`] : [];
  for (const [k, v] of Object.entries(args)) if (!HIDDEN.includes(k) && v != null && v !== "" && !(Array.isArray(v) && !v.length)) parts.push(`${words(k).toLowerCase()}: ${Array.isArray(v) ? v.join(", ") : String(v)}`);
  return parts.join(" · ");
}

function Evidence({ answer: a }: { answer: Answer }) {
  return <>
    <div className="meta">
      {a.grounding.ok ? <Badge tone="good">{a.grounding.checked ? `${a.grounding.checked} figures match the data` : "No figures to check"}</Badge> : <Badge tone="warning">Not found in the data: {a.grounding.unsupported.join(", ")}</Badge>}
      <span>{a.mode === "claude" ? a.model : "Offline mode: keyword rules, not AI"}</span>
    </div>
    {a.calls.length > 0 && <div className="sources"><b>Sources: {a.calls.length} {a.calls.length === 1 ? "query" : "queries"}, {num(a.calls.reduce((ms, c) => ms + c.ms, 0))} ms</b>
      {a.calls.map((c, i) => <details key={i}><summary>{TOOLS[c.tool] ?? words(c.tool)} <code className="muted">{c.tool}</code> {c.is_error && <Badge tone="critical">Refused or failed</Badge>}<br /><span className="muted">{request(c)}</span></summary><pre>{JSON.stringify({ request: c.args, result: c.data }, null, 1)}</pre></details>)}</div>}
  </>;
}

function Working() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => { const t = setInterval(() => setSeconds((s) => s + 1), 1000); return () => clearInterval(t); }, []);
  return <div className="msg assistant" role="status"><span className="dots" aria-hidden><i /><i /><i /></span> <span className="muted">Querying the warehouse and preparing an answer{seconds >= 3 && `, ${seconds} s`}</span></div>;
}

function Chat({ agent, mode }: { agent: Agent; mode: string }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (messages.length) end.current?.scrollIntoView?.({ behavior: "smooth", block: "nearest" }); }, [messages, busy]);

  async function ask(text: string) {
    if (!text.trim() || busy) return;
    setBusy(true); setError(""); setQuestion("");
    const history = messages.slice(-10).map(({ role, content }) => ({ role, content: content.slice(0, 8000) }));
    setMessages((m) => [...m, { role: "user", content: text }]);
    try {
      const answer = await api<Answer>(`/agents/${agent.key}/ask`, { method: "POST", json: { question: text, history } });
      setMessages((m) => [...m, { role: "assistant", content: answer.text, answer }]);
    } catch (e) {
      setMessages((m) => m.slice(0, -1)); setQuestion(text); setError((e as Error).message);
    } finally { setBusy(false); }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); void ask(question); };
  return <div className="assist">
    <section className="card" aria-label="Conversation">
      <header className="card-head"><div><h2>{agent.title}</h2><p className="muted">{agent.description}</p></div>
        {messages.length > 0 && <button className="quiet" disabled={busy} onClick={() => { setMessages([]); setError(""); }}>New conversation</button>}</header>
      <b className="tile-label">Suggested questions</b>
      <div className="chips">{agent.examples.map((x) => <button key={x} disabled={busy} onClick={() => void ask(x)}>{x}</button>)}</div>
      <div className="chat" aria-live="polite">
        {messages.map((m, i) => <div key={i} className={`msg ${m.role}`}>{m.role === "user" ? m.content : <><span className="who">{m.answer.mode === "claude" ? agent.title : `${agent.title} (offline)`}</span><Answered>{m.content}</Answered><Evidence answer={m.answer} /></>}</div>)}
        {busy && <Working />}
        <div ref={end} />
      </div>
      {error && <Problem message={error} />}
      <form className="ask" onSubmit={submit}><input aria-label="Your question" placeholder="Ask about sales, markets or products" maxLength={2000} value={question} onChange={(e) => setQuestion(e.target.value)} /><button className="primary" disabled={busy || !question.trim()}>Ask</button></form>
    </section>
    <aside className="rail">
      <section className="card" aria-label="Data this agent can use"><header className="card-head"><div><h2>Data this agent can use</h2><p className="muted">Read-only MCP tools allowed for your role</p></div></header>
        <ul>{agent.tools.map((t) => <li key={t}>{TOOLS[t] ?? words(t)}<code>{t}</code></li>)}</ul></section>
      <section className="card" aria-label="How answers are checked"><header className="card-head"><h2>How answers are checked</h2></header>
        <ul><li>Queries run with your own role and markets.</li><li>Every figure is compared with the query results.</li><li>{mode === "claude" ? "Claude picks the tools. It cannot write SQL." : "Offline: keyword rules pick the tools."}</li></ul></section>
    </aside>
  </div>;
}

function Reports() {
  const list = useApi<ReportInfo[]>("/reports");
  const [report, setReport] = useState<Report | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(work: () => Promise<Report>) {
    setBusy(true); setError("");
    try { setReport(await work()); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  const create = () => run(() => api<Report>("/reports", { method: "POST", json: {} })).then(list.reload);
  return <div className="grid">
    <Card wide title="Weekly sales reports" note="Figures and tables are calculated from the warehouse. Only the commentary is written by the assistant.">
      <button className="primary" disabled={busy} onClick={() => void create()}>{busy ? "Working…" : "Create report for the latest week"}</button>
      {error && <Problem message={error} />}
      <Data of={list}>{(rows) => <Table caption="Reports" rows={rows} rowKey={(r) => r.report_id} selected={report?.report_id} empty="No reports yet." onRow={(r) => void run(() => api<Report>(`/reports/${r.report_id}`))} columns={[
        { head: "Report", cell: (r) => r.title }, { head: "Created", cell: (r) => time(r.created_at) }, { head: "By", cell: (r) => r.created_by },
        { head: "Commentary", cell: (r) => (r.mode === "claude" ? "Claude" : "Template (offline)") },
        { head: "Download", cell: (r) => <span className="meta">{(["html", "xlsx", "md"] as const).map((f) => <a key={f} href={`/api/reports/${r.report_id}/download?format=${f}`} download aria-label={`Download ${r.title} as ${f}`}>{{ html: "HTML", xlsx: "Excel", md: "Markdown" }[f]}</a>)}</span> }]} />}</Data>
    </Card>
    {report && <Card wide title="Preview"><Answered>{report.markdown}</Answered></Card>}
  </div>;
}

export default function Assistant() {
  const res = useApi<{ mode: string; agents: Agent[] }>("/agents");
  const [key, setKey] = useState("");
  return (
    <Page title="AI assistant" intro="Answers come from governed queries that run with your own permissions">
      <Data of={res}>{({ mode, agents }) => {
        const agent = agents.find((a) => a.key === key) ?? agents[0];
        if (!agent) return <Problem message="Your role has no assistants." />;
        return <>
          {mode === "offline" && <div className="notice warning"><b>!</b><span><b>Offline mode.</b> No Claude credential is set, so keyword rules pick the queries and templates word the answers. The figures come from the warehouse; no AI model is involved.</span></div>}
          <div className="tabs" role="tablist">{agents.map((a) => <button key={a.key} role="tab" aria-selected={a.key === agent.key} onClick={() => setKey(a.key)}>{a.title}</button>)}</div>
          <Chat key={agent.key} agent={agent} mode={mode} />
          {agent.key === "reporting" && <Reports />}
        </>;
      }}</Data>
    </Page>
  );
}
