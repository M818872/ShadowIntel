import { useEffect, useState, type FormEvent } from "react";
import { api, date, formValues, useWorkspace } from "./api";

type Member = { username: string; role: string; enabled: number };
type Event = {
  id: number;
  created: string;
  actor: string;
  action: string;
  case_id: number | null;
  detail: string;
};
function Roles({ value = "viewer" }: { value?: string }) {
  return (
    <label>
      Role
      <select name="role" defaultValue={value}>
        <option>viewer</option>
        <option>analyst</option>
        <option>admin</option>
      </select>
    </label>
  );
}

export function Administration() {
  const { user, run, notify } = useWorkspace();
  const [members, set] = useState<Member[]>([]),
    [events, log] = useState<Event[]>([]);
  async function reload() {
    set(await api("members"));
    log(await api("audit"));
  }
  useEffect(() => {
    run(reload);
  }, []);
  function submit(e: FormEvent<HTMLFormElement>, member?: Member) {
    e.preventDefault();
    const form = e.currentTarget,
      values = formValues(form);
    run(async () => {
      const body = member
        ? {
            username: member.username,
            enabled: !!values.enabled,
            role: values.role,
          }
        : values;
      await api("members", body);
      await reload();
      if (!member) form.reset();
      notify(
        member
          ? "Access updated. Existing sessions revoked."
          : "Member created.",
      );
    });
  }
  return (
    <>
      <div className="columns">
        <div className="panel">
          <h2>Workspace members</h2>
          {members.map((m) => (
            <article key={m.username + "-" + m.enabled + m.role}>
              <div className="between">
                <b>{m.username}</b>
                <span className="badge">{m.enabled ? m.role : "Disabled"}</span>
              </div>
              {m.username !== user.username && (
                <form onSubmit={(e) => submit(e, m)} className="row">
                  <Roles value={m.role} />
                  <label className="check">
                    <input
                      type="checkbox"
                      name="enabled"
                      defaultChecked={!!m.enabled}
                    />
                    Enabled
                  </label>
                  <button>Update access</button>
                </form>
              )}
            </article>
          ))}
        </div>
        <form className="panel" onSubmit={(e) => submit(e)}>
          <h2>Add a member</h2>
          <label>
            Username
            <input name="username" required maxLength={64} />
          </label>
          <Roles />
          <label>
            Initial password
            <input
              name="password"
              type="password"
              required
              minLength={14}
              maxLength={256}
              autoComplete="new-password"
            />
          </label>
          <small>
            Use at least 14 characters. Members can change their own password in
            Account.
          </small>
          <button className="primary">Add member</button>
        </form>
      </div>
      <div className="panel">
        <div className="between">
          <h2>Audit log</h2>
          <button onClick={() => run(reload)}>Refresh</button>
        </div>
        {events.map((e) => (
          <article key={e.id}>
            <div className="between">
              <b>
                {e.actor} · {e.action}
                {e.case_id ? " · #" + e.case_id : ""}
              </b>
              <small>{date(e.created)}</small>
            </div>
            {e.detail}
          </article>
        ))}
        {events.length > 0 && events.length % 100 === 0 && (
          <button
            onClick={() =>
              run(async () => {
                const older = await api<Event[]>(
                  "audit?before=" + events.at(-1)!.id,
                );
                log([...events, ...older]);
                if (!older.length) notify("No older events.");
              })
            }
          >
            Load older entries
          </button>
        )}
      </div>
    </>
  );
}

export function Account() {
  const { run, notify, user } = useWorkspace();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      const { current, password, confirm } = formValues(form);
      if (password !== confirm) throw Error("Passwords do not match");
      await api("password", { current, password });
      form.reset();
      notify("Password changed. Other sessions signed out.");
    });
  }
  return (
    <div className="columns">
      <div className="panel">
        <h2>{user.username}</h2>
        <p>
          {user.workspace} · {user.role}
        </p>
        <h3>Integrations</h3>
        <p>
          Google Gemini ·{" "}
          {user.gemini_configured
            ? "Server key configured"
            : "Enter a key in AI assistant"}
        </p>
        <p>Ollama · {user.model}</p>
        {Object.entries(user.providers).map(([name, enabled]) => (
          <p key={name}>
            {name} · {enabled ? "Key configured" : "Key missing"}
          </p>
        ))}
      </div>
      <form className="panel" onSubmit={submit}>
        <h2>Change password</h2>
        <label>
          Current password
          <input
            required
            name="current"
            type="password"
            autoComplete="current-password"
          />
        </label>
        <label>
          New password
          <input
            required
            name="password"
            minLength={14}
            maxLength={256}
            type="password"
            autoComplete="new-password"
          />
        </label>
        <label>
          Confirm new password
          <input
            required
            name="confirm"
            minLength={14}
            maxLength={256}
            type="password"
            autoComplete="new-password"
          />
        </label>
        <small>Use at least 14 characters.</small>
        <button className="primary">Change password</button>
      </form>
    </div>
  );
}
