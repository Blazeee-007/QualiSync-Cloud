import { Component, type FormEvent, type ReactNode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Activity, ArrowRight, Bell, Boxes, ChevronRight, ClipboardList, Factory, Gauge, Layers3, ListChecks, LogOut, RefreshCw, Search, Settings as SettingsIcon, Shield, Siren, Users, Wrench, BookOpen, type LucideIcon } from "lucide-react";
import { api, liveEvents, revokeSession, setSession, type Session } from "./api";
import { Explorer, Overview, Queues, TransactionDetail } from "./overview";
import { Identity, Notifications, Reports, Settings, useTheme } from "./operations";
import { IncidentDetail, Integrations, Reconcile, RecoveryCenter, Runbooks, SimulationLab } from "./response";
import { GridPage, Header, Status, useAction, useData, type Metrics } from "./ui";
import "./style.css";

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 1000 } } });
const navigation: { group: string; items: [string, string, LucideIcon, string?][] }[] = [
  { group: "MONITOR", items: [["Overview", "/", Gauge], ["Service Health", "/services", Activity], ["Factories", "/factories", Factory], ["Transaction Explorer", "/transactions", Layers3], ["Message Queues", "/queues", Boxes], ["Data Reconciliation", "/reconciliation", ListChecks]] },
  { group: "RESPOND", items: [["Incidents", "/incidents", Siren], ["Recovery Center", "/recovery", RefreshCw], ["Security Operations", "/security", Shield, "security"], ["AI Copilot", "/copilot", Search], ["Runbooks", "/runbooks", BookOpen], ["Simulation Lab", "/simulation", Wrench]] },
  { group: "GOVERN", items: [["Integrations", "/integrations", Activity], ["Identity and Access", "/users", Users], ["Deployment History", "/deployments", Layers3], ["Reports", "/reports", ListChecks], ["Audit Logs", "/audit-logs", ClipboardList, "audit"], ["Settings", "/settings", SettingsIcon]] },
];

function Brand() {
  return <><span><Layers3 size={23} /></span><div>QualiSync <b>Cloud</b><small>INDUSTRIAL OPERATIONS</small></div></>;
}

function SignIn({ onLogin }: { onLogin: (user: Session) => void }) {
  const action = useAction();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void action.run(async () => {
      const user = await api<Session>("/auth/login", { method: "POST", body: JSON.stringify(Object.fromEntries(data)) });
      setSession(user);
      onLogin(user);
    });
  }
  return <main className="sign-in"><div className="sign-in-panel">
    <div className="brand"><Brand /></div>
    <h1>Sign in to your workspace</h1><p>Connect. Monitor. Investigate. Recover. Secure.</p>
    <form onSubmit={submit}><label>Username<input name="username" required autoComplete="username" /></label>
      <label>Password<input name="password" type="password" required autoComplete="current-password" /></label>
      {action.feedback}<button className="primary" disabled={action.busy}>{action.busy ? "Signing in…" : "Sign in"} <ArrowRight size={16} /></button></form>
    <p className="muted">Local simulation environment</p>
  </div></main>;
}

class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? <main className="sign-in"><div className="sign-in-panel"><h1>The console could not load</h1>
      <button onClick={() => window.location.reload()}>Reload console</button></div></main> : this.props.children;
  }
}

function Console({ user, logout, appearance }: { user: Session; logout: () => void; appearance: ReturnType<typeof useTheme> }) {
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const connection = useData<Metrics>("/metrics");
  const [streaming, setStreaming] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let cursor: string | undefined;
    async function connect() {
      while (!controller.signal.aborted) {
        try {
          const response = await liveEvents(controller.signal);
          if (!response.body) throw new Error("Streaming unavailable");
          setStreaming(true);
          const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
          let buffer = "";
          for (;;) {
            const frame = await reader.read();
            if (frame.done) break;
            buffer += frame.value;
            const events = buffer.split("\n\n");
            buffer = events.pop() ?? "";
            for (const event of events) {
              const next = event.match(/^data: (\d+)$/m)?.[1];
              if (!next || next === cursor) continue;
              cursor = next;
              void queryClient.invalidateQueries({
                predicate: query => /^(\/metrics|\/transactions|\/queues|\/incidents)/.test(String(query.queryKey[0])),
              });
            }
          }
        } catch {
          // The console continues polling while the stream reconnects.
        }
        if (controller.signal.aborted) break;
        setStreaming(false);
        await new Promise(resolve => setTimeout(resolve, 1500));
      }
    }
    void connect();
    return () => controller.abort();
  }, []);
  const allowed = (permission: string) => user.permissions.includes(permission);
  return <div className="layout">
    <aside><Link className="brand" to="/"><Brand /></Link>
      <nav aria-label="Main navigation">{navigation.map(group => {
        const items = group.items.filter(([, , , permission]) => !permission || allowed(permission));
        return items.length > 0 && <section className="nav-group" key={group.group}><h2>{group.group}</h2>{items.map(([label, path, Icon]) =>
          <NavLink end={path === "/"} key={path} to={path}><Icon size={17} /><span>{label}</span></NavLink>)}</section>;
      })}</nav>
      <div className="profile"><div className="avatar">{user.username.slice(0, 2).toUpperCase()}</div>
        <div><strong>{user.username}</strong><small>{user.role}</small></div><button onClick={logout} title="Sign out" aria-label="Sign out"><LogOut size={17} /></button></div>
    </aside>
    <div className="workspace">
      <div className="topbar"><span className="breadcrumb"><Layers3 size={16} /> Workspace <ChevronRight size={14} /> Operations</span>
        <form onSubmit={event => { event.preventDefault(); if (search.trim()) navigate("/transactions/" + encodeURIComponent(search.trim())); }}>
          <Search size={16} /><input aria-label="Find transaction by correlation ID" placeholder="Find correlation ID" value={search} onChange={event => setSearch(event.target.value)} />
        </form>
        <Link to="/notifications" aria-label="Notifications"><Bell size={18} /></Link>
        <span className="environment">LOCAL SIMULATION</span><Status value={connection.error ? "Unavailable" : streaming ? "Live" : connection.isPending ? "Connecting" : "Polling"} />
      </div>
      <main className="content"><Routes>
        <Route path="/" element={<Overview />} />
        <Route path="/services" element={<GridPage key="services" name="Service Health" path="/services" description="Live dependency checks for the local stack." />} />
        <Route path="/factories" element={<GridPage key="factories" name="Factories" path="/factories" description="Synthetic facilities and their observed inspection counts." />} />
        <Route path="/transactions" element={<Explorer />} /><Route path="/transactions/:id" element={<TransactionDetail />} />
        <Route path="/queues" element={<Queues canOperate={allowed("operate")} />} /><Route path="/reconciliation" element={<Reconcile allowed={allowed("operate")} />} />
        <Route path="/incidents" element={<GridPage key="incidents" name="Incidents" path="/incidents" description="Failures grouped by factory and observed destination response." />} />
        <Route path="/copilot" element={<GridPage key="copilot" name="AI Copilot" path="/incidents" description="Choose an incident to review evidence, diagnostic rules, and available provider drafts." />} />
        <Route path="/incidents/:id" element={<IncidentDetail permissions={user.permissions} />} />
        <Route path="/recovery" element={<RecoveryCenter user={user} />} />
        <Route path="/runbooks" element={<Runbooks />} /><Route path="/simulation" element={<SimulationLab allowed={allowed("operate")} />} />
        <Route path="/integrations" element={<Integrations canConfigure={allowed("configure")} />} />
        {allowed("security") && <Route path="/security" element={<GridPage key="security" name="Security Operations" path="/security" />} />}
        <Route path="/users" element={<Identity user={user} />} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/settings" element={<Settings {...appearance} />} />
        <Route path="/deployments" element={<GridPage key="deployments" name="Deployment History" path="/deployments" description="Recorded deployment validation and pipeline evidence." />} />
        {allowed("audit") && <Route path="/audit-logs" element={<GridPage key="audit" name="Audit Logs" path="/audit-logs" />} />}
        <Route path="*" element={<><Header name="Page unavailable" /><Link to="/">Back to overview</Link></>} />
      </Routes></main>
    </div>
  </div>;
}

function App() {
  const [user, setUser] = useState<Session | null>(null);
  const appearance = useTheme();
  function logout() { void revokeSession().catch(() => undefined); queryClient.clear(); setUser(null); }
  useEffect(() => {
    window.addEventListener("qualisync-session-expired", logout);
    return () => window.removeEventListener("qualisync-session-expired", logout);
  }, []);
  return user ? <Console user={user} logout={logout} appearance={appearance} /> : <SignIn onLogin={setUser} />;
}

createRoot(document.getElementById("root")!).render(<ErrorBoundary><QueryClientProvider client={queryClient}><BrowserRouter><App /></BrowserRouter></QueryClientProvider></ErrorBoundary>);
