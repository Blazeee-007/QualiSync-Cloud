import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { download, write, type Session } from "./api";
import { DataTable, GridPage, Header, Panel, Result, Status, useAction, useData, type Row } from "./ui";

function notificationPath(row: { event: string; target: string }) {
  if (row.event === "Incident SLA breached") return "/incidents/" + row.target;
  return row.event.startsWith("Recovery") ? "/recovery" : "/users";
}

export function Notifications() {
  const notifications = useData<(Row & { id: string; event: string; target: string; created: string })[]>("/notifications");
  const action = useAction();
  return <><Header name="Notifications" />{action.feedback}
    <Panel title="Inbox"><Result query={notifications}>{rows => rows.length ? <ul className="health-list">
      {rows.map(row => <li key={row.id}>
        <div><Link to={notificationPath(row)}>{row.event}</Link>
          <div className="muted">{new Date(row.created).toLocaleString()}</div></div>
        {row.read_at ? <Status value="Read" /> : <button disabled={action.busy} onClick={() =>
          action.run(() => write("/notifications/" + row.id + "/read"), "Marked as read")}>Mark as read</button>}
      </li>)}
    </ul> : <div className="empty">Your inbox is empty.</div>}</Result></Panel>
  </>;
}

export function Identity({ user }: { user: Session }) {
  const administrator = user.permissions.includes("identity");
  const requests = useData<(Row & { id: string; requester: string; status: string })[]>("/access-requests");
  const action = useAction();
  const roles = ["Cloud Analyst", "Integration Engineer", "Security Analyst", "Operations Manager", "Read-Only Auditor"];
  return <>
    {administrator ? <GridPage name="Identity and Access" path="/users" /> : <Header name="Identity and Access" />}
    {action.feedback}
    {!administrator && <Panel title="Request a role change"><form className="panel-body" onSubmit={event => {
      event.preventDefault();
      const form = event.currentTarget;
      const data = Object.fromEntries(new FormData(form));
      void action.run(async () => {
        await write("/access-requests", "POST", data);
        form.reset();
      }, "Request submitted");
    }}>
      <label>Requested role<select name="role" required>
        {roles.filter(role => role !== user.role).map(role => <option key={role}>{role}</option>)}
      </select></label>
      <label>Business reason<textarea name="reason" required minLength={10} maxLength={500} /></label>
      <button className="primary" disabled={action.busy}>Submit request</button>
    </form></Panel>}
    <Panel title="Role requests"><Result query={requests}>{rows => <>
      <DataTable rows={rows} columns={["requester", "requested_role", "reason", "status", "reviewer", "created"]} />
      {administrator && rows.filter(row => row.status === "Pending" && row.requester !== user.username).map(row =>
        <div className="panel-body controls" key={row.id}>
          <span>{row.requester} requested {row.requested_role}</span>
          {(["Approved", "Denied"] as const).map(decision => <button key={decision} disabled={action.busy}
            onClick={() => action.run(() => write("/access-requests/" + row.id + "/decision", "POST", { decision }),
              "Decision recorded")}>{decision === "Approved" ? "Approve role change" : "Deny request"}</button>)}
        </div>)}
    </>}</Result></Panel>
  </>;
}

export function Reports() {
  const reconciliations = useData<(Row & { id: string; created: string })[]>("/reconciliation");
  const incidents = useData<(Row & { id: string; title: string })[]>("/incidents");
  const action = useAction();
  return <><Header name="Reports" />{action.feedback}
    <Panel title="Reconciliation reports"><Result query={reconciliations}>{rows => rows.length
      ? <ul className="health-list">{rows.map(row => <li key={row.id}>
        <span>{new Date(row.created).toLocaleString()}</span>
        <div className="controls">{(["csv", "pdf"] as const).map(format =>
          <button key={format} disabled={action.busy} onClick={() => action.run(
            () => download("/reports/reconciliation/" + row.id + "?format=" + format,
              "reconciliation-" + row.id + "." + format), "Report downloaded")}>{format.toUpperCase()}</button>)}</div>
      </li>)}</ul> : <div className="empty">Run reconciliation to generate a report.</div>}</Result></Panel>
    <Panel title="Incident reports"><Result query={incidents}>{rows => rows.length
      ? <ul className="health-list">{rows.map(row => <li key={row.id}>
        <Link to={"/incidents/" + row.id}>{row.title}</Link>
        <button disabled={action.busy} onClick={() => action.run(() =>
          download("/reports/incidents/" + row.id, "rca-" + row.id + ".md"), "Report downloaded")}>Download RCA</button>
      </li>)}</ul> : <div className="empty">Incident reports appear when delivery incidents are detected.</div>}</Result></Panel>
  </>;
}

export function useTheme() {
  const [theme, setTheme] = useState<"dark" | "light">(() =>
    window.localStorage.getItem("qualisync-theme") === "light" ? "light" : "dark");
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem("qualisync-theme", theme);
  }, [theme]);
  return { theme, setTheme };
}

export function Settings({ theme, setTheme }: ReturnType<typeof useTheme>) {
  return <><Header name="Settings" />
    <Panel title="Appearance">
      <div className="panel-body">
        <label>Theme<select value={theme} onChange={event => setTheme(event.target.value === "light" ? "light" : "dark")}>
          <option value="dark">Dark</option><option value="light">Light</option>
        </select></label>
      </div>
    </Panel>
    <Panel title="Workspace">
      <div className="panel-body"><p>Local simulation</p>
        <div className="flex flex-wrap items-center gap-2">
          <Link to="/integrations">Delivery policy</Link>
          <Link to="/reconciliation">Reconciliation schedule</Link>
          <Link to="/users">Account access</Link>
        </div>
      </div>
    </Panel>
  </>;
}
