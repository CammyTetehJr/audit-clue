import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, Case, caseStatus, formatDate, Narrative, Run, sentence, schemeName } from "../api";
import { useOverview } from "../App";
import { Narration } from "../components/Narration";
import { StartRunButton } from "../components/StartRun";
import { Skeleton, Status } from "../components/ui";

export function Home() {
  const { overview } = useOverview();
  const navigate = useNavigate();
  const [cases, setCases] = useState<Case[] | null>(null);
  const [latest, setLatest] = useState<Run | null>(null);
  const [summary, setSummary] = useState<Narrative | null>(null);

  useEffect(() => {
    api.cases().then(setCases);
    api.runs().then((runs) => {
      setLatest(runs[0] ?? null);
      if (runs[0]?.finished) api.runSummary(runs[0].run_id).then(setSummary).catch(() => undefined);
    });
  }, [overview?.running]);

  const open = (cases ?? []).filter((c) => !c.accusation);
  const ready = open.filter((c) => c.checklist.every((i) => i.met));
  const accused = (cases ?? []).filter((c) => c.accusation);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>{overview ? `${sentence(overview.dataset)} engagement` : "Engagement"}</h1>
          <p>
            {cases
              ? `${ready.length} ${ready.length === 1 ? "case is" : "cases are"} ready to accuse, ${open.length - ready.length} still need evidence and ${accused.length} ${accused.length === 1 ? "has" : "have"} been accused.`
              : "Loading the engagement."}
          </p>
        </div>
        <span className="spacer" />
        <StartRunButton primary />
      </div>

      <section className="panel">
        <div className="panel-head"><h2>Cases to review</h2><span className="spacer" /><Link to="/cases">All cases</Link></div>
        {!cases ? <div className="panel-body"><Skeleton /></div> : open.length === 0 ? (
          <div className="panel-body secondary">{cases.length ? "Every case has been accused. Start a run to look for more." : "No cases yet. Start a run to request documents for the strongest leads."}</div>
        ) : (
          <table className="table">
            <thead><tr><th>Person</th><th>Scheme</th><th>Status</th><th className="num">Entries</th><th className="num">Documents</th></tr></thead>
            <tbody>
              {open.map((c) => {
                const status = caseStatus(c);
                return (
                  <tr key={`${c.person_id}-${c.scheme}`} className="clickable" onClick={() => navigate(`/cases/${c.person_id}/${c.scheme}`)}>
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
        <div className="panel-body">
          {!latest ? <p className="secondary">No runs yet.</p> : latest.finished
            ? <Narration narrative={summary} note="Written by {source} from the run log. Numbers point to the source documents." />
            : <p className="secondary">The run is in progress. Open it to follow along.</p>}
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
