import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, Narrative, Overview, Run, RunEvent, schemeName } from "../api";
import { DocumentViewer } from "../components/DocumentViewer";
import { Tick } from "../components/Tick";

const STAGES = [
  { key: "detect", label: "Leads", counts: "lead" },
  { key: "plan", label: "Planned", counts: "planned" },
  { key: "investigate", label: "Requested", counts: "request" },
  { key: "check", label: "Document flags", counts: "flag" },
  { key: "cases", label: "Cases", counts: "case" },
];

const checkName: Record<string, string> = {
  paid_to_other_holder: "Paid into another holder's account",
  salary_to_other_holder: "Salary paid into another holder's account",
  claim_exceeds_receipts: "Claim exceeds its receipts",
  self_accepted_goods: "Goods accepted by the person who ordered them",
  payee_without_address: "Payee with no address on file",
  record_created: "Employee record created",
  bank_detail_change: "Bank details changed",
};

function DocLink({ id, onOpen }: { id: string; onOpen: (id: string) => void }) {
  return <button className="doc-link ref" onClick={() => onOpen(id)}>{id}</button>;
}

function EventRow({ e, onOpen }: { e: RunEvent; onOpen: (id: string) => void }) {
  const s = (k: string) => String(e[k] ?? "");
  let tick: "agreed" | "exception" | "noted" | "open" | null = null;
  let body: React.ReactNode = null;

  switch (e.kind) {
    case "run_started":
      body = <>Run started on the {s("dataset")} ledger with a budget of <span className="ref">{s("budget")}</span> units.</>;
      break;
    case "lead":
      tick = "open";
      body = <><strong>{schemeName[s("scheme")] ?? s("scheme")}</strong>. {s("why")}. <span className="muted">Next request <span className="ref">{(e.request as string[]).join(", ")}</span></span></>;
      break;
    case "planned":
      body = <>Planned <span className="ref">{s("entry")}</span> <span className="muted">for {schemeName[s("scheme")] ?? s("scheme")}</span></>;
      break;
    case "request":
      body = <>Requested supporting documents for <span className="ref">{s("entry")}</span></>;
      break;
    case "documents": {
      const docs = e.documents as { document_id: string; filename: string }[];
      body = <>{docs.length} documents received for <span className="ref">{s("entry")}</span>: {docs.slice(0, 4).map((d) => <span key={d.document_id}><DocLink id={d.document_id} onOpen={onOpen} /> </span>)}{docs.length > 4 ? <span className="muted">and {docs.length - 4} more</span> : null}</>;
      break;
    }
    case "units":
      body = <span className="muted">Units used so far: <span className="ref">{s("used")}</span></span>;
      break;
    case "flag":
      tick = "noted";
      body = <><strong>{checkName[s("check")] ?? s("check")}</strong>. {s("detail")} {e.person ? <span className="muted">({s("person")})</span> : null} <DocLink id={s("document_id")} onOpen={onOpen} /></>;
      break;
    case "case":
      tick = "exception";
      body = <>Case built against <Link to={`/cases/${s("person_id")}/${s("scheme")}`}><strong>{s("name")}</strong></Link>: {schemeName[s("scheme")] ?? s("scheme")}, citing <span className="ref">{(e.entries as string[]).length}</span> entries and <span className="ref">{(e.document_ids as string[]).length}</span> documents.</>;
      break;
    case "cleared":
      tick = "agreed";
      body = <>Cleared <span className="ref">{s("subject")}</span>. {s("reason")}</>;
      break;
    case "run_failed":
      tick = "exception";
      body = <span className="red">The run stopped: {s("error")}</span>;
      break;
    case "run_finished":
      body = <>Run finished with <span className="ref">{s("cases")}</span> cases and <span className="ref">{s("cleared")}</span> clearances.</>;
      break;
    default:
      return null;
  }
  return (
    <div className="event">
      <span className="seq ref">{e.seq}</span>
      <span>{tick ? <Tick kind={tick} /> : null}</span>
      <span>{body}</span>
    </div>
  );
}

export function Investigation({ overview }: { overview: Overview | null }) {
  const [runs, setRuns] = useState<Run[]>([]);
  const [runId, setRunId] = useState<string | null>(null);
  const [speed, setSpeed] = useState(25);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [summary, setSummary] = useState<Narrative | null>(null);
  const [budget, setBudget] = useState(0);
  const [doc, setDoc] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<"all" | "findings">("findings");

  const loadRuns = () => api.runs().then((r) => { setRuns(r); setRunId((id) => id ?? r[0]?.run_id ?? null); });
  useEffect(() => { loadRuns(); }, []);

  useEffect(() => {
    if (!runId) return;
    setEvents([]);
    setSummary(null);
    const live = runs.find((r) => r.run_id === runId)?.finished === false;
    const source = new EventSource(`/api/runs/${runId}/events?speed=${live ? 0 : speed}`);
    source.onmessage = (m) => setEvents((prev) => [...prev, JSON.parse(m.data)]);
    source.addEventListener("end", () => {
      source.close();
      api.runSummary(runId).then(setSummary).catch(() => undefined);
      loadRuns();
    });
    source.onerror = () => source.close();
    return () => source.close();
  }, [runId, speed]);

  const counts = useMemo(() => Object.fromEntries(STAGES.map((st) => [st.key, events.filter((e) => e.kind === st.counts).length])), [events]);
  const currentStage = [...events].reverse().find((e) => e.kind === "stage")?.stage as string | undefined;
  const shown = filter === "all" ? events : events.filter((e) => ["case", "cleared", "flag", "request", "documents", "run_started", "run_finished", "run_failed"].includes(e.kind));

  async function start() {
    if (budget > 0 && !window.confirm(`This run can spend up to ${budget} document request units on the ${overview?.dataset} engagement. Start it?`)) return;
    setError(null);
    try {
      const { run_id } = await api.startRun(budget);
      await loadRuns();
      setRunId(run_id);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div className="split">
      <section className="work page">
        <h1>Investigation</h1>
        <p className="lede">Each run screens the ledger, requests only the entries that can settle a lead, reads the documents and builds a case only when a document names the person.</p>

        <div className="toolbar">
          <select className="field" value={runId ?? ""} onChange={(e) => setRunId(e.target.value)} aria-label="Run">
            {runs.map((r) => <option key={r.run_id} value={r.run_id}>{r.run_id}{r.finished ? "" : " (running)"}</option>)}
          </select>
          <select className="field" value={speed} onChange={(e) => setSpeed(Number(e.target.value))} aria-label="Replay speed">
            <option value={5}>Replay at 5x</option>
            <option value={25}>Replay at 25x</option>
            <option value={200}>Replay at 200x</option>
          </select>
          <span style={{ flex: 1 }} />
          <label className="muted" htmlFor="budget">Units to spend</label>
          <input id="budget" className="field ref" type="number" min={0} max={300} value={budget} onChange={(e) => setBudget(Number(e.target.value))} style={{ width: 80 }} />
          <button className="btn primary" onClick={start} disabled={!!overview?.running}>{overview?.running ? "Run in progress" : "Start a run"}</button>
        </div>
        {error ? <p className="notice error">{error}</p> : null}

        <div className="stages" role="list">
          {STAGES.map((st) => (
            <div key={st.key} role="listitem" className={`stage ${currentStage === st.key ? "current" : ""}`}>
              <strong>{counts[st.key]}</strong>{st.label}
            </div>
          ))}
        </div>

        {summary ? (
          <div className="summary">
            <p style={{ margin: 0 }}>{summary.text}</p>
            <div className="source-note">Summary written by {summary.source} from the run log.</div>
          </div>
        ) : null}

        <div className="toolbar">
          <button className={`btn ${filter === "findings" ? "primary" : ""}`} onClick={() => setFilter("findings")}>Findings and requests</button>
          <button className={`btn ${filter === "all" ? "primary" : ""}`} onClick={() => setFilter("all")}>Every event</button>
          <span className="muted">{events.length} events</span>
        </div>
        {runs.length === 0 ? <p className="notice">No runs yet. Start a run with 0 units to rebuild the cases from the documents already held.</p> : null}
        <div className="stream" aria-live="polite">
          {shown.map((e) => <EventRow key={e.seq} e={e} onOpen={setDoc} />)}
        </div>
      </section>
      <aside className="source" aria-label="Source document">
        <DocumentViewer documentId={doc} />
      </aside>
    </div>
  );
}
