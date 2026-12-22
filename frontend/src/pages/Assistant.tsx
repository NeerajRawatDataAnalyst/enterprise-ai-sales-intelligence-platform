import { useEffect, useRef, useState, type FormEvent } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api, useApi } from "../api";
import { Badge, Card, Data, Page, Problem, Table } from "../components/ui";
import { time } from "../format";
import type { Agent, Answer, Report, ReportInfo } from "../types";

type Message = { role: "user"; content: string } | { role: "assistant"; content: string; answer: Answer };

function Evidence({ answer: a }: { answer: Answer }) {
  return <>
    <div className="meta">
      <span>{a.mode === "claude" ? a.model : "Offline mode: keyword rules, not AI"}</span>
      {a.grounding.ok ? <Badge tone="good">{a.grounding.checked ? `${a.grounding.checked} figures match the data` : "No figures to check"}</Badge> : <Badge tone="warning">Not found in the data: {a.grounding.unsupported.join(", ")}</Badge>}
    </div>
    {a.calls.length > 0 && <details><summary className="meta">Data used ({a.calls.length} {a.calls.length === 1 ? "query" : "queries"})</summary>
      {a.calls.map((c, i) => <div key={i}><h3>{c.tool} {c.is_error && <Badge tone="critical">Refused or failed</Badge>}</h3><pre>{JSON.stringify({ request: c.args, result: c.data }, null, 1)}</pre></div>)}</details>}
  </>;
}

function Chat({ agent }: { agent: Agent }) {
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
  return <>
    <p className="muted">{agent.description}</p>
    <div className="chips">{agent.examples.map((x) => <button key={x} disabled={busy} onClick={() => void ask(x)}>{x}</button>)}</div>
    <div className="chat" aria-live="polite">
      {messages.map((m, i) => <div key={i} className={`msg ${m.role}`}>{m.role === "user" ? m.content : <><div className="md"><Markdown remarkPlugins={[remarkGfm]}>{m.content}</Markdown></div><Evidence answer={m.answer} /></>}</div>)}
      {busy && <div className="msg assistant" role="status"><span className="muted">Looking at the data…</span></div>}
      <div ref={end} />
    </div>
    {error && <Problem message={error} />}
    <form className="ask" onSubmit={submit}><input aria-label="Your question" placeholder="Ask about sales, markets or products" maxLength={2000} value={question} onChange={(e) => setQuestion(e.target.value)} /><button className="primary" disabled={busy || !question.trim()}>Ask</button></form>
  </>;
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
    {report && <Card wide title="Preview"><div className="md"><Markdown remarkPlugins={[remarkGfm]}>{report.markdown}</Markdown></div></Card>}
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
          {mode === "offline" && <div className="notice warning"><b>!</b><span><b>Offline mode.</b> No Claude credential is configured, so questions are matched to queries with keyword rules and answers come from templates. The figures come from the warehouse; no AI model is involved.</span></div>}
          <div className="tabs" role="tablist">{agents.map((a) => <button key={a.key} role="tab" aria-selected={a.key === agent.key} onClick={() => setKey(a.key)}>{a.title}</button>)}</div>
          <Chat key={agent.key} agent={agent} />
          {agent.key === "reporting" && <Reports />}
        </>;
      }}</Data>
    </Page>
  );
}
