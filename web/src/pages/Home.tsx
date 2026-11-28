import { Link, useNavigate } from "react-router-dom";
import { caseStatus, formatDate, schemeName, sentence } from "../api";
import { useOverview } from "../App";
import { Narration } from "../components/Narration";
import { StartRunButton } from "../components/StartRun";
import { RunIndicator } from "../components/RunIndicator";
import { Skeleton, Spinner, Status } from "../components/ui";
import { prefetchCase, useCases, useRefreshWhilePending, useRuns, useRunSummary } from "../hooks";

export function Home() {
  const { overview } = useOverview();
  const navigate = useNavigate();
  const { data: cases } = useCases();
  const { data: runs } = useRuns();
  const latest = runs?.[0] ?? null;
  const { data: summary, reload: reloadSummary } = useRunSummary(latest?.finished ? latest.run_id : null);
  useRefreshWhilePending(summary?.pending, reloadSummary);

  if (!cases || !runs) {
    return <div className="page"><Skeleton lines={8} /></div>;
  }

  const open = cases.filter((c) => !c.accusation);
  const ready = open.filter((c) => c.checklist.every((i) => i.met));
  const accused = cases.filter((c) => c.accusation);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>{overview ? `${sentence(overview.dataset)} engagement` : "Engagement"}</h1>
          <p>
            {new Set(cases.map((c) => c.person_id)).size} people tied to a scheme in {cases.length} {cases.length === 1 ? "case" : "cases"}.{" "}
            {ready.length} ready to accuse, {open.length - ready.length} still need evidence, {accused.length} accused.
          </p>
        </div>
        <span className="spacer" />
        <StartRunButton primary />
      </div>

      <section className="panel">
        <div className="panel-head"><h2>Cases to review</h2><span className="spacer" /><Link to="/cases">All cases</Link></div>
        {open.length === 0 ? (
          <div className="panel-body secondary">{cases.length ? "Every case has been accused. Start a run to look for more." : "No cases yet. Start a run to request documents for the strongest leads."}</div>
        ) : (
          <table className="table">
            <thead><tr><th>Person</th><th>Scheme</th><th>Status</th><th className="num">Entries</th><th className="num">Documents</th></tr></thead>
            <tbody>
              {open.map((c) => {
                const status = caseStatus(c);
                return (
                  <tr key={`${c.person_id}-${c.scheme}`} className="clickable" onMouseEnter={() => prefetchCase(c.person_id, c.scheme)} onClick={() => navigate(`/cases/${c.person_id}/${c.scheme}`)}>
                    <td><strong>{c.name}</strong></td>
                    <td className="secondary">{schemeName[c.scheme] ?? c.scheme}</td>
                    <td><Status tone={status.tone}>{status.label}</Status></td>
                    <td className="num">{c.entries.length}</td>
                    <td className="num">{c.document_ids.length}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Latest run</h2>
          {latest ? <span className="tertiary">{formatDate(latest.started)}</span> : null}
          <span className="spacer" />
          {latest ? <Link to={`/runs/${latest.run_id}`}>Open run</Link> : null}
        </div>
        <div className="panel-body narration-slot">
          {!latest ? <p className="secondary">No runs yet.</p>
            : overview?.run_progress?.run_id === latest.run_id && !latest.finished ? <RunIndicator progress={overview.run_progress} />
            : (
              <>
                <Narration narrative={summary ?? null} note="Written by {source} from the run log. Numbers point to the source documents." />
                {summary?.pending ? <p className="waiting" style={{ marginTop: 10 }}><Spinner label="Writing the summary" /> {overview?.narration} is writing a fuller summary. It replaces this one when ready.</p> : null}
              </>
            )}
        </div>
      </section>

      <section className="facts" aria-label="Engagement figures">
        <div className="fact"><span>Leads from the ledger</span><strong>{overview?.leads ?? ""}</strong></div>
        <div className="fact"><span>Document findings</span><strong>{overview?.flags ?? ""}</strong></div>
        <div className="fact"><span>Cleared</span><strong>{overview?.cleared ?? ""}</strong></div>
        <div className="fact"><span>Documents held</span><strong>{overview?.documents ?? ""}</strong></div>
        <div className="fact"><span>Units spent</span><strong>{overview?.usage?.metered_units ?? "Offline"}</strong></div>
      </section>
    </div>
  );
}
