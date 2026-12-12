import type { ReactNode } from "react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert, Database } from "lucide-react";
import { api } from "./api";

export type Scalar = string | number | boolean | null;
export type Row = Record<string, Scalar>;
export type Transaction = Row & { correlation_id: string; status: string; factory: string };
export type Incident = Row & { id: string; status: string; title: string };
export type Metrics = {
  transactions: number; verified: number; failed: number; pending: number; open_incidents: number;
  delivery_rate: number | null; critical_incidents: number; average_restore_seconds: number | null;
  latest_reconciliation_accuracy: number | null; history: { time: string; received: number }[]; updated: string;
};

export function useData<T>(path: string) {
  return useQuery({ queryKey: [path], queryFn: () => api<T>(path), refetchInterval: 4000 });
}

function pretty(key: string) {
  return key.replaceAll("_", " ").replace(/^./, letter => letter.toUpperCase());
}

export function display(value: Scalar | undefined) {
  return value == null ? "Unavailable" : typeof value === "boolean" ? (value ? "Yes" : "No") : String(value);
}

export function Status({ value }: { value: Scalar | undefined }) {
  const text = display(value);
  const color = /healthy|verified|resolved|closed|running|^live$/i.test(text) ? "good"
    : /failed|dead-lettered|unavailable/i.test(text) ? "bad" : "neutral";
  return <span className={"pill " + color}><i />{text}</span>;
}

export function DataTable({ rows, columns }: { rows: Row[]; columns?: string[] }) {
  if (!rows.length) return <div className="empty"><Database size={20} />No records yet.</div>;
  const keys = columns ?? Object.keys(rows[0]);
  return <div className="table-scroll"><table><thead><tr>{keys.map(key => <th key={key}>{pretty(key)}</th>)}</tr></thead>
    <tbody>{rows.map((row, index) => <tr key={String(row.id ?? row.correlation_id ?? index) + index}>{keys.map(key =>
      <td key={key}>{key === "status" || key === "state" ? <Status value={row[key]} /> :
        key === "correlation_id" ? <Link className="mono" to={"/transactions/" + row[key]}>{display(row[key])}</Link> :
        key === "title" && typeof row.id === "string" ? <Link to={"/incidents/" + row.id}>{display(row[key])}</Link> :
        display(row[key])}</td>)}</tr>)}</tbody></table></div>;
}

export function Result<T>({ query, children }: { query: { data?: T; isPending: boolean; error: Error | null }; children: (data: T) => ReactNode }) {
  if (query.data === undefined && query.isPending) return <div className="skeleton" aria-label="Loading data" />;
  return <>{query.error && <p role="alert" className="error"><CircleAlert size={16} />{query.error.message}</p>}
    {query.data !== undefined && children(query.data)}</>;
}

export function Header({ name, description, children }: { name: string; description?: string; children?: ReactNode }) {
  return <header className="page-title"><div><h1>{name}</h1>{description && <p>{description}</p>}</div>{children}</header>;
}

export function Panel({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return <section className="panel"><header><h2>{title}</h2>{action}</header>{children}</section>;
}

export function GridPage({ name, path, description }: { name: string; path: string; description?: string }) {
  const query = useData<Row[]>(path);
  return <><Header name={name} description={description} /><Panel title={name}>
    <Result query={query}>{data => <DataTable rows={data} />}</Result></Panel></>;
}

export function useAction() {
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  async function run(action: () => Promise<unknown>, success = "Saved") {
    setBusy(true); setMessage(""); setFailed(false);
    try { await action(); setMessage(success); await client.invalidateQueries(); }
    catch (error) { setFailed(true); setMessage(error instanceof Error ? error.message : "Request failed"); }
    finally { setBusy(false); }
  }
  return { busy, run, feedback: message && <p className={failed ? "error" : "feedback"} role={failed ? "alert" : "status"}>{message}</p> };
}
