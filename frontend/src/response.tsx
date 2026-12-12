import { useState } from "react";
import { ArrowRight, ChevronRight, Sparkles } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { api, download, write, type Session } from "./api";
import { DataTable, Header, Panel, Result, Status, useAction, useData, type Incident, type Row, type Transaction } from "./ui";

type Simulation = { enabled: boolean; state: string; rate: number; erp_mode: string; factory_mode: string; relay_paused: boolean };
type Diagnosis = { hypothesis: string; mode: string; limitation: string; runbook: string; approval: string; verification: string; evidence: Row[]; provider_configured: boolean; provider_draft: string | null };

export function SimulationLab({ allowed }: { allowed: boolean }) {
  const query = useData<Simulation>("/simulation");
  const action = useAction();
  const [selected, select] = useState("auth");
  const [sourceMode, setSourceMode] = useState("invalid_json");
  const [rate, setRate] = useState("1");
  const change = (payload: object) => action.run(() => write("/simulation", "PATCH", payload));
  return <><Header name="Simulation Lab" description="Control synthetic factories and inject failures into the bundled ERP." />
    {!allowed && <p className="muted">Your role has read-only access to these controls.</p>}
    {action.feedback}
    <Result query={query}>{data => !data.enabled ? <Panel title="Simulation controls">
      <div className="empty">Failure injection and factory generation are disabled in hosted mode.</div>
    </Panel> : <div className="dashboard-grid">
      <Panel title="Factory simulators" action={<Status value={data.state} />}>
        <div className="panel-body"><p>Factory Alpha, Beta and Gamma generate inspections at {data.rate} per second per factory when running.</p>
          <div className="controls">{[["Start / resume", "running"], ["Pause", "paused"], ["Stop", "stopped"]].map(([label, state]) =>
            <button key={state} disabled={!allowed || action.busy || data.state === state} onClick={() => change({ state })}>{label}</button>)}</div>
          <form className="controls" onSubmit={event => { event.preventDefault(); void change({ rate: Number(rate) }); }}>
            <label>Records/sec/factory <input type="number" value={rate} onChange={event => setRate(event.target.value)} min="0.1" max="8" step="0.1" required /></label>
            <button disabled={!allowed || action.busy}>Apply rate</button>
          </form>
        </div>
      </Panel>
      <Panel title="Simulated ERP" action={<Status value={data.erp_mode} />}>
        <div className="panel-body"><p>New deliveries encounter the selected failure. Approved replay restores the simulator and queues affected inspections.</p>
          <div className="controls"><select aria-label="Failure scenario" value={selected} onChange={event => select(event.target.value)}>
            <option value="auth">Expired ERP token (401)</option><option value="rate">Rate limiting (429)</option><option value="server">Application error (500)</option>
            <option value="outage">Destination outage (503)</option><option value="timeout">Request timeout</option><option value="dropped">Missing receipt (404)</option>
          </select><button className="primary" disabled={!allowed || action.busy} onClick={() => change({ erp_mode: selected })}>Trigger failure</button>
          <button disabled={!allowed || action.busy || data.erp_mode === "healthy"} onClick={() => change({ erp_mode: "healthy" })}>Reset ERP</button></div>
        </div>
      </Panel>
      <Panel title="Factory inputs" action={<Status value={data.factory_mode} />}>
        <div className="panel-body"><p>Applies to new samples while the factories are running.</p>
          <div className="controls">
            <select aria-label="Factory input scenario" value={sourceMode} onChange={event => setSourceMode(event.target.value)}>
              <option value="invalid_json">Invalid JSON</option><option value="invalid_xml">Invalid XML</option>
              <option value="invalid_key">Invalid factory API key</option><option value="duplicate">Duplicate delivery</option>
            </select>
            <button disabled={!allowed || action.busy} onClick={() => change({ factory_mode: sourceMode })}>Set factory scenario</button>
            <button disabled={!allowed || action.busy || data.factory_mode === "normal"}
              onClick={() => change({ factory_mode: "normal" })}>Reset factory inputs</button>
          </div>
        </div>
      </Panel>
      <Panel title="Outbox relay" action={<Status value={data.relay_paused ? "Paused" : "Running"} />}>
        <div className="panel-body"><p>Pause new publications to build an outbox backlog. Workers can still finish messages already published.</p>
          <button disabled={!allowed || action.busy} onClick={() => change({ relay_paused: !data.relay_paused })}>
            {data.relay_paused ? "Resume publishing" : "Pause publishing"}
          </button>
        </div>
      </Panel>
    </div>}</Result></>;
}

const nextIncident: Record<string, string> = { Detected:"Acknowledged", Acknowledged:"Investigating", Investigating:"Mitigating", Mitigating:"Monitoring", Monitoring:"Resolved", Resolved:"Closed" };

export function IncidentDetail({ permissions }: { permissions: string[] }) {
  const { id } = useParams();
  const query = useData<Incident & { transactions: Transaction[]; timeline: Row[] }>("/incidents/" + id);
  const investigation = useData<Diagnosis>("/copilot/" + id);
  const lab = useData<Simulation>("/simulation");
  const action = useAction();
  const [notes, setNotes] = useState("");
  const [draft, setDraft] = useState<{ incident?: string; content: string } | null>(null);
  return <Result query={query}>{incident => <>
    <Header name={incident.title} description={incident.factory + " · " + incident.severity}><Status value={incident.status} /></Header>
    {action.feedback}
    <Panel title="Triage" action={<Status value={incident.sla_breached ? "SLA breached" : "Within SLA"} />}>
      <div className="panel-body">
        <p>Resolution target {new Date(String(incident.resolution_target)).toLocaleString()}</p>
        {permissions.includes("operate") && !["Resolved", "Closed"].includes(incident.status) ? <form
          key={JSON.stringify([id, incident.assignee, incident.severity, incident.root_cause])}
          onSubmit={event => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            void action.run(() => write("/incidents/" + id + "/triage", "PATCH", {
              severity: data.get("severity"), assignee: String(data.get("assignee")).trim() || null,
              root_cause: String(data.get("root_cause")).trim() || null,
            }), "Triage saved");
          }}>
          <div className="controls">
            <label>Severity<select name="severity" defaultValue={String(incident.severity)}>
              {["P1", "P2", "P3", "P4"].map(level => <option key={level}>{level}</option>)}
            </select></label>
            <label>Assigned operator<input name="assignee" maxLength={80} defaultValue={String(incident.assignee ?? "")} /></label>
          </div>
          <label>Confirmed root cause<textarea name="root_cause" maxLength={4000}
            defaultValue={String(incident.root_cause ?? "")} /></label>
          <button disabled={action.busy}>Save triage</button>
        </form> : <><p>Assigned operator {incident.assignee ?? "Unassigned"}</p><p>{incident.root_cause ?? "Root cause pending"}</p></>}
      </div>
    </Panel>
    <Panel title="Incident response" action={<button disabled={action.busy} onClick={() => action.run(() => download("/reports/incidents/" + id, "rca-" + id + ".md"), "Report downloaded")}>Download RCA</button>}>
      <div className="panel-body"><p>{incident.notes || "No investigation notes recorded."}</p>
        {permissions.includes("operate") && nextIncident[incident.status] && <label>Investigation notes<textarea maxLength={4000} value={notes} onChange={event => setNotes(event.target.value)} /></label>}
        <div className="controls">
          {permissions.includes("operate") && nextIncident[incident.status] &&
            <button disabled={action.busy} onClick={() => action.run(() => write("/incidents/" + id, "PATCH", { status: nextIncident[incident.status], notes }))}>Set {nextIncident[incident.status]}</button>}
          {lab.data?.enabled && permissions.includes("request") && !["Resolved", "Closed"].includes(incident.status) &&
            <button className="primary" disabled={action.busy} onClick={() => action.run(() => write("/recovery", "POST", { incident_id: id }), "Recovery requested")}>Request recovery</button>}
        </div>
      </div>
    </Panel>
    <Panel title="Affected inspections"><DataTable rows={incident.transactions} /></Panel>
    <Panel title="Incident activity"><DataTable rows={incident.timeline} /></Panel>
    <Panel title="Investigation assistant" action={<Sparkles size={16} />}>
      <Result query={investigation}>{data => <><div className="panel-body">
        <span className="muted">{data.mode}</span><p>{data.hypothesis} {data.limitation}</p>
        <p>{data.approval} {data.verification}</p>
        {data.provider_configured && <button disabled={action.busy} onClick={() => action.run(async () => {
          const result = await api<Diagnosis>("/copilot/" + id + "?generate=true");
          if (!result.provider_draft) throw new Error("Provider unavailable. Deterministic evidence is still available.");
          setDraft({ incident: id, content: result.provider_draft });
        }, "Draft generated")}>Generate provider draft</button>}
        {draft && draft.incident === id && <div><strong>Provider draft for analyst review</strong><p>{draft.content}</p></div>}
        <Link to={"/runbooks?" + new URLSearchParams({ search: data.runbook })}>{data.runbook} <ArrowRight size={14} /></Link>
      </div><DataTable rows={data.evidence} /></>}</Result>
    </Panel>
  </>}</Result>;
}

export function RecoveryCenter({ user }: { user: Session }) {
  const requests = useData<(Row & { id: string; incident_id: string })[]>("/recovery");
  const lab = useData<Simulation>("/simulation");
  const action = useAction();
  return <><Header name="Recovery Center" description="Approve scoped replay and verify delivery outcomes." />{action.feedback}
    <Result query={requests}>{data => data.length ? data.map(row => <Panel key={row.id} title={"Recovery " + row.id} action={<Status value={row.status} />}>
      <div className="panel-body"><p>Requested by {row.requester} {row.approver && " · Approved by " + row.approver}</p>
        <div className="controls"><Link to={"/incidents/" + row.incident_id}>Open incident <ChevronRight size={14} /></Link>
          {lab.data?.enabled && row.status === "Pending" && user.permissions.includes("approve") && row.requester !== user.username &&
            <button className="primary" disabled={action.busy} onClick={() => action.run(() => write("/recovery/" + row.id + "/approve"), "Replay queued")}>Approve and replay</button>}
          {row.status === "Executing" && user.permissions.includes("operate") &&
            <button disabled={action.busy} onClick={() => action.run(() => write("/recovery/" + row.id + "/verify"), "Verification checked")}>Verify delivery</button>}
        </div></div>
    </Panel>) : <Panel title="Recovery requests"><div className="empty">No requests. Open an incident with dead-lettered inspections to request replay.</div></Panel>}</Result></>;
}

export function Reconcile({ allowed }: { allowed: boolean }) {
  const query = useData<(Row & { id: string })[]>("/reconciliation");
  const schedule = useData<{ enabled: boolean; interval_minutes: number | null; next_run: string | null }>("/reconciliation/schedule");
  const action = useAction();
  return <><Header name="Data Reconciliation" description="Compare recorded inspection payloads with persisted ERP deliveries.">
    {allowed && <button className="primary" disabled={action.busy} onClick={() => action.run(() => write("/reconciliation"), "Reconciliation completed")}>Run reconciliation</button>}
    </Header>{action.feedback}
    <Panel title="Schedule"><Result query={schedule}>{data => <div className="panel-body">
      <p>{data.enabled && data.next_run ? "Next run " + new Date(data.next_run).toLocaleString() : "Schedule disabled"}</p>
      {allowed && <form className="controls" key={data.interval_minutes} onSubmit={event => {
        event.preventDefault();
        const minutes = Number(new FormData(event.currentTarget).get("interval_minutes"));
        void action.run(() => write("/reconciliation/schedule", "PUT", { enabled: true, interval_minutes: minutes }),
          "Schedule saved");
      }}>
        <label>Interval in minutes <input name="interval_minutes" type="number" min="1" max="10080"
          defaultValue={data.interval_minutes ?? 60} required /></label>
        <button disabled={action.busy}>Save schedule</button>
        {data.enabled && <button type="button" disabled={action.busy} onClick={() => action.run(
          () => write("/reconciliation/schedule", "PUT", { enabled: false, interval_minutes: data.interval_minutes }),
          "Schedule disabled")}>Disable schedule</button>}
      </form>}
    </div>}</Result></Panel>
    <Panel title="Reconciliation history"><Result query={query}>{rows => <>
      <DataTable rows={rows} />{rows[0] && <div className="panel-body controls">
        {(["csv", "pdf"] as const).map(format => <button key={format} disabled={action.busy}
          onClick={() => action.run(() => download("/reports/reconciliation/" + rows[0].id + "?format=" + format,
            "reconciliation-" + rows[0].id + "." + format), "Report downloaded")}>Download latest {format.toUpperCase()}</button>)}
      </div>}
    </>}</Result></Panel></>;
}

export function Integrations({ canConfigure }: { canConfigure: boolean }) {
  const policy = useData<{ source: string; destination: string; enabled: boolean; max_attempts: number }>("/integrations");
  const connectors = useData<Row[]>("/connectors");
  const action = useAction();
  const [attempts, setAttempts] = useState<string | null>(null);
  return <><Header name="Integrations" />{action.feedback}
    <Panel title="Delivery policy">
      <Result query={policy}>{data => <div className="panel-body">
        <p>{data.source} → {data.destination}</p>
        <p>Inspection intake <Status value={data.enabled ? "Enabled" : "Paused"} /></p>
        {canConfigure ? <>
          <button disabled={action.busy} onClick={() => action.run(
            () => write("/integrations", "PATCH", { enabled: !data.enabled }),
            data.enabled ? "Intake paused" : "Intake resumed",
          )}>{data.enabled ? "Pause intake" : "Resume intake"}</button>
          <form className="controls" onSubmit={event => {
            event.preventDefault();
            if (attempts === null) return;
            void action.run(async () => {
              await write("/integrations", "PATCH", { max_attempts: Number(attempts) });
              setAttempts(null);
            }, "Attempt limit saved");
          }}>
            <label>Maximum delivery attempts
              <input type="number" min="1" max="6" step="1" required disabled={action.busy}
                value={attempts ?? data.max_attempts} onChange={event => setAttempts(event.target.value)} />
            </label>
            <button type="submit" disabled={action.busy || attempts === null}>Save limit</button>
          </form>
        </> : <p>Maximum delivery attempts {data.max_attempts}</p>}
      </div>}</Result>
    </Panel>
    <Panel title="Connectors"><Result query={connectors}>{rows => <DataTable rows={rows} />}</Result></Panel>
  </>;
}

export function Runbooks() {
  const [search, setSearch] = useState(() => new URLSearchParams(window.location.search).get("search") ?? "");
  const books = useData<{ name: string; content: string }[]>("/runbooks?" + new URLSearchParams({ search }));
  return <><Header name="Runbooks" description="Search operating procedures shipped with the application.">
    <input aria-label="Search runbooks" placeholder="Search runbooks" value={search} onChange={event => setSearch(event.target.value)} />
    </Header><Result query={books}>{data => data.length ? data.map(book =>
      <Panel key={book.name} title={book.name}><pre className="runbook">{book.content}</pre></Panel>) : <div className="empty">No matching runbooks.</div>}</Result></>;
}
