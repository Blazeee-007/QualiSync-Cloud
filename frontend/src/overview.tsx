import { useEffect, useState } from "react";
import { Activity, ArrowRight, Cable, ChevronRight, CircleAlert, ListChecks, Siren, type LucideIcon } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DataTable, display, Header, Panel, Result, Status, useData, type Metrics, type Row, type Scalar, type Transaction } from "./ui";

const factories = ["Alpha", "Beta", "Gamma"];

export function Overview() {
  const [factory, setFactory] = useState("");
  const [serviceState, setServiceState] = useState("");
  const [range, setRange] = useState("60");
  const [clock, setClock] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setClock(Date.now()), 60000);
    return () => clearInterval(timer);
  }, []);
  const since = new Date(Math.floor(clock / 60000) * 60000 - Number(range) * 60000).toISOString();
  const metrics = useData<Metrics>("/metrics?" + new URLSearchParams({ factory, since }));
  const health = useData<Row[]>("/services");
  const recent = useData<Transaction[]>("/transactions?" + new URLSearchParams({ limit: "6", since, ...(factory ? { factory } : {}) }));
  const current = metrics.data;
  const cards: [string, Scalar | undefined, LucideIcon, string][] = [
    ["Transactions received", current?.transactions, Cable, "blue"],
    ["Verified deliveries", current?.verified, ListChecks, "green"],
    ["Dead-lettered", current?.failed, CircleAlert, "amber"],
    ["Open incidents", current?.open_incidents, Siren, "red"],
  ];
  return <>
    <Header name="Operations overview" description="Industrial integration reliability across the local simulation environment.">
      <div className="controls">
        <FactoryFilter value={factory} change={setFactory} />
        <select aria-label="Time range" value={range} onChange={event => setRange(event.target.value)}><option value="60">Last hour</option><option value="360">Last 6 hours</option><option value="1440">Last 24 hours</option></select>
      </div>
    </Header>
    <div className="cards">{cards.map(([label, value, Icon, tone]) => <div className="metric" key={label}>
      <span className={"metric-icon " + tone}><Icon size={17} /></span><span>{label}</span>
      <strong>{metrics.isPending ? "…" : display(value)}</strong>
    </div>)}</div>
    <div className="dashboard-grid">
      <Panel title="Transaction throughput" action={<span className="muted">Records per minute</span>}>
        <Result query={metrics}>{data => data.history.length ? <div className="chart">
          <ResponsiveContainer width="100%" height="100%"><AreaChart data={data.history}>
            <CartesianGrid stroke="#283248" vertical={false} />
            <XAxis dataKey="time" tickFormatter={stamp => new Date(stamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} minTickGap={28} stroke="#95a4be" />
            <YAxis allowDecimals={false} stroke="#95a4be" width={38} />
            <Tooltip labelFormatter={stamp => new Date(stamp).toLocaleString()} contentStyle={{ background: "#151f32", border: "1px solid #34445f", color: "#e1e9f7" }} />
            <Area type="linear" name="Received" dataKey="received" stroke="#63a9ff" fill="#244977" isAnimationActive={false} />
          </AreaChart></ResponsiveContainer></div> : <div className="empty chart"><Activity size={26} />No inspections in this time range.<Link to="/simulation">Open Simulation Lab <ArrowRight size={14} /></Link></div>}</Result>
      </Panel>
      <Panel title="Service health" action={<Link to="/services">View health <ChevronRight size={14} /></Link>}>
        <div className="panel-body">
          <select aria-label="Service health filter" value={serviceState} onChange={event => setServiceState(event.target.value)}>
            <option value="">All states</option><option value="healthy">Healthy</option>
            <option value="degraded">Degraded</option><option value="unavailable">Unavailable</option>
            <option value="unknown">Unknown</option>
          </select>
        </div>
        <Result query={health}>{data => {
          const visible = data.filter(row => !serviceState || row.state === serviceState);
          return visible.length ? <ul className="health-list">{visible.map(row => <li key={String(row.service)}>
            {row.service}<Status value={row.state} /></li>)}</ul> : <div className="empty">No services in this state.</div>;
        }}</Result>
        <div className="panel-foot">Verified delivery rate <strong>{current?.delivery_rate == null ? "Unavailable" : current.delivery_rate + "%"}</strong></div>
      </Panel>
    </div>
    <Panel title="Reliability"><Result query={metrics}>{data => <DataTable rows={[{
      critical_incidents: data.critical_incidents,
      mean_restore_time: data.average_restore_seconds == null ? null : data.average_restore_seconds + " s",
      latest_global_reconciliation: data.latest_reconciliation_accuracy == null ? null : data.latest_reconciliation_accuracy + "%",
      pending_transactions: data.pending,
    }]} />}</Result></Panel>
    <Panel title="Recent transactions" action={<Link to="/transactions">Transaction Explorer <ChevronRight size={14} /></Link>}>
      <Result query={recent}>{rows => <DataTable rows={rows} columns={["correlation_id", "factory", "machine", "status", "attempts", "received_at"]} />}</Result>
    </Panel>
    {current && <p className="muted">Last updated {new Date(current.updated).toLocaleTimeString()} · {current.pending} pending</p>}
  </>;
}

function FactoryFilter({ value, change }: { value: string; change: (value: string) => void }) {
  return <select aria-label="Factory" value={value} onChange={event => change(event.target.value)}>
    <option value="">All factories</option>{factories.map(item => <option key={item}>{item}</option>)}</select>;
}

export function Explorer() {
  const [factory, setFactory] = useState("");
  const [status, setStatus] = useState("");
  const [machine, setMachine] = useState("");
  const [error, setError] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [offset, setOffset] = useState(0);
  const equipment = useData<(Row & { factory: string; machine: string })[]>("/equipment");
  const search = new URLSearchParams({ offset: String(offset) });
  if (status) search.set("status", status);
  if (factory) search.set("factory", factory);
  if (machine) search.set("machine", machine);
  if (error) search.set("error_code", error);
  if (since) search.set("since", new Date(since + "T00:00:00").toISOString());
  if (until) search.set("until", new Date(until + "T23:59:59.999").toISOString());
  const rows = useData<Transaction[]>("/transactions?" + search);
  return <><Header name="Transaction Explorer" description="Trace inspections from gateway receipt through destination verification." />
    <Panel title="Inspection transactions"><div className="controls panel-body">
      <FactoryFilter value={factory} change={value => { setFactory(value); setMachine(""); setOffset(0); }} />
      <select aria-label="Status" value={status} onChange={event => { setStatus(event.target.value); setOffset(0); }}><option value="">All statuses</option>{["Queued", "Retrying", "Verified", "Dead-lettered", "Replayed"].map(item => <option key={item}>{item}</option>)}</select>
      <select aria-label="Machine" value={machine} onChange={event => { setMachine(event.target.value); setOffset(0); }}>
        <option value="">All machines</option>{equipment.data?.filter(row => !factory || row.factory === factory)
          .map(row => <option key={row.machine}>{row.machine}</option>)}
      </select>
      <select aria-label="Delivery error" value={error} onChange={event => { setError(event.target.value); setOffset(0); }}>
        <option value="">All delivery errors</option>
        {[401, 403, 404, 408, 409, 429, 500, 503, 504].map(code => <option key={code} value={code}>HTTP {code}</option>)}
      </select>
      <label>From <input type="date" value={since} max={until || undefined}
        onChange={event => { setSince(event.target.value); setOffset(0); }} /></label>
      <label>Through <input type="date" value={until} min={since || undefined}
        onChange={event => { setUntil(event.target.value); setOffset(0); }} /></label>
    </div><Result query={rows}>{data => <><DataTable rows={data} /><div className="pagination">
      <button onClick={() => setOffset(offset - 50)} disabled={!offset} title="Available after page one">Previous</button>
      <span>Page {offset / 50 + 1}</span><button onClick={() => setOffset(offset + 50)} disabled={data.length < 50} title="Available when more records may exist">Next</button>
    </div></>}</Result></Panel></>;
}

export function TransactionDetail() {
  const { id } = useParams();
  const query = useData<Transaction & { timeline: Row[]; payload: Row }>("/transactions/" + encodeURIComponent(id ?? ""));
  return <><Header name="Transaction details" description={id} /><Result query={query}>{row => <>
    <Panel title="Delivery timeline" action={<Status value={row.status} />}><DataTable rows={row.timeline} /></Panel>
    <Panel title="Validated inspection"><pre>{JSON.stringify(row.payload, null, 2)}</pre></Panel>
  </>}</Result></>;
}

function Quarantine() {
  const records = useData<Row[]>("/inspections/quarantine");
  return <Panel title="Quarantined imports">
    <Result query={records}>{rows => <DataTable rows={rows} columns={["created", "media_type", "size_bytes", "digest"]} />}</Result>
  </Panel>;
}

export function Queues({ canOperate }: { canOperate: boolean }) {
  const query = useData<Row>("/queues");
  return <><Header name="Message Queues" description="Tracked transaction and outbox counts from PostgreSQL." />
    <Panel title="Processing state"><Result query={query}>{row => <DataTable rows={[row]} />}</Result></Panel>
    {canOperate && <Quarantine />}</>;
}
