import { ChevronDown, ChevronRight } from "lucide-react";
import { ReactNode, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, checkName, formatDate, Narrative, Run, RunEvent, schemeName } from "../api";
import { useOverview } from "../App";
import { DocumentLink } from "../components/documents";
import { Narration } from "../components/Narration";
import { StartRunButton } from "../components/StartRun";
import { Segmented, Skeleton, Status } from "../components/ui";

const STAGES = [
  { id: "detect", label: "Leads found", kind: "lead" },
  { id: "plan", label: "Requests planned", kind: "planned" },
  { id: "investigate", label: "Entries requested", kind: "request" },
  { id: "check", label: "Document findings", kind: "flag" },
  { id: "cases", label: "Cases built", kind: "case" },
] as const;

type Speed = "instant" | "25" | "5";

function useRunEvents(runId: string | undefined, speed: Speed, live: boolean, replayKey: number) {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (!runId) return;
    setEvents([]);
    setDone(false);
    const rate = live || speed === "instant" ? 0 : Number(speed);
    const source = new EventSource(`/api/runs/${runId}/events?speed=${rate}`);
    source.onmessage = (m) => setEvents((prev) => [...prev, JSON.parse(m.data)]);
    source.addEventListener("end", () => { source.close(); setDone(true); });
    source.onerror = () => { source.close(); setDone(true); };
    return () => source.close();
  }, [runId, speed, live, replayKey]);
  return { events, done };
}

const s = (e: RunEvent, k: string) => String(e[k] ?? "");

function describe(e: RunEvent): ReactNode {
  switch (e.kind) {
    case "lead":
      return <><strong>{schemeName[s(e, "scheme")] ?? s(e, "scheme")}.</strong> {s(e, "why")}.</>;
    case "planned":
      return <>Request <span className="id">{s(e, "entry")}</span> to test {(schemeName[s(e, "scheme")] ?? s(e, "scheme")).toLowerCase()}.</>;
    case "request":
      return <>Requested the documents behind <span className="id">{s(e, "entry")}</span>.</>;
    case "documents": {
      const docs = e.documents as { document_id: string }[];
      return <>Received {docs.length} documents for <span className="id">{s(e, "entry")}</span>.</>;
    }
    case "flag":
      return <><strong>{checkName[s(e, "check")] ?? s(e, "check")}.</strong> {s(e, "detail")}. <DocumentLink id={s(e, "document_id")} label="View document" /></>;
    case "case":
      return <><strong>{s(e, "name")}</strong>, {(schemeName[s(e, "scheme")] ?? s(e, "scheme")).toLowerCase()}. <Link to={`/cases/${s(e, "person_id")}/${s(e, "scheme")}`}>Open case</Link></>;
    case "cleared":
      return <><strong className="id">{s(e, "subject")}</strong> {s(e, "reason")}.</>;
    default:
      return null;
  }
}

function Group({ title, events, open: initiallyOpen = false }: { title: string; events: RunEvent[]; open?: boolean }) {
  const [open, setOpen] = useState(initiallyOpen);
  if (!events.length) return null;
  return (
    <div className="group">
      <button onClick={() => setOpen(!open)} aria-expanded={open}>
        {open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        <h3>{title}</h3>
        <span className="tertiary">{events.length}</span>
      </button>
      {open ? <div className="group-items">{events.map((e) => <div key={e.seq} className="activity"><span>{describe(e)}</span><span className="tertiary">{formatDate(e.at)}</span></div>)}</div> : null}
    </div>
  );
}

function RunDetail({ run }: { run: Run }) {
  const { reload } = useOverview();
  const [speed, setSpeed] = useState<Speed>("instant");
  const [replayKey, setReplayKey] = useState(0);
  const [summary, setSummary] = useState<Narrative | null>(null);
  const { events, done } = useRunEvents(run.run_id, speed, !run.finished, replayKey);

  useEffect(() => {
    setSummary(null);
    if (done && events.some((e) => e.kind === "run_finished")) {
      reload();
      api.runSummary(run.run_id).then(setSummary).catch(() => undefined);
    }
  }, [done, run.run_id]);

  const count = (kind: string) => events.filter((e) => e.kind === kind).length;
  const stage = [...events].reverse().find((e) => e.kind === "stage")?.stage;
  const finished = events.find((e) => e.kind === "run_finished");
  const failed = events.find((e) => e.kind === "run_failed");
  const of = (kind: string) => events.filter((e) => e.kind === kind);
  const units = [...events].reverse().find((e) => e.kind === "units");

  return (
    <div className="stack" style={{ ["--gap" as string]: "20px" }}>
      <div className="row" style={{ flexWrap: "wrap" }}>
        <div>
          <h2>Run of {formatDate(run.started)}</h2>
          <p className="secondary">
            Budget {run.budget ?? 0} units{units ? `, ${s(units, "used")} used in total on this engagement` : ""}.
          </p>
        </div>
        <span className="spacer" />
        {finished ? <Status tone="success">Finished</Status> : failed ? <Status tone="danger">Stopped</Status> : <Status tone="accent">{run.finished ? "Replaying" : "Running"}</Status>}
        {run.finished ? (
          <>
            <Segmented label="Playback speed" value={speed} onChange={(v) => { setSpeed(v); setReplayKey((k) => k + 1); }}
              options={[{ id: "instant", label: "Instant" }, { id: "25", label: "25x" }, { id: "5", label: "5x" }]} />
            <button className="btn small" onClick={() => setReplayKey((k) => k + 1)}>Replay</button>
          </>
        ) : null}
      </div>

      <div className="stepper">
        {STAGES.map((st) => (
          <div key={st.id} className={`step ${stage === st.id && !finished ? "active" : ""}`}>
            <span>{st.label}</span>
            <strong>{count(st.kind)}</strong>
          </div>
        ))}
      </div>

      {failed ? <div className="notice danger">The run stopped: {s(failed, "error")}</div> : null}

      {finished ? (
        <section className="panel">
          <div className="panel-head"><h2>Summary</h2></div>
          <div className="panel-body">
            <Narration narrative={summary} note="Written by {source} from this run's log. Numbers point to the source documents." />
          </div>
        </section>
      ) : null}

      <section className="panel">
        <div className="panel-head"><h2>Outcome</h2></div>
        <Group title="Cases built" events={of("case")} open />
        <Group title="Leads cleared" events={of("cleared")} open />
        {!of("case").length && !of("cleared").length ? <div className="panel-body secondary">{finished ? "This run built no cases." : "Cases appear here as the run reaches them."}</div> : null}
      </section>

      <section className="panel">
        <div className="panel-head"><h2>Activity</h2><span className="tertiary">{events.length} steps recorded</span></div>
        <Group title="Leads from the ledger" events={of("lead")} />
        <Group title="Requests planned" events={of("planned")} />
        <Group title="Documents requested" events={[...of("request"), ...of("documents")].sort((a, b) => a.seq - b.seq)} />
        <Group title="Document findings" events={of("flag")} />
      </section>
    </div>
  );
}

export function Runs() {
  const { runId } = useParams();
  const navigate = useNavigate();
  const { overview } = useOverview();
  const [runs, setRuns] = useState<Run[] | null>(null);

  useEffect(() => { api.runs().then(setRuns); }, [overview?.running, runId]);
  const selected = useMemo(() => runs?.find((r) => r.run_id === runId) ?? runs?.[0], [runs, runId]);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Runs</h1>
          <p>Each run is recorded step by step. Open one to see what was requested, what the documents showed and which cases followed.</p>
        </div>
        <span className="spacer" />
        <StartRunButton primary />
      </div>
      {!runs ? <Skeleton /> : runs.length === 0 ? (
        <div className="empty panel">
          <h2>No runs yet</h2>
          <p>Start a run with 0 units to rebuild cases from the documents already held, or give it a budget to request new documents.</p>
          <StartRunButton primary />
        </div>
      ) : (
        <div className="runs-layout">
          <nav className="panel" aria-label="Runs">
            {runs.map((r) => (
              <a key={r.run_id} href={`/runs/${r.run_id}`} onClick={(e) => { e.preventDefault(); navigate(`/runs/${r.run_id}`); }}
                className={`master-item ${selected?.run_id === r.run_id ? "on" : ""}`}>
                {formatDate(r.started)}
                <small>{r.finished ? `${r.cases ?? 0} cases, ${r.cleared ?? 0} cleared, ${r.budget ?? 0} units` : "Running"}</small>
              </a>
            ))}
          </nav>
          {selected ? <RunDetail key={selected.run_id} run={selected} /> : null}
        </div>
      )}
    </div>
  );
}
