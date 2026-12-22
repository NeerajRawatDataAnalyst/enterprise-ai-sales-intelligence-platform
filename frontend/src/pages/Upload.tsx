import { useRef, useState, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, useApi } from "../api";
import { Badge, Card, Data, Page, Problem, Table } from "../components/ui";
import { num, words } from "../format";
import type { UploadFormat, UploadResult } from "../types";

export default function Upload() {
  const formats = useApi<UploadFormat[]>("/uploads/formats");
  const input = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [results, setResults] = useState<UploadResult[]>([]);

  async function run(work: () => Promise<void>) {
    setBusy(true); setError("");
    try { await work(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  const send = (files: FileList | null) => {
    if (!files?.length) return;
    const body = new FormData();
    for (const f of files) body.append("files", f);
    void run(async () => setResults((await api<{ files: UploadResult[] }>("/uploads", { method: "POST", body })).files));
    if (input.current) input.current.value = "";
  };
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); if (!busy) send(e.dataTransfer.files); };
  const start = () => run(async () => { await api("/pipeline/run", { method: "POST" }); navigate("/pipeline"); });

  return (
    <Page title="Data upload" intro="Add CSV or Excel files to the landing zone, then run the pipeline to load them">
      <div className={over ? "drop over" : "drop"} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
        <p>Drop files here, or</p>
        <input ref={input} className="sr" tabIndex={-1} id="files" type="file" multiple accept=".csv,.xlsx" aria-label="Choose files" onChange={(e) => send(e.target.files)} />
        <button className="primary" disabled={busy} onClick={() => input.current?.click()}>{busy ? "Working…" : "Choose files"}</button>
        <p className="muted">Up to 20 files. The layout is recognised from the column headings.</p>
      </div>
      {error && <Problem message={error} />}
      <div className="grid">
        {results.length > 0 && <Card wide title="Upload results">
          <Table caption="Upload results" rows={results} rowKey={(r) => r.file} columns={[{ head: "File", cell: (r) => r.file }, { head: "Result", cell: (r) => (r.accepted ? <Badge tone="good">Accepted</Badge> : <Badge tone="critical">Rejected</Badge>) },
            { head: "Details", cell: (r) => (r.accepted ? `${num(r.rows)} ${r.rows === 1 ? "row" : "rows"}, recognised as ${words(r.layout ?? "")}` : r.error) }]} />
          {results.some((r) => r.accepted) && <p style={{ marginTop: 12 }}><button className="primary" disabled={busy} onClick={() => void start()}>Run the pipeline now</button> <span className="muted">Rows are validated during the run.</span></p>}
        </Card>}
        <Card wide title="Accepted layouts" note="Column order does not matter and extra columns are ignored"><Data of={formats}>{(rows) => <Table caption="Accepted layouts" rows={rows} rowKey={(r) => r.name} columns={[
          { head: "Layout", cell: (r) => words(r.name) }, { head: "Loads into", cell: (r) => words(r.dataset) }, { head: "Column headings", cell: (r) => <code>{r.columns.join(", ")}</code> }]} />}</Data></Card>
      </div>
    </Page>
  );
}
