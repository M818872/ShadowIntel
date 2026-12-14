import { lazy, Suspense, useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  ChartNoAxesCombined,
  ChevronRight,
  Database,
  FileText,
  FolderOpen,
  History,
  KeyRound,
  LayoutDashboard,
  LockKeyhole,
  LogOut,
  Menu,
  Network,
  Plus,
  Radio,
  Settings,
  ShieldCheck,
  Sparkles,
  UserCircle,
  X,
  type LucideIcon,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";
import {
  api,
  formValues,
  setIdentity,
  Workspace,
  type User,
  type Page,
  type Entry,
  type Snapshot,
  type Evidence,
} from "./api";
import { Brand, Detail, Globe, Start } from "./common";
import { Overview, Investigations, Collection, Vault } from "./research";
import { Assessments, Assistant, Reports, Timeline } from "./analysis";
import { Account, Administration } from "./people";

const Relationships = lazy(() => import("./network"));
const pages: [Page, LucideIcon][] = [
  ["Overview", LayoutDashboard],
  ["Investigations", FolderOpen],
  ["Collection", Radio],
  ["Evidence vault", Database],
  ["Relationships", Network],
  ["Timeline", History],
  ["Assessments", ChartNoAxesCombined],
  ["AI assistant", Sparkles],
  ["Reports", FileText],
];

function Login({ signedIn }: { signedIn: (user: User) => void }) {
  const [error, setError] = useState(""),
    [pending, setPending] = useState(false),
    [visible, show] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setPending(true);
    setError("");
    try {
      await api("login", formValues(e.currentTarget));
      signedIn(await api<User>("me"));
    } catch (ex) {
      setError((ex as Error).message);
    } finally {
      setPending(false);
    }
  }
  return (
    <main className="login">
      <section className="splash">
        <Brand />
        <Globe />
        <div className="splash-copy">
          <div className="kicker">
            <span />
            Investigations
          </div>
          <h2>Follow the evidence.</h2>
          <p>
            Explore public records, trace connections and document your findings
            in one workspace.
          </p>
        </div>
      </section>
      <section className="access">
        <form onSubmit={submit}>
          <div className="tile">
            <LockKeyhole />
          </div>
          <h1>Sign in</h1>
          <p>Access your investigation workspace.</p>
          <label>
            Workspace
            <input
              required
              name="workspace"
              defaultValue="default"
              autoCapitalize="none"
            />
          </label>
          <label>
            Username
            <input
              required
              name="username"
              autoComplete="username"
              autoCapitalize="none"
            />
          </label>
          <label>
            Password
            <div className="password">
              <input
                required
                name="password"
                type={visible ? "text" : "password"}
                autoComplete="current-password"
              />
              <button
                type="button"
                className="plain"
                onClick={() => show(!visible)}
              >
                {visible ? "Hide" : "Show"}
              </button>
            </div>
          </label>
          {error && <p role="alert">{error}</p>}
          <button disabled={pending} className="primary">
            {pending ? "Signing in…" : "Sign in"}
            <ArrowRight />
          </button>
          <small>
            <ShieldCheck /> Authorized users only
          </small>
        </form>
      </section>
    </main>
  );
}

function Shell({ user, signOut }: { user: User; signOut: () => void }) {
  const [page, setPage] = useState<Page>("Overview"),
    [cases, setCases] = useState<Entry[]>([]),
    [data, setData] = useState<Snapshot | null>(null);
  const [busy, setBusy] = useState(false),
    [notice, setNotice] = useState<{ message: string; warn: boolean }>(),
    [drawer, toggle] = useState(false),
    [record, inspect] = useState<Evidence>();
  const key = "shadowintel-case-" + user.id;
  const editable = user.role !== "viewer";
  const path = "cases/" + data?.case.id;
  function notify(message: string, warn = false) {
    setNotice({ message, warn });
    window.scrollTo(0, 0);
  }
  async function run(task: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setNotice(undefined);
    try {
      await task();
    } catch (ex) {
      notify((ex as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  function go(next: Page) {
    setPage(next);
    setNotice(undefined);
    toggle(false);
    window.scrollTo(0, 0);
  }
  async function refresh(
    id = data?.case.id ?? Number(localStorage.getItem(key)),
  ) {
    const list = await api<Entry[]>("cases");
    const cid = list.find((c) => c.id === id)?.id || list[0]?.id;
    const current = cid ? await api<Snapshot>("cases/" + cid) : null;
    if (cid) localStorage.setItem(key, String(cid));
    setCases(list);
    setData(current);
  }
  useEffect(() => {
    void run(() => refresh());
  }, []);
  function open(id: number) {
    void run(async () => {
      await refresh(id);
      go("Overview");
    });
  }
  function link([name, Icon]: [Page, LucideIcon]) {
    return (
      <button
        key={name}
        aria-current={page === name ? "page" : undefined}
        onClick={() => go(name)}
      >
        <Icon />
        {name}
      </button>
    );
  }
  const content = () => {
    if (page === "Overview") return <Overview />;
    if (page === "Investigations") return <Investigations />;
    if (page === "Administration" && user.role === "admin")
      return <Administration />;
    if (page === "Account") return <Account />;
    if (!data) return <Start />;
    switch (page) {
      case "Collection":
        return <Collection />;
      case "Evidence vault":
        return <Vault />;
      case "Relationships":
        return (
          <Suspense fallback={<p>Loading graph…</p>}>
            <Relationships />
          </Suspense>
        );
      case "Timeline":
        return <Timeline />;
      case "Assessments":
        return <Assessments />;
      case "AI assistant":
        return <Assistant />;
      case "Reports":
        return <Reports />;
    }
  };
  return (
    <Workspace.Provider
      value={{
        user,
        editable,
        cases,
        data,
        path,
        run,
        busy,
        go,
        refresh,
        notify,
        open,
        inspect,
      }}
    >
      {busy && (
        <div role="status" className="progress">
          Working…
        </div>
      )}
      <div className="shell" inert={busy}>
        {drawer && (
          <button
            className="backdrop"
            aria-label="Close menu"
            onClick={() => toggle(false)}
          />
        )}
        <aside className={drawer ? "expanded" : ""}>
          <Brand />
          <nav>
            <small>Workspace</small>
            {pages.slice(0, 2).map(link)}
            <small>Investigation</small>
            {pages
              .slice(2)
              .filter(
                ([p]) =>
                  editable || (p !== "Collection" && p !== "AI assistant"),
              )
              .map(link)}
          </nav>
          <div className="bottom">
            <nav>
              {user.role === "admin" && link(["Administration", Settings])}
              {link(["Account", UserCircle])}
            </nav>
            <div className="user">
              <span>{user.username[0].toUpperCase()}</span>
              <div>
                <b>{user.username}</b>
                <small>{user.role}</small>
              </div>
              <button
                title="Sign out"
                aria-label="Sign out"
                onClick={() =>
                  run(async () => {
                    await api("logout", {});
                    signOut();
                  })
                }
              >
                <LogOut />
              </button>
            </div>
          </div>
        </aside>
        <main>
          <header>
            <button
              className="plain menu"
              aria-label="Menu"
              onClick={() => toggle(true)}
            >
              <Menu />
            </button>
            <div className="crumb">
              {user.workspace} <ChevronRight /> <strong>{page}</strong>
            </div>
            {data ? (
              <div className="switcher">
                <FolderOpen />
                <select
                  aria-label="Active investigation"
                  value={data.case.id}
                  onChange={(e) => open(Number(e.target.value))}
                >
                  {cases.map((c) => (
                    <option key={c.id} value={c.id}>
                      #{c.id} · {c.title}
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <small>
                <KeyRound /> {user.workspace}
              </small>
            )}
          </header>
          <section className="content" key={page + data?.case.id}>
            <div className="between heading">
              <div>
                <h1>{page === "Overview" ? "Investigation overview" : page}</h1>
                {data &&
                  ![
                    "Overview",
                    "Investigations",
                    "Administration",
                    "Account",
                  ].includes(page) && (
                    <p>
                      Case #{data.case.id} · {data.case.title}
                    </p>
                  )}
              </div>
              {editable && page === "Overview" && (
                <button
                  className="primary"
                  onClick={() => go("Investigations")}
                >
                  <Plus /> New investigation
                </button>
              )}
            </div>
            {notice && (
              <div
                className={"notice" + (notice.warn ? " warning" : "")}
                role="status"
              >
                {notice.message}
                <button
                  className="plain"
                  aria-label="Dismiss"
                  onClick={() => setNotice(undefined)}
                >
                  <X />
                </button>
              </div>
            )}
            {data?.evidence.some((e) => e.source.startsWith("synthetic:")) && (
              <p className="warning">
                This case contains synthetic training data.
              </p>
            )}
            {data?.evidence.some((e) => !e.valid) && (
              <p className="warning">
                Evidence mismatch detected. Check the vault before using this
                case.
              </p>
            )}
            {content()}
          </section>
        </main>
      </div>
      {record && <Detail record={record} close={() => inspect(undefined)} />}
    </Workspace.Provider>
  );
}

function App() {
  const [user, setUser] = useState<User | null>();
  function update(value?: User) {
    setIdentity(value);
    setUser(value ?? null);
  }
  useEffect(() => {
    const expired = () => update();
    window.addEventListener("expired", expired);
    api<User>("me").then(update).catch(expired);
    return () => window.removeEventListener("expired", expired);
  }, []);
  if (user === undefined) return <p>Opening workspace…</p>;
  return user ? (
    <Shell user={user} signOut={() => update()} />
  ) : (
    <Login signedIn={update} />
  );
}
createRoot(document.getElementById("root")!).render(<App />);
