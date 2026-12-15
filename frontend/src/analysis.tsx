import { useState, type FormEvent } from "react";
import { ArrowRight, Download, FileCheck2, Sparkles } from "lucide-react";
import { api, date, download, formValues, useCase, type Finding } from "./api";
import { Empty, Refs } from "./common";

function Findings({ findings }: { findings: Finding[] }) {
  return (
    <div className="panel">
      <h2>Analyst findings</h2>
      {findings.length ? (
        [...findings].reverse().map((f) => (
          <article key={f.id}>
            <div className="between">
              <span className="badge">{f.confidence} confidence</span>
              <small>{date(f.created)}</small>
            </div>
            <p>{f.claim}</p>
            {!f.valid && <p className="warning">Check cited evidence</p>}
            <Refs ids={f.refs} />
          </article>
        ))
      ) : (
        <Empty text="No findings recorded." />
      )}
    </div>
  );
}
function Insights() {
  const { data } = useCase();
  return (
    <div className="panel">
      <h2>Automated observations</h2>
      <p>
        Review each policy check and association against its source before
        drawing conclusions.
      </p>
      {!data.insights.length && (
        <Empty text="No policy checks or repeated associations found." />
      )}
      {data.insights.map((r, i) => (
        <article key={i}>
          <b>{r.title}</b>
          <p>{r.claim}</p>
          <Refs ids={r.refs} />
        </article>
      ))}
    </div>
  );
}

function Editor() {
  const { run, path, refresh, notify, data } = useCase();
  const [search, filter] = useState("");
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const { claim, confidence } = formValues(form);
    const refs = new FormData(form).getAll("refs").map(Number);
    run(async () => {
      if (!refs.length) throw Error("Select at least one supporting record.");
      await api(path, { action: "finding", claim, confidence, refs });
      await refresh();
      form.reset();
      filter("");
      notify("Analyst finding saved.");
    });
  }
  return (
    <form className="panel" onSubmit={submit}>
      <h2>New finding</h2>
      <label>
        Assessment
        <textarea name="claim" required rows={4} maxLength={5000} />
      </label>
      <label>
        Confidence
        <select name="confidence">
          <option>Low</option>
          <option>Medium</option>
          <option>High</option>
        </select>
      </label>
      <label>
        Supporting evidence
        <input
          type="search"
          placeholder="Filter records"
          value={search}
          onChange={(e) => filter(e.target.value)}
        />
      </label>
      <div className="scroll">
        {data.evidence
          .filter((e) => e.valid)
          .map((e) => {
            const title =
              "E" +
              e.id +
              " · " +
              e.subject +
              " · " +
              e.relation +
              " → " +
              e.object;
            return (
              <label
                className="check"
                key={e.id}
                hidden={!title.toLowerCase().includes(search.toLowerCase())}
              >
                <input type="checkbox" name="refs" value={e.id} />
                {title}
              </label>
            );
          })}
      </div>
      <button className="primary">
        <FileCheck2 />
        Save finding
      </button>
    </form>
  );
}
export function Assessments() {
  const { data, editable } = useCase();
  return (
    <div className="columns">
      <div className="stack">
        {editable && data.evidence.some((e) => e.valid) && <Editor />}
        <Findings findings={data.findings} />
      </div>
      <Insights />
    </div>
  );
}
interface Draft {
  model: string;
  refs: number[];
  considered: number[];
  observations: { id: number; text: string }[];
  interpretation: string;
  limitations: string;
  next_step: string;
}
export function Assistant() {
  const { user, data, path, run, go } = useCase();
  const [draft, setDraft] = useState<Draft>();
  const [provider, setProvider] = useState("gemini");
  const [selected, setSelected] = useState<number[]>([]);
  const [consent, setConsent] = useState(false);
  const cloud = provider === "gemini";
  const choices = data.gemini_choices ?? [];
  const hasEvidence = cloud
    ? choices.length > 0
    : data.evidence.some((e) => e.valid);
  const secureKeyInput = window.isSecureContext || user.gemini_configured;

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const values = formValues(form);
    const body = cloud
      ? {
          ...values,
          provider,
          consent,
          selection: choices.filter((row) => selected.includes(row.id)),
        }
      : { provider, mode: values.mode, question: values.question };
    const input = form.querySelector<HTMLInputElement>('input[name="api_key"]');
    if (input) input.value = "";
    setConsent(false);
    run(async () => {
      setDraft(undefined);
      setDraft(await api<Draft>(path + "/assistant", body));
    });
  }

  return (
    <div className="columns">
      <div className="stack">
        <form className="panel" onSubmit={submit}>
          <div className="between">
            <h2>Analyze evidence</h2>
            <span className="badge">
              {cloud ? user.gemini_model : user.model}
            </span>
          </div>
          <label>
            Analysis provider
            <select
              value={provider}
              onChange={(e) => {
                setProvider(e.target.value);
                setDraft(undefined);
                setSelected([]);
                setConsent(false);
              }}
            >
              <option value="gemini">Google Gemini · cloud</option>
              <option value="ollama">Ollama · local</option>
            </select>
          </label>
          {cloud ? (
            <>
              <p>
                Gemini has a free tier with usage limits. Paid Google projects
                may incur charges. Google may review free-tier submissions and
                use them to improve its products.
              </p>
              {!secureKeyInput ? (
                <p className="warning">
                  Open ShadowIntel on localhost or over HTTPS before entering a
                  key.
                </p>
              ) : user.gemini_configured ? (
                <small>Using the server’s Gemini key.</small>
              ) : (
                <>
                  <label>
                    Gemini API key
                    <input
                      name="api_key"
                      type="password"
                      autoComplete="off"
                      required
                      maxLength={512}
                      placeholder="Paste your Google AI Studio key"
                    />
                  </label>
                  <small>
                    <a
                      href="https://aistudio.google.com/api-keys"
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      Get an API key
                    </a>{" "}
                    Your key passes through this server for this request only.
                  </small>
                </>
              )}
            </>
          ) : (
            <p>
              Ollama receives the case question and excerpts from up to 20
              recent intact records on your configured server.
            </p>
          )}
          {hasEvidence ? (
            <>
              <label>
                Task
                <select name="mode" onChange={() => setConsent(false)}>
                  <option value="summary">Explain evidence</option>
                  <option value="gaps">Find evidence gaps</option>
                  <option value="brief">Draft a brief</option>
                </select>
              </label>
              <label>
                Focus (optional)
                <textarea
                  key={provider}
                  name="question"
                  maxLength={500}
                  onChange={() => setConsent(false)}
                />
              </label>
              {cloud && (
                <>
                  <div className="between">
                    <h3>Choose public observations</h3>
                    <span className="badge">
                      {selected.length} of 20 selected
                    </span>
                  </div>
                  <small>
                    Only the checked rows below, your task and your focus text
                    go to Google. File records and raw excerpts are excluded.
                  </small>
                  <div
                    className="scroll"
                    role="group"
                    aria-label="Public observations"
                  >
                    {choices.map((row) => (
                      <label key={row.id} className="check">
                        <input
                          type="checkbox"
                          checked={selected.includes(row.id)}
                          disabled={
                            selected.length >= 20 && !selected.includes(row.id)
                          }
                          onChange={(e) => {
                            setConsent(false);
                            setSelected(
                              e.target.checked
                                ? [...selected, row.id]
                                : selected.filter((id) => id !== row.id),
                            );
                          }}
                        />
                        <span>
                          <b>
                            E{row.id} · {row.subject} · {row.relation}
                          </b>
                          <br />
                          {row.observation}
                        </span>
                      </label>
                    ))}
                  </div>
                  <label className="check">
                    <input
                      type="checkbox"
                      required
                      checked={consent}
                      onChange={(e) => setConsent(e.target.checked)}
                    />
                    I approve sending this public information to Google. It
                    contains no personal, sensitive or confidential data.
                  </label>
                </>
              )}
              <button
                className="primary"
                disabled={
                  cloud && (!selected.length || !consent || !secureKeyInput)
                }
              >
                <Sparkles />
                {cloud ? "Send to Gemini" : "Run analysis"}
              </button>
            </>
          ) : (
            <Empty
              text={
                cloud
                  ? "Add an intact public observation in Collection, or choose Ollama for local file metadata."
                  : "Collect intact evidence to run analysis."
              }
            />
          )}
        </form>
        {draft && (
          <div className="panel">
            <span className="badge">
              {draft.model} · Unverified draft · {draft.considered.length}{" "}
              records considered
            </span>
            <h3>Evidence selected by the model</h3>
            {draft.observations.map((o) => (
              <article key={o.id}>
                {o.text}
                <Refs ids={[o.id]} />
              </article>
            ))}
            <h3>Model interpretation · unverified</h3>
            <p>{draft.interpretation}</p>
            <h3>Limitations</h3>
            <p>{draft.limitations}</p>
            <h3>Suggested check</h3>
            <p>{draft.next_step}</p>
            <p className="warning">
              Models can misread evidence or follow misleading source text.
              Review citations independently.
            </p>
            <button onClick={() => go("Assessments")}>
              Open assessments <ArrowRight />
            </button>
          </div>
        )}
      </div>
      <Insights />
    </div>
  );
}

export function Timeline() {
  const { data } = useCase();
  const [type, set] = useState("All events");
  const events = [
    {
      when: data.case.created,
      kind: "Case",
      title: "Investigation created",
      text: data.case.title,
      refs: [],
    },
    ...data.evidence.map((e) => ({
      when: e.collected,
      kind: "Evidence",
      title: e.subject + " · " + e.relation,
      text: e.object,
      refs: [e.id],
    })),
    ...data.findings.map((f) => ({
      when: f.created,
      kind: "Finding",
      title: "Analyst finding · " + f.confidence,
      text: f.claim,
      refs: f.refs,
    })),
  ]
    .filter((x) => type === "All events" || type === x.kind)
    .sort((a, b) => (b.when ?? "").localeCompare(a.when ?? ""));
  return (
    <div className="panel">
      <div className="between">
        <h2>Investigation history</h2>
        <select
          aria-label="Event type"
          value={type}
          onChange={(e) => set(e.target.value)}
        >
          {["All events", "Case", "Evidence", "Finding"].map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
      </div>
      <p>
        Newest first by recording time. Legacy entries without a timestamp
        appear last.
      </p>
      {!events.length && <Empty text="No matching events." />}
      {events.map((e, i) => (
        <div className="event" key={i}>
          <small>
            {date(e.when)} · {e.kind}
          </small>
          <b>{e.title}</b>
          <p>{e.text}</p>
          <Refs ids={e.refs} />
        </div>
      ))}
    </div>
  );
}

export function Reports() {
  const { data, path, run } = useCase();
  return (
    <div className="columns">
      <div className="stack">
        <div className="panel">
          <div className="kicker">Case #{data.case.id}</div>
          <h2>{data.case.title}</h2>
          <p>{data.case.question}</p>
          <div className="row">
            <span className="badge">{data.evidence.length} records</span>
            <span className="badge">{data.stats.sources} sources</span>
            <span className="badge">
              {data.findings.length}{" "}
              {data.findings.length === 1 ? "finding" : "findings"}
            </span>
          </div>
        </div>
        <Findings findings={data.findings} />
      </div>
      <div className="panel">
        <h2>Export case</h2>
        <p>
          Reports include automated observations for review. Unverified AI
          drafts are excluded.
        </p>
        {Object.entries({
          pdf: "Paginated investigation report",
          csv: "Spreadsheet with evidence and findings",
          json: "Case with full stored evidence",
          md: "Markdown report",
        }).map(([fmt, desc]) => (
          <button
            className="list-item"
            aria-label={"Download " + fmt.toUpperCase()}
            key={fmt}
            onClick={() => run(() => download(path, fmt))}
          >
            <span className="tile">
              <Download />
            </span>
            <span className="fill">
              <b>Download {fmt.toUpperCase()}</b>
              <small>{desc}</small>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
