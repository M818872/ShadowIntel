import { useEffect, useRef, type ReactNode } from "react";
import {
  ArrowRight,
  ShieldCheck,
  ShieldAlert,
  X,
  FolderPlus,
} from "lucide-react";
import { date, type Evidence, useWorkspace } from "./api";

export function Brand() {
  return (
    <div className="brand">
      <img alt="" src="/mark.svg" />
      ShadowIntel
    </div>
  );
}

export function Globe() {
  const arcs = [
    [99, 165, 235, 94, 386, 106],
    [99, 165, 174, 275, 328, 249],
    [235, 94, 302, 205, 386, 106],
    [142, 315, 232, 170, 328, 249],
    [99, 165, 307, 124, 383, 327],
    [142, 315, 277, 393, 383, 327],
  ];
  return (
    <svg className="globe" viewBox="0 0 480 480" aria-hidden="true">
      <defs>
        <radialGradient id="orb" cx=".36" cy=".18" r=".83">
          <stop stopColor="#377cff" stopOpacity=".45" />
          <stop offset="1" stopColor="#3375ff" stopOpacity=".02" />
        </radialGradient>
        <pattern id="dots" width="8" height="8" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1" fill="#90c5ff" opacity=".32" />
        </pattern>
      </defs>
      <circle cx="240" cy="240" r="190" fill="url(#orb)" />
      <circle cx="240" cy="240" r="190" fill="url(#dots)" />
      <g
        stroke="#7aadff"
        fill="none"
        transform="rotate(-24 240 240)"
        opacity=".36"
      >
        {[36, 76, 116, 152, 180, 190].map((r) => (
          <ellipse key={r} cx="240" cy="240" rx={r} ry="190" />
        ))}
        {[-155, -104, -52, 0, 52, 104, 155].map((y) => (
          <ellipse
            key={y}
            cx="240"
            cy={240 + y}
            rx={Math.sqrt(190 * 190 - y * y)}
            ry="15"
          />
        ))}
        <ellipse cx="240" cy="240" rx="236" ry="90" strokeDasharray="4 5" />
      </g>
      {arcs.map(([x, y, a, b, end, z], i) => (
        <g key={i}>
          <path
            d={["M", x, y, "Q", a, b - 95, end, z].join(" ")}
            fill="none"
            stroke="#8dccff"
            opacity=".82"
            strokeWidth="1.5"
          />
          {[
            [x, y],
            [end, z],
          ].map(([cx, cy], j) => (
            <g key={j}>
              <circle cx={cx} cy={cy} r="11" fill="#4e9bff" opacity=".28" />
              <circle cx={cx} cy={cy} r="4.3" fill="#ccf5ff" />
            </g>
          ))}
        </g>
      ))}
    </svg>
  );
}

export function Empty({ text }: { text: string }) {
  return (
    <div className="empty">
      <FolderPlus />
      {text}
    </div>
  );
}
export function Start() {
  const { go, editable } = useWorkspace();
  return (
    <div className="panel">
      <Empty text="Open an investigation to use this tool." />
      {editable && (
        <button className="primary" onClick={() => go("Investigations")}>
          New investigation <ArrowRight />
        </button>
      )}
    </div>
  );
}
export function Status({ valid }: { valid: boolean }) {
  return (
    <span className={"badge " + (valid ? "good" : "bad")}>
      {valid ? <ShieldCheck /> : <ShieldAlert />}
      {valid ? "Intact" : "Mismatch"}
    </span>
  );
}
export function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog ref={ref} onCancel={close} aria-label={title}>
      <div className="between">
        <h2>{title}</h2>
        <button className="plain" aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function Detail({
  record: e,
  close,
}: {
  record: Evidence;
  close: () => void;
}) {
  return (
    <Modal close={close} title={"Evidence E" + e.id}>
      <div className="row">
        <Status valid={e.valid} />
        <span className="badge">{e.origin}</span>
        <small>{date(e.collected)}</small>
      </div>
      <h3>
        {e.subject} → {e.object}
      </h3>
      <p>{e.relation}</p>
      <dl>
        {[
          ["Source", e.source],
          ["Content SHA-256", e.sha256],
          ["Record SHA-256", e.fingerprint],
        ].map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      <h3>Stored evidence</h3>
      <pre>{pretty(e.content)}</pre>
    </Modal>
  );
}
function pretty(value: string) {
  try {
    return JSON.stringify(JSON.parse(value), null, 2);
  } catch {
    return value;
  }
}
export function Refs({ ids }: { ids: number[] }) {
  const { data, inspect } = useWorkspace();
  return (
    <div className="row citations">
      {ids.map((id) => {
        const e = data?.evidence.find((x) => x.id === id);
        return e ? (
          <button key={id} onClick={() => inspect(e)}>
            E{id}
          </button>
        ) : (
          <span key={id}>E{id} unavailable</span>
        );
      })}
    </div>
  );
}
