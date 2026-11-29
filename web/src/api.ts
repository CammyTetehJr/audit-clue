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
  run_progress: RunProgress | null;
  latest_run: string | null;
  narration: string;
};

export type RunProgress = { run_id: string; started: string | null; stage: string; requested: number; total: number | null; documents: number | null };

export type Person = { person_id: string; name: string; title: string; employee_no?: string; status: "case" | "lead" | "cleared"; schemes: string[] };
export type ChecklistItem = { label: string; met: boolean; evidence: string[]; entries: string[] };
export type Accusation = { id: string; at: string; correct: boolean | null } | null;

export type Case = {
  person_id: string;
  name: string;
  scheme: string;
  entries: string[];
  document_ids: string[];
  reasons: string[];
  checklist: ChecklistItem[];
  accusation: Accusation;
};

export type DocumentMeta = { document_id: string; type: string; ref: string; format: string; filename: string; text: string };
export type LedgerRow = { entry: string; date: string; source: string; memo: string; amount: number; preparer: string; approver: string | null };
export type Bystander = { person_id: string; name: string; title: string; role: string; entries: number; reason: string };

export type CaseDetail = {
  case: Omit<Case, "checklist" | "accusation">;
  person: { name: string; title: string; employee_no: string } | null;
  reasoning: string;
  checklist: ChecklistItem[];
  documents: DocumentMeta[];
  ledger: LedgerRow[];
  why_not_them: Bystander[];
  accusation: Accusation;
  document_labels: Record<string, string>;
};

export type AccusationBody = { name: string; employee_id: string; transaction_ids: string[]; document_ids: string[]; reasoning: string };
export type Clearance = { subject: string; reason: string };
export type Narrative = { text: string; source: string; labels?: Record<string, string>; pending?: boolean };
export type Run = { run_id: string; events: number; budget: number | null; started: string | null; finished: boolean; closed: boolean; summarised: boolean; cases: number | null; cleared: number | null };
export type AskResult = { question: string; sql: string; columns: string[]; rows: unknown[][]; rows_read: number; elapsed_ms: number };
export type RunEvent = { seq: number; at: string; kind: string; [key: string]: unknown };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { headers: { "content-type": "application/json" }, ...init });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `The server answered ${res.status} ${res.statusText}`);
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
  askExamples: () => request<{ available: boolean; examples: string[] }>("/api/ask/examples"),
  ask: (question: string) => request<AskResult>("/api/ask", { method: "POST", body: JSON.stringify({ question }) }),
  runSummary: (id: string) => request<Narrative>(`/api/runs/${id}/summary`),
  runLog: (id: string) => request<RunEvent[]>(`/api/runs/${id}/log`),
  startRun: (budget: number) => request<{ run_id: string }>("/api/runs", { method: "POST", body: JSON.stringify({ budget }) }),
  reviewAccusation: (person_id: string, scheme: string, reasoning: string) =>
    request<{ body: AccusationBody }>("/api/accuse", { method: "POST", body: JSON.stringify({ person_id, scheme, reasoning, submit: false }) }),
  submitAccusation: (person_id: string, scheme: string, reasoning: string) =>
    request<{ response: Record<string, unknown> }>("/api/accuse", { method: "POST", body: JSON.stringify({ person_id, scheme, reasoning, submit: true }) }),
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
  payee_at_own_address: "Payee set up at their own address",
  wires_to_unlisted_payee: "Wires to a payee that is not a supplier",
  stock_counted_up: "Stock counts that only find more",
  services_capitalised: "Services carried as assets",
  sales_without_shipment: "Sales booked without shipment",
  small_invoices_paid_at_once: "Small invoices paid at once",
};

export const checkName: Record<string, string> = {
  paid_to_other_holder: "Paid into another holder's account",
  salary_to_other_holder: "Salary paid into another holder's account",
  claim_exceeds_receipts: "Claim exceeds its receipts",
  self_accepted_goods: "Goods accepted by the person who ordered them",
  payee_without_address: "Payee with no address on file",
  record_created: "Employee record created",
  bank_detail_change: "Bank details changed",
  payee_at_employee_home: "Payee set up with an employee's home address",
  approval_recorded_by_other: "Approval recorded in another person's name",
  record_changed: "Value amended after the fact",
  count_outside_tolerance: "Count line outside the 2% tolerance",
  check_failed: "A check could not read some documents",
  released_without_shipment: "Released for billing with nothing shipped",
  count_amended_on_instruction: "Count changed to figures someone else sent",
  incentive_plan: "Bonus paid on the figure",
  bonus_met_on_credited_sales: "Bonus met only on sales later credited back",
  capitalised_without_request: "Carried to assets with no capital request",
  capitalised_with_request: "Carried to assets under a capital request",
  document_unread: "Documents no check reads",
  document_shape_changed: "A field the checks rely on is missing",
};

export const sentence = (snake: string) => snake.charAt(0).toUpperCase() + snake.slice(1).replace(/_/g, " ");

export const formatDate = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";

export const money = (n: number) => n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export type CaseState = "evidence" | "ready" | "accused" | "confirmed";

export function caseStatus(c: { checklist: ChecklistItem[]; accusation: Accusation }): { label: string; tone: string; state: CaseState } {
  if (c.accusation?.correct === true) return { label: "Accused, confirmed", tone: "success", state: "confirmed" };
  if (c.accusation) return { label: "Accused", tone: "accent", state: "accused" };
  if (c.checklist.every((i) => i.met)) return { label: "Ready to accuse", tone: "warning", state: "ready" };
  return { label: "Needs evidence", tone: "", state: "evidence" };
}

// What a run is doing now, in words.
export function stageText(stage: string, p: { requested?: number; total?: number | null; documents?: number | null }) {
  switch (stage) {
    case "detect": return "Screening the ledger";
    case "plan": return "Choosing which entries to request";
    case "investigate": return p.total ? `Requesting documents, ${p.requested ?? 0} of ${p.total}` : "Requesting documents";
    case "check": return p.documents ? `Checking ${p.documents.toLocaleString("en-US")} documents` : "Checking documents";
    case "cases": return "Building cases";
    case "summary": return "Writing the summary";
    default: return "Starting";
  }
}

export function duration(seconds: number) {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return m ? `${m}m ${String(s).padStart(2, "0")}s` : `${s}s`;
}
