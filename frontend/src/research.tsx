import { useState, type FormEvent } from "react";
import {
  ArrowRight,
  Box,
  Database,
  FileCheck2,
  FolderOpen,
  Globe2,
  Network,
  Plus,
  Search,
  ShieldCheck,
  UploadCloud,
} from "lucide-react";
import {
  api,
  date,
  formValues,
  summary,
  useCase,
  useWorkspace,
  type Result,
} from "./api";
import { Empty, Globe, Status } from "./common";

function Register({ recent = false }: { recent?: boolean }) {
  const { cases, open, go } = useWorkspace();
  const [search, setSearch] = useState("");
  const matches = recent
    ? cases.slice(0, 5)
    : cases.filter((c) =>
        (c.title + " " + c.question)
          .toLowerCase()
          .includes(search.toLowerCase()),
      );
  return (
    <div className="panel">
      <div className="between">
        <h2>{recent ? "Recent investigations" : "Case register"}</h2>
        {recent ? (
          <button className="plain" onClick={() => go("Investigations")}>
            View all <ArrowRight />
          </button>
        ) : (
          <span className="badge">{matches.length} cases</span>
        )}
      </div>
      {!recent && (
        <input
          type="search"
          value={search}
          placeholder="Search title or question"
          aria-label="Search cases"
          onChange={(e) => setSearch(e.target.value)}
        />
      )}
      {!matches.length && (
        <Empty
          text={
            cases.length
              ? "No cases match this search."
              : "No investigations yet."
          }
        />
      )}
      {matches.map((c) => (
        <button className="list-item" key={c.id} onClick={() => open(c.id)}>
          <span className="tile">
            <FolderOpen />
          </span>
          <span className="fill">
            <b>
              #{c.id} · {c.title}
            </b>
            <small>
              {recent
                ? c.records +
                  " records · " +
                  c.assessments +
                  (c.assessments === 1 ? " finding" : " findings")
                : c.question}
            </small>
          </span>
          <ArrowRight />
        </button>
      ))}
    </div>
  );
}
function Guided() {
  const { run, refresh, go, notify } = useWorkspace();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const { domain } = formValues(e.currentTarget);
    run(async () => {
      const { id } = await api<{ id: number }>("cases", { domain });
      await refresh(id);
      const result = await api<Result>("cases/" + id, {
        action: "collect",
        domain,
      });
      await refresh(id);
      go("Evidence vault");
      notify(summary(result), !!result.errors.length);
    });
  }
  return (
    <div className="panel guided">
      <Globe />
      <div className="kicker">Quick start</div>
      <h2>Investigate a domain</h2>
      <p>Create a case and look up public DNS and registration records.</p>
      <form onSubmit={submit} className="row">
        <input
          name="domain"
          required
          maxLength={253}
          placeholder="example.org"
          aria-label="Public domain"
        />
        <button className="primary">
          Create and collect <ArrowRight />
        </button>
      </form>
    </div>
  );
}
export function Overview() {
  const { data, editable, go, cases } = useWorkspace();
  const metrics = [
    { title: "Evidence records", n: data?.evidence.length, icon: Database },
    { title: "Entities", n: data?.stats.entities, icon: Network },
    { title: "Distinct sources", n: data?.stats.sources, icon: Globe2 },
    { title: "Analyst findings", n: data?.findings.length, icon: FileCheck2 },
  ];
  const types = Object.entries(data?.stats.types ?? {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6);
  return (
    <>
      {data ? (
        <div className="panel hero">
          <Globe />
          <div className="kicker">Active case · #{data.case.id}</div>
          <h2>{data.case.title}</h2>
          <p>{data.case.question}</p>
          <div className="row">
            {editable && (
              <button className="primary" onClick={() => go("Collection")}>
                <Plus />
                Collect evidence
              </button>
            )}
            <button onClick={() => go("Evidence vault")}>
              Open vault <ArrowRight />
            </button>
          </div>
        </div>
      ) : editable ? (
        <Guided />
      ) : (
        <Empty text="No investigations available in this workspace." />
      )}
      {data && (
        <div className="metrics">
          {metrics.map(({ title, n, icon: Icon }) => (
            <div key={title}>
              <span className="tile">
                <Icon />
              </span>
              <span>
                {title}
                <b>{n ?? 0}</b>
              </span>
            </div>
          ))}
        </div>
      )}
      <div className="columns">
        <Register recent />
        {data ? (
          <div className="panel">
            <div className="between">
              <h2>Evidence by type</h2>
              <span className="badge">
                {Object.keys(data.stats.types).length} types
              </span>
            </div>
            {types.length ? (
              types.map(([k, v]) => (
                <div className="bar" key={k}>
                  <div className="between">
                    {k}
                    <b>{v}</b>
                  </div>
                  <progress value={v} max={data.evidence.length} />
                </div>
              ))
            ) : (
              <Empty text="Add evidence to see the source breakdown." />
            )}
          </div>
        ) : (
          <div className="panel">
            <h2>Workspace activity</h2>
            <p>{cases.length} investigations</p>
            <p>
              Open a case to review evidence, explore relationships and export a
              report.
            </p>
          </div>
        )}
      </div>
      {data && editable && <Guided />}
    </>
  );
}

export function Investigations() {
  const { editable, run, go, refresh } = useWorkspace();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const values = formValues(e.currentTarget);
    run(async () => {
      const { id } = await api<{ id: number }>("cases", values);
      await refresh(id);
      go("Overview");
    });
  }
  return (
    <div className="columns">
      <Register />
      {editable && (
        <form className="panel" onSubmit={submit}>
          <h2>New investigation</h2>
          <label>
            Case title
            <input name="title" required maxLength={180} />
          </label>
          <label>
            Intelligence question
            <textarea name="question" required maxLength={3000} rows={5} />
          </label>
          <button className="primary">
            <Plus />
            Create case
          </button>
        </form>
      )}
    </div>
  );
}

const sources = {
  domain: [
    "Domain",
    "example.org",
    "Public DNS, DMARC and registry RDAP records.",
  ],
  email: [
    "Email security",
    "example.org",
    "Check MX, SPF, DMARC, MTA-STS and TLS reporting at this exact domain. Supply a known selector to include DKIM.",
  ],
  ip: [
    "IP address",
    "8.8.8.8",
    "Look up the public routing prefix and origin ASN with RIPEstat.",
  ],
  asn: [
    "Autonomous system",
    "AS15169",
    "Look up AS holder and announcement status with RIPEstat.",
  ],
  certificate: [
    "Certificates",
    "example.org",
    "Up to 50 exact-domain records from crt.sh transparency logs.",
  ],
  company: [
    "Company",
    "Legal entity name",
    "Up to 10 matching legal entities from the GLEIF register. Verify the legal name and jurisdiction.",
  ],
  news: [
    "News",
    "Company or topic",
    "Search the latest BBC Business and Technology feed titles and summaries for this phrase.",
  ],
};
type Kind = keyof typeof sources;

function Lookup() {
  const { path, run, user, refresh, go, notify } = useCase();
  const [kind, choose] = useState<Kind>("domain");
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const values = formValues(e.currentTarget);
    run(async () => {
      const result = await api<Result>(path, {
        ...values,
        kind,
        action: "collect",
        drop: !!values.drop,
        reputation: !!values.reputation,
        email: !!values.email,
        certificates: !!values.certificates,
      });
      await refresh();
      if (result.saved) go(kind === "email" ? "Assessments" : "Evidence vault");
      notify(summary(result), !!result.errors.length);
    });
  }
  return (
    <form className="panel" onSubmit={submit}>
      <h2>Public intelligence</h2>
      <label>
        Source
        <select value={kind} onChange={(e) => choose(e.target.value as Kind)}>
          {Object.entries(sources).map(([key, [name]]) => (
            <option value={key} key={key}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <p>{sources[kind][2]}</p>
      <label>
        {kind === "email" || kind === "certificate"
          ? "Mail or certificate domain"
          : sources[kind][0]}
        <input
          key={kind}
          required
          name="target"
          maxLength={253}
          placeholder={sources[kind][1]}
        />
      </label>
      {kind === "email" && (
        <label>
          DKIM selector (optional)
          <input name="selector" maxLength={63} />
        </label>
      )}
      {kind === "domain" && (
        <>
          <label className="check">
            <input type="checkbox" name="email" />
            Include email security checks
          </label>
          <label className="check">
            <input type="checkbox" name="certificates" />
            Include certificates
          </label>
        </>
      )}
      {kind === "ip" && (
        <label className="check">
          <input type="checkbox" name="drop" />
          Check Spamhaus DROP locally (no key required)
        </label>
      )}
      {(kind === "domain" || kind === "ip") && (
        <>
          <label className="check">
            <input type="checkbox" name="reputation" />
            Include reputation providers
          </label>
          <small>
            {Object.entries(user.providers)
              .map(([k, v]) => k + " · " + (v ? "configured" : "key missing"))
              .join(" / ")}
          </small>
        </>
      )}
      <button className="primary">
        <Search />
        Collect records
      </button>
    </form>
  );
}

function Files() {
  const { notify, run, path, refresh } = useCase();
  const [meta, setMeta] = useState<Record<string, unknown>>();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const save =
      (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "yes";
    if (save) data.append("save", "yes");
    run(async () => {
      const result = await api<{
        metadata: Record<string, unknown>;
        saved: number;
      }>(path + "/file", data);
      setMeta(result.metadata);
      if (save) {
        await refresh();
        notify(
          result.saved
            ? "File metadata saved."
            : "Duplicate metadata. Nothing new saved.",
        );
      }
    });
  }
  return (
    <form className="panel" onSubmit={submit}>
      <h2>Image and file analysis</h2>
      <p>
        Inspect authorized files on this server. Only metadata and hashes can be
        saved. The original file is discarded.
      </p>
      <label>
        File up to 10 MiB
        <input
          required
          name="file"
          type="file"
          onChange={() => setMeta(undefined)}
        />
      </label>
      <div className="row">
        <button value="inspect">
          <UploadCloud />
          Inspect file
        </button>
        {meta && (
          <button className="primary" value="yes">
            Save metadata
          </button>
        )}
      </div>
      {meta && <pre>{JSON.stringify(meta, null, 2)}</pre>}
    </form>
  );
}
function Manual() {
  const { run, notify, path, refresh } = useCase();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      const result = await api<{ saved: number }>(path, {
        action: "evidence",
        ...formValues(form),
      });
      await refresh();
      form.reset();
      notify(
        result.saved
          ? "Evidence saved."
          : "Duplicate evidence. Nothing new saved.",
      );
    });
  }
  return (
    <form onSubmit={submit} className="panel">
      <h2>Record a public source</h2>
      {Object.entries({
        source: "Source URL or citation",
        subject: "Subject",
        relation: "Relationship",
        object: "Related entity",
      }).map(([k, v]) => (
        <label key={k}>
          {v}
          <input name={k} required />
        </label>
      ))}
      <label>
        Evidence excerpt
        <textarea required name="content" maxLength={32000} />
      </label>
      <button className="primary">
        <Box />
        Save evidence
      </button>
    </form>
  );
}
export function Collection() {
  return (
    <div className="columns">
      <div className="stack">
        <Lookup />
        <Files />
      </div>
      <Manual />
    </div>
  );
}

export function Vault() {
  const { data, path, run, refresh, notify, inspect, go, editable } = useCase();
  const [search, setSearch] = useState(""),
    [type, setType] = useState("");
  const records = data.evidence
    .filter(
      (e) =>
        (!type || e.relation === type) &&
        [e.source, e.object, e.subject, e.relation, e.content, "E" + e.id]
          .join(" ")
          .toLowerCase()
          .includes(search.toLowerCase()),
    )
    .reverse();
  function verify() {
    run(async () => {
      const { records } = await api<{ records: { valid: boolean }[] }>(
        path + "/integrity",
      );
      const good = records.filter((e) => e.valid).length;
      await refresh();
      notify(
        good + " of " + records.length + " records match both hashes.",
        good !== records.length,
      );
    });
  }
  return (
    <div className="panel">
      <div className="between">
        <h2>
          {records.length} of {data.evidence.length} records
        </h2>
        <div className="row">
          <button onClick={verify}>
            <ShieldCheck />
            Verify integrity
          </button>
          {editable && (
            <button className="primary" onClick={() => go("Collection")}>
              <Plus />
              Add evidence
            </button>
          )}
        </div>
      </div>
      <div className="row filters">
        <input
          type="search"
          aria-label="Search evidence"
          value={search}
          placeholder="Search evidence, sources or IDs"
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          aria-label="Record type"
          value={type}
          onChange={(e) => setType(e.target.value)}
        >
          <option value="">All types</option>
          {Object.keys(data.stats.types).map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
      </div>
      {!records.length && <Empty text="No matching evidence." />}
      {records.map((e) => (
        <button
          key={e.id}
          className="list-item record"
          onClick={() => inspect(e)}
        >
          <span className="badge">E{e.id}</span>
          <span className="fill">
            <b>
              {e.subject} · {e.relation}
            </b>
            <span>{e.object}</span>
            <small>{date(e.collected)}</small>
          </span>
          <Status valid={e.valid} />
          <ArrowRight />
        </button>
      ))}
    </div>
  );
}
