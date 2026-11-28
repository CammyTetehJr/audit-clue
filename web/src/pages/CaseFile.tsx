import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, CaseDetail, Narrative, schemeName } from "../api";
import { DocumentViewer } from "../components/DocumentViewer";
import { Tick } from "../components/Tick";

const money = (n: number) => n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function Accusation({ detail }: { detail: CaseDetail }) {
  const [reasoning, setReasoning] = useState(detail.reasoning);
  const [review, setReview] = useState<unknown>(null);
  const [result, setResult] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);
  const { person_id, scheme } = detail.case;

  async function send(submit: boolean) {
    setError(null);
    if (submit && !window.confirm(`Submit this accusation against ${detail.case.name}? On the Final case a wrong accusation counts against the team.`)) return;
    try {
      const res = await api.accuse({ person_id, scheme, reasoning, submit });
      submit ? setResult(res.response) : setReview(res.body);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const tooShort = reasoning.trim().length < 50;
  return (
    <>
      <h2>Accusation</h2>
      <p className="muted" style={{ marginTop: 0 }}>The reasoning is drafted from the evidence. Edit it, review exactly what will be sent, then submit.</p>
      <textarea className="field" value={reasoning} onChange={(e) => { setReasoning(e.target.value); setReview(null); }} aria-label="Reasoning" />
      <div className="toolbar" style={{ marginTop: 10 }}>
        <button className="btn" onClick={() => send(false)} disabled={tooShort}>Review accusation</button>
        <button className="btn danger" onClick={() => send(true)} disabled={!review || !!result}>Submit accusation</button>
        <span className="muted">{reasoning.length} of 4000 characters{tooShort ? ", at least 50 needed" : ""}</span>
      </div>
      {error ? <p className="notice error">{error}</p> : null}
      {review && !result ? <pre className="payload">{JSON.stringify(review, null, 2)}</pre> : null}
      {result ? <pre className="payload">{JSON.stringify(result, null, 2)}</pre> : null}
    </>
  );
}

export function CaseFile() {
  const { personId = "", scheme = "" } = useParams();
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [summary, setSummary] = useState<Narrative | null>(null);
  const [doc, setDoc] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDetail(null);
    setSummary(null);
    api.caseDetail(personId, scheme).then((d) => { setDetail(d); setDoc(d.documents[0]?.document_id ?? null); }).catch((e) => setError(e.message));
    api.caseSummary(personId, scheme).then(setSummary).catch(() => undefined);
  }, [personId, scheme]);

  if (error) return <section className="page"><p className="notice error">{error}</p><Link to="/cases">Back to cases</Link></section>;
  if (!detail) return <section className="page muted">Opening the case file</section>;

  const { case: c, person } = detail;
  const total = detail.ledger.reduce((sum, r) => sum + r.amount, 0);
  const met = detail.checklist.filter((i) => i.met).length;
  const docButton = (id: string) => <button key={id} className={`ref ${doc === id ? "open" : ""}`} onClick={() => setDoc(id)}>{id}</button>;

  return (
    <div className="split">
      <section className="work page">
        <Link to="/cases" className="muted" style={{ textDecoration: "none" }}>Cases</Link>
        <div className="case-head">
          <div>
            <h1>{c.name}</h1>
            <span className="muted">{person?.title}, employee <span className="ref">{person?.employee_no}</span>, <span className="ref">{c.person_id}</span></span>
          </div>
        </div>
        <div className="facts">
          <div><span>Scheme</span><strong style={{ fontFamily: "var(--sans)", fontWeight: 600 }}>{schemeName[c.scheme] ?? c.scheme}</strong></div>
          <div><span>Proof elements</span><strong>{met} of {detail.checklist.length}</strong></div>
          <div><span>Entries cited</span><strong>{c.entries.length}</strong></div>
          <div><span>Value of entries</span><strong>{money(total)}</strong></div>
          <div><span>Documents cited</span><strong>{c.document_ids.length}</strong></div>
        </div>

        {summary ? (
          <div className="summary" style={{ marginTop: 24 }}>
            <p style={{ margin: 0 }}>{summary.text}</p>
            <div className="source-note">Written by {summary.source} from the case facts only.</div>
          </div>
        ) : null}

        <h2>Proof</h2>
        <div className="checklist">
          {detail.checklist.map((item) => (
            <div key={item.label} className="item">
              <Tick kind={item.met ? "agreed" : "open"} />
              <div>
                {item.label}
                {item.evidence.length ? <div className="evidence">{item.evidence.map(docButton)}</div> : null}
                {item.entries.length ? <div className="ref muted">{item.entries.join("  ")}{c.entries.length > item.entries.length ? `  and ${c.entries.length - item.entries.length} more` : ""}</div> : null}
                {!item.met ? <div className="muted">Not evidenced by any document held yet.</div> : null}
              </div>
            </div>
          ))}
        </div>

        <h2>Ledger entries cited</h2>
        <table>
          <thead><tr><th>Entry</th><th>Date</th><th>Memo</th><th>Keyed by</th><th>Approved by</th><th className="num">Amount</th></tr></thead>
          <tbody>
            {detail.ledger.slice(0, 40).map((r) => (
              <tr key={r.entry}>
                <td className="ref">{r.entry}</td>
                <td className="ref">{r.date}</td>
                <td>{r.memo}</td>
                <td className="muted">{r.preparer}</td>
                <td className="muted">{r.approver ?? "none"}</td>
                <td className="num">{money(r.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {detail.ledger.length > 40 ? <p className="muted">Showing 40 of {detail.ledger.length} entries.</p> : null}

        <h2>Why not them</h2>
        {detail.why_not_them.length === 0 ? <p className="muted">Nobody else is named on the cited entries.</p> : (
          <table>
            <thead><tr><th style={{ width: 28 }} /><th>Person</th><th>Why they are not responsible</th></tr></thead>
            <tbody>
              {detail.why_not_them.map((b) => (
                <tr key={`${b.person_id}-${b.role}`}>
                  <td><Tick kind="agreed" /></td>
                  <td><strong>{b.name}</strong><div className="muted">{b.title}</div></td>
                  <td>{b.name.split(" ")[0]} {b.reason}.</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        <Accusation detail={detail} />
      </section>
      <aside className="source" aria-label="Source document">
        <DocumentViewer documentId={doc} />
      </aside>
    </div>
  );
}
