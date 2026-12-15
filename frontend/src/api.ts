import { createContext, useContext } from "react";
export type User = {
  id: number;
  username: string;
  role: "admin" | "analyst" | "viewer";
  workspace: string;
  model: string;
  gemini_configured: boolean;
  gemini_model: string;
  providers: Record<string, boolean>;
};
export type Investigation = {
  id: number;
  title: string;
  question: string;
  created: string | null;
};
export type Entry = Investigation & { records: number; assessments: number };
export type Evidence = {
  id: number;
  subject: string;
  relation: string;
  object: string;
  source: string;
  collected: string;
  content: string;
  sha256: string;
  fingerprint: string;
  origin: string;
  valid: boolean;
};
export type Insight = { title: string; claim: string; refs: number[] };
export type Finding = {
  id: number;
  created: string | null;
  claim: string;
  confidence: string;
  refs: number[];
  valid: boolean;
};
export type Snapshot = {
  gemini_choices?: {
    id: number;
    subject: string;
    relation: string;
    observation: string;
  }[];
  case: Investigation;
  evidence: Evidence[];
  findings: Finding[];
  insights: Insight[];
  stats: { sources: number; entities: number; types: Record<string, number> };
};
export type Page =
  | "Overview"
  | "Investigations"
  | "Collection"
  | "Evidence vault"
  | "Relationships"
  | "Timeline"
  | "Assessments"
  | "AI assistant"
  | "Reports"
  | "Administration"
  | "Account";
export type Result = {
  saved: number;
  duplicates: number;
  errors: string[];
  empty: string[];
};
export const Workspace = createContext<{
  user: User;
  editable: boolean;
  cases: Entry[];
  data: Snapshot | null;
  path: string;
  busy: boolean;
  run: (task: () => Promise<void>) => void;
  notify: (message: string, warn?: boolean) => void;
  go: (page: Page) => void;
  refresh: (cid?: number) => Promise<void>;
  open: (id: number) => void;
  inspect: (record: Evidence) => void;
} | null>(null);
export function useWorkspace() {
  return useContext(Workspace)!;
}
export function useCase() {
  const workspace = useWorkspace();
  return { ...workspace, data: workspace.data! };
}
export function formValues(form: HTMLFormElement) {
  return Object.fromEntries(new FormData(form)) as Record<string, string>;
}
export function date(value: string | null) {
  if (!value) return "Date unavailable";
  return value.slice(0, 10) + " · " + value.slice(11, 19) + " UTC";
}
export const summary = (result: Result) =>
  [
    result.saved + " saved",
    result.duplicates + " duplicates",
    ...(result.empty.length
      ? ["No matches for " + result.empty.join(", ")]
      : []),
    ...result.errors,
  ].join(" · ");

let currentUser: number | undefined;
export function setIdentity(user?: User) {
  currentUser = user?.id;
}
async function request(path: string, body?: object) {
  const multipart = body instanceof FormData;
  const headers: Record<string, string> = { "X-ShadowIntel": "local" };
  if (currentUser) headers["X-User"] = String(currentUser);
  if (body && !multipart) headers["Content-Type"] = "application/json";
  const response = await fetch("/api/" + path, {
    headers,
    method: body ? "POST" : "GET",
    body: multipart ? body : JSON.stringify(body),
  });
  if (!response.ok) {
    if (response.status === 401 && currentUser) {
      setIdentity();
      window.dispatchEvent(new Event("expired"));
    }
    const issue = await response.json().catch(() => ({}));
    throw Error(issue.error || "Request failed (" + response.status + ")");
  }
  return response;
}
export async function api<T>(path: string, body?: object): Promise<T> {
  return (await request(path, body)).json();
}
export async function download(path: string, format: string) {
  const response = await request(path + "/report?format=" + format);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await response.blob());
  a.download = "shadowintel-" + path.split("/")[1] + "." + format;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
