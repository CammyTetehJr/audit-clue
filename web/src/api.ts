export type Usage = { metered_units: number; requests: number };

export type Overview = {
  dataset: string;
  usage: Usage | null;
  leads: number;
  flags: number;
  cases: number;
  cleared: number;
  documents: number;
  running: string | null;
  latest_run: string | null;
  narration: string;
};

export type Person = { person_id: string; name: string; title: string; employee_no?: string; status: "case" | "lead" | "cleared"; schemes: string[] };

export type ChecklistItem = { label: string; met: boolean; evidence: string[]; entries: string[] };

export type Case = {
  person_id: string;
  name: string;
  scheme: string;
  entries: string[];
  document_ids: string[];
  reasons: string[];
  checklist: ChecklistItem[];
};

export type DocumentMeta = { document_id: string; type: string; ref: string; format: string; filename: string; text: string };

export type LedgerRow = { entry: string; date: string; source: string; memo: string; amount: number; preparer: string; approver: string | null };

export type Bystander = { person_id: string; name: string; title: string; role: string; entries: number; reason: string };

export type CaseDetail = {
  case: Omit<Case, "checklist">;
  person: { name: string; title: string; employee_no: string } | null;
  reasoning: string;
  checklist: ChecklistItem[];
  documents: DocumentMeta[];
  ledger: LedgerRow[];
  why_not_them: Bystander[];
};

export type Clearance = { subject: string; reason: string };
export type Narrative = { text: string; source: string };
export type Run = { run_id: string; events: number; budget: number | null; started: string | null; finished: boolean; cases: number | null; cleared: number | null };
export type RunEvent = { seq: number; at: string; kind: string; [key: string]: unknown };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { headers: { "content-type": "application/json" }, ...init });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `${res.status} ${res.statusText}`);
  }
  return res.json();
}

export const api = {
  overview: () => request<Overview>("/api/overview"),
  people: () => request<Person[]>("/api/people"),
  cases: () => request<Case[]>("/api/cases"),
  caseDetail: (pid: string, scheme: string) => request<CaseDetail>(`/api/cases/${pid}/${scheme}`),
  caseSummary: (pid: string, scheme: string) => request<Narrative>(`/api/cases/${pid}/${scheme}/summary`),
  cleared: () => request<Clearance[]>("/api/cleared"),
  documentMeta: (id: string) => request<DocumentMeta>(`/api/documents/${id}/meta`),
  runs: () => request<Run[]>("/api/runs"),
  runSummary: (id: string) => request<Narrative>(`/api/runs/${id}/summary`),
  startRun: (budget: number) => request<{ run_id: string }>("/api/runs", { method: "POST", body: JSON.stringify({ budget }) }),
  accuse: (body: { person_id: string; scheme: string; reasoning: string; submit: boolean }) =>
    request<{ dry_run: boolean; body?: unknown; response?: unknown }>("/api/accuse", { method: "POST", body: JSON.stringify(body) }),
};

export const schemeName: Record<string, string> = {
  supplier_payments_redirected: "Supplier payments redirected",
  ghost_employees: "Ghost employees",
  ghost_employee: "Possible ghost employee",
  inflated_expenses: "Inflated expense claims",
  self_approved_payments: "Self-approved payments",
  self_approval_outside_delegation: "Self-approval outside delegation",
  fake_deliveries: "Deliveries that never arrived",
  paid_twice: "Invoice paid twice",
};
