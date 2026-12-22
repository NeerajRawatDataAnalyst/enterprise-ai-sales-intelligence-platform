import { useEffect, useState } from "react";
import { api, useApi } from "../api";
import { Badge, Card, Data, Page, Problem, statusTone, Table, Tile } from "../components/ui";
import { num, pct, time, words } from "../format";
import { useSession } from "../session";
import type { Run, RunDetail } from "../types";

const share = (part: number, all: number) => (all ? `${pct(part / all)} of rows received` : "");

function Detail({ id }: { id: string }) {
  const res = useApi<RunDetail>(`/pipeline/runs/${id}`);
  return <Data of={res}>{({ run, errors, checks, files, rejected_sample }) => <div className="grid" style={{ marginTop: 0 }}>
    {run.error && <div className="wide"><Problem message={run.error} /></div>}
    <Card title="Validation results" note={`Run ${id}`}><Table caption="Validation results" rows={errors} rowKey={(r) => r.dataset + r.reason_code} empty="No rows were rejected or corrected." columns={[{ head: "Dataset", cell: (r) => words(r.dataset) }, { head: "Reason", cell: (r) => words(r.reason_code) }, { head: "Rows", right: true, cell: (r) => num(r.record_count) }]} /></Card>
    <Card title="Quality checks"><Table caption="Quality checks" rows={checks} rowKey={(r) => r.check_name} empty="No new data, so no checks were needed." columns={[{ head: "Check", cell: (r) => words(r.check_name) }, { head: "Result", cell: (r) => <Badge tone={r.passed ? "good" : "critical"}>{r.passed ? "Passed" : `${num(r.failures)} failures`}</Badge> }]} /></Card>
    <Card wide title="Files in this run"><Table first={10} caption="Files" rows={files} rowKey={(r) => r.source_file} empty="No new files." columns={[{ head: "File", cell: (r) => <code>{r.source_file}</code> }, { head: "Dataset", cell: (r) => words(r.dataset) }, { head: "Status", cell: (r) => <Badge tone={statusTone(r.status)}>{words(r.status)}</Badge> }, { head: "Rows", right: true, cell: (r) => num(r.rows_received) }, { head: "Detail", cell: (r) => r.detail }]} /></Card>
    {rejected_sample.length > 0 && <Card wide title="Rejected rows" note="First 50. The full rows stay in staging.rejected_records."><Table caption="Rejected rows" rows={rejected_sample} rowKey={(r) => r.source_file + r.row_number} columns={[{ head: "File", cell: (r) => <code>{r.source_file}</code> }, { head: "Row", right: true, cell: (r) => num(r.row_number) }, { head: "Reasons", cell: (r) => r.reason_codes.split("|").map(words).join(", ") }]} /></Card>}
  </div>}</Data>;
}

export default function Pipeline() {
  const res = useApi<{ running: boolean; runs: Run[] }>("/pipeline/runs");
  const { me } = useSession();
  const [picked, setPicked] = useState<string>();
  const [error, setError] = useState("");
  const { reload } = res;
  const running = res.data?.running ?? false;
  useEffect(() => { if (!running) return; const t = setInterval(reload, 3000); return () => clearInterval(t); }, [running, reload]);
  async function start() {
    setError(""); setPicked(undefined);
    try { await api("/pipeline/run", { method: "POST" }); reload(); } catch (e) { setError((e as Error).message); }
  }
  return (
    <Page title="Pipeline monitoring" intro="Every load, what it accepted and what it refused" actions={<div>{" "}<button onClick={reload}>Refresh</button> {me?.permissions.includes("data:upload") && <button className="primary" disabled={running} onClick={() => void start()}>{running ? "Running…" : "Run pipeline"}</button>}</div>}>
      {error && <Problem message={error} />}
      {running && <div className="notice warning" role="status"><b>…</b><span>A run is in progress. This page refreshes by itself.</span></div>}
      <Data of={res}>{({ runs }) => {
        const run = runs.find((r) => r.batch_id === picked) ?? runs[0];
        if (!run) return <p className="muted">No runs yet.</p>;
        return <>
          <div className="tiles"><Tile label={picked ? "Selected run" : "Latest run"} value={<Badge tone={statusTone(run.status)}>{words(run.status)}</Badge>}>{time(run.started_at)}, {run.duration_seconds}s</Tile>
            <Tile label="Received" value={num(run.records_received)}>{num(run.files_processed)} new files, {num(run.files_skipped)} already loaded</Tile><Tile label="Processed" value={num(run.records_processed)} meter={run.records_received ? run.records_processed / run.records_received : null}>{share(run.records_processed, run.records_received)}</Tile><Tile label="Rejected" value={num(run.records_rejected)}>{share(run.records_rejected, run.records_received)}{run.files_rejected > 0 && `, and ${run.files_rejected} whole files`}</Tile><Tile label="Duplicates" value={num(run.records_duplicate)}>{share(run.records_duplicate, run.records_received)}</Tile></div>
          <div className="grid"><Card wide title="Runs"><Table first={5} caption="Runs" rows={runs} rowKey={(r) => r.batch_id} selected={run.batch_id} onRow={(r) => setPicked(r.batch_id)} columns={[
            { head: "Started", cell: (r) => time(r.started_at) }, { head: "Status", cell: (r) => <Badge tone={statusTone(r.status)}>{words(r.status)}</Badge> }, { head: "Started by", cell: (r) => r.trigger_source }, { head: "Received", right: true, cell: (r) => num(r.records_received) },
            { head: "Processed", right: true, cell: (r) => num(r.records_processed) }, { head: "Rejected", right: true, cell: (r) => num(r.records_rejected) }, { head: "Duplicates", right: true, cell: (r) => num(r.records_duplicate) }, { head: "Seconds", right: true, cell: (r) => r.duration_seconds }]} /></Card>
            <div className="wide"><Detail id={run.batch_id} /></div></div></>;
      }}</Data>
    </Page>
  );
}
