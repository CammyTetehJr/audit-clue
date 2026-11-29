import { Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { AccusationBody, api, CaseDetail, caseStatus, formatDate, money, Narrative, schemeName, sentence } from "../api";
import { useOverview } from "../App";
import { DocumentLink } from "../components/documents";
import { Narration } from "../components/Narration";
import { StatusIcon } from "../components/StatusIcon";
import { Modal, Skeleton, Spinner, Status, Tabs, useToast } from "../components/ui";
import { invalidate } from "../data";
import { prefetchCase, useCase, useCases, useCaseSummary, useRefreshWhilePending } from "../hooks";

type Tab = "summary" | "ledger" | "people" | "accusation";

function SummaryTab({ detail, summary }: { detail: CaseDetail; summary: Narrative | null }) {
  const docType = detail.document_labels;
  return (
    <div className="stack" style={{ ["--gap" as string]: "24px" }}>
      <section>
        <h2 style={{ marginBottom: 8 }}>What the documents show</h2>
        <Narration narrative={summary} note="Written by {source} from the case facts only." />
        {summary?.pending ? <p className="waiting" style={{ marginTop: 10 }}><Spinner label="Writing the summary" /> Gemini is writing a fuller summary. It replaces this one when ready, usually within a minute.</p> : null}
      </section>
      <section>
        <h2 style={{ marginBottom: 4 }}>Proof</h2>
        <div className="proof">
          {detail.checklist.map((item) => (
            <div key={item.label} className="proof-item">
              <Status tone={item.met ? "success" : "warning"}>{item.met ? "Evidenced" : "Missing"}</Status>
              <div>
                {item.label}
                {item.evidence.length ? (
                  <div className="evidence-links">{item.evidence.map((id) => <DocumentLink key={id} id={id} label={docType[id] ?? "Document"} />)}</div>
                ) : null}
                {item.entries.length ? <div className="tertiary" style={{ marginTop: 4 }}>Ledger entries {item.entries.slice(0, 3).join(", ")}{detail.case.entries.length > 3 ? ` and ${detail.case.entries.length - 3} more` : ""}</div> : null}
                {!item.met ? <div className="tertiary" style={{ marginTop: 4 }}>No document held yet proves this. Request more entries in a run.</div> : null}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

function LedgerTab({ detail }: { detail: CaseDetail }) {
  return (
    <table className="table">
      <thead><tr><th>Entry</th><th>Date</th><th>Description</th><th>Keyed by</th><th>Approved by</th><th className="num">Amount (USD)</th></tr></thead>
      <tbody>
        {detail.ledger.map((r) => (
          <tr key={r.entry}>
            <td className="id">{r.entry}</td>
            <td style={{ whiteSpace: "nowrap" }}>{r.date}</td>
            <td>{r.memo}</td>
            <td className="secondary">{r.preparer}</td>
            <td className="secondary">{r.approver ?? "Not approved"}</td>
            <td className="amount">{money(r.amount)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function PeopleTab({ detail }: { detail: CaseDetail }) {
  if (!detail.why_not_them.length) return <p className="secondary">Nobody else is named on the cited entries.</p>;
  return (
    <div className="stack">
      <p className="secondary">Everyone else whose name appears on the cited entries, and why that alone does not make them responsible.</p>
      <table className="table">
        <thead><tr><th>Person</th><th>Involvement</th><th>Assessment</th></tr></thead>
        <tbody>
          {detail.why_not_them.map((b) => (
            <tr key={`${b.person_id}-${b.role}`}>
              <td><strong>{b.name}</strong><div className="secondary">{b.title}</div></td>
              <td style={{ whiteSpace: "nowrap" }}>{sentence(b.role)} {b.entries} {b.entries === 1 ? "entry" : "entries"}</td>
              <td>Part of the {b.title.toLowerCase()} role. No document ties them to the scheme.</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AccusationTab({ detail, onSubmitted }: { detail: CaseDetail; onSubmitted: () => void }) {
  const [reasoning, setReasoning] = useState(detail.reasoning);
  const [review, setReview] = useState<AccusationBody | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const { overview } = useOverview();
  const { person_id, scheme, name } = detail.case;

  if (detail.accusation) {
    const outcome = detail.accusation.correct === true ? "Confirmed correct" : detail.accusation.correct === false ? "Not established" : "Result announced after the event";
    return (
      <div className="stack">
        <Status tone={detail.accusation.correct === true ? "success" : "accent"}>Accused on {formatDate(detail.accusation.at)}</Status>
        <p className="secondary">Outcome: {outcome}. Reference <span className="id">{detail.accusation.id}</span>.</p>
      </div>
    );
  }

  async function doReview() {
    setError(null);
    try { setReview((await api.reviewAccusation(person_id, scheme, reasoning)).body); }
    catch (e) { setError((e as Error).message); }
  }

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const { response } = await api.submitAccusation(person_id, scheme, reasoning);
      toast(String(response.message ?? `Accusation against ${name} submitted.`));
      setConfirming(false);
      onSubmitted();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const length = reasoning.trim().length;
  return (
    <div className="stack" style={{ ["--gap" as string]: "18px" }}>
      <label className="label">
        Reasoning
        <textarea className="field" value={reasoning} onChange={(e) => { setReasoning(e.target.value); setReview(null); }} />
        <span className="hint">{length} characters. Between 50 and 4000 are accepted. Drafted from the evidence; edit before reviewing.</span>
      </label>
      <div className="row">
        <button className="btn" onClick={doReview} disabled={length < 50 || length > 4000}>Review accusation</button>
        <button className="btn primary" onClick={() => setConfirming(true)} disabled={!review}>Submit accusation</button>
      </div>
      {error ? <div className="notice danger">{error}</div> : null}
      {review ? (
        <section className="panel">
          <div className="panel-head"><h2>What will be sent</h2></div>
          <div className="panel-body">
            <table className="table">
              <tbody>
                <tr><td className="secondary" style={{ width: 160 }}>Person</td><td>{review.name}, employee {review.employee_id}</td></tr>
                <tr><td className="secondary">Ledger entries</td><td>{review.transaction_ids.length}: <span className="id">{review.transaction_ids.slice(0, 6).join(", ")}{review.transaction_ids.length > 6 ? " ..." : ""}</span></td></tr>
                <tr><td className="secondary">Documents</td><td><div className="evidence-links" style={{ marginTop: 0 }}>{review.document_ids.map((id) => <DocumentLink key={id} id={id} label={detail.document_labels[id]} />)}</div></td></tr>
                <tr><td className="secondary">Reasoning</td><td>{review.reasoning}</td></tr>
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
      {confirming && review ? (
        <Modal
          title={`Submit accusation against ${name}?`}
          onClose={() => setConfirming(false)}
          footer={
            <>
              <button className="btn ghost" onClick={() => setConfirming(false)}>Cancel</button>
              <button className="btn danger" onClick={submit} disabled={busy}>{busy ? "Submitting" : "Submit accusation"}</button>
            </>
          }
        >
          <p>This sends {review.transaction_ids.length} entries and {review.document_ids.length} documents to the {overview?.dataset} engagement.</p>
          <p className="secondary">{overview?.dataset === "final" ? "On the Final case a wrong accusation counts against the team. It can be withdrawn later." : "Practice accusations cannot be withdrawn."}</p>
        </Modal>
      ) : null}
    </div>
  );
}

function CaseView({ personId, scheme }: { personId: string; scheme: string }) {
  const { data: detail, error } = useCase(personId, scheme);
  const { data: summary, reload: reloadSummary } = useCaseSummary(personId, scheme);
  useRefreshWhilePending(summary?.pending, reloadSummary);
  const [tab, setTab] = useState<Tab>("summary");

  if (!detail && error) return <div className="page"><div className="notice danger">This case could not be opened. {error}</div></div>;
  if (!detail) return <div className="page"><Skeleton lines={8} /></div>;
  const status = caseStatus({ checklist: detail.checklist, accusation: detail.accusation });
  const total = detail.ledger.reduce((sum, r) => sum + r.amount, 0);

  return (
    <div className="case-layout">
      <div className="page" style={{ gap: 20 }}>
        <div className="page-head">
          <div>
            <h1>{detail.case.name}</h1>
            <p>{schemeName[detail.case.scheme] ?? detail.case.scheme}</p>
          </div>
        </div>
        <Tabs<Tab>
          value={tab}
          onChange={setTab}
          tabs={[
            { id: "summary", label: "Summary" },
            { id: "ledger", label: "Ledger entries", count: detail.ledger.length },
            { id: "people", label: "People involved", count: detail.why_not_them.length },
            { id: "accusation", label: "Accusation" },
          ]}
        />
        {tab === "summary" ? <SummaryTab detail={detail} summary={summary ?? null} /> : null}
        {tab === "ledger" ? <LedgerTab detail={detail} /> : null}
        {tab === "people" ? <PeopleTab detail={detail} /> : null}
        {tab === "accusation" ? <AccusationTab detail={detail} onSubmitted={() => { invalidate("case"); invalidate("overview"); invalidate("people"); }} /> : null}
      </div>
      <aside className="properties" aria-label="Case properties">
        <div className="property"><span>Status</span><strong className="row" style={{ ["--gap" as string]: "8px" }}><StatusIcon state={status.state} /> {status.label}</strong></div>
        <div className="property"><span>Person</span><strong>{detail.case.name}</strong><small>{detail.person?.title}, employee {detail.person?.employee_no}</small></div>
        <div className="property"><span>Scheme</span><strong>{schemeName[detail.case.scheme] ?? detail.case.scheme}</strong></div>
        <div className="property"><span>Entries cited</span><strong>{detail.case.entries.length}</strong></div>
        <div className="property"><span>Value of entries</span><strong>USD {money(total)}</strong></div>
        <div className="property"><span>Documents cited</span><strong>{detail.case.document_ids.length}</strong></div>
        <div className="property"><span>Accusation</span><strong>{detail.accusation ? `Sent ${formatDate(detail.accusation.at)}` : "Not sent"}</strong></div>
        {!detail.accusation ? <button className="btn primary" onClick={() => setTab("accusation")}>Prepare accusation</button> : null}
      </aside>
    </div>
  );
}

export function Cases() {
  const { personId, scheme } = useParams();
  const navigate = useNavigate();
  const { data: cases } = useCases();
  const [query, setQuery] = useState("");

  // Case files are small: fetch them all once so moving between cases is instant.
  useEffect(() => { cases?.forEach((c) => prefetchCase(c.person_id, c.scheme)); }, [cases]);

  const shown = useMemo(
    () => (cases ?? []).filter((c) => `${c.name} ${schemeName[c.scheme] ?? c.scheme} ${c.person_id}`.toLowerCase().includes(query.toLowerCase())),
    [cases, query],
  );
  const current = shown.find((c) => c.person_id === personId && c.scheme === scheme) ?? (!personId ? shown[0] : undefined);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input, textarea") || !shown.length) return;
      if (e.key !== "j" && e.key !== "k") return;
      const i = Math.max(0, shown.findIndex((c) => c === current));
      const next = shown[Math.min(shown.length - 1, Math.max(0, i + (e.key === "j" ? 1 : -1)))];
      navigate(`/cases/${next.person_id}/${next.scheme}`);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shown, current]);

  return (
    <div className="master-detail">
      <aside className="master" aria-label="Cases">
        <div className="master-head">
          <div className="row"><h1>Cases</h1><span className="spacer" /><span className="tertiary keys-hint"><span className="kbd">j</span> <span className="kbd">k</span> to move</span></div>
          <div className="row" style={{ position: "relative" }}>
            <Search size={15} style={{ position: "absolute", left: 10, color: "var(--text-3)" }} />
            <input className="field" style={{ width: "100%", paddingLeft: 32 }} placeholder="Search cases" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search cases" />
          </div>
        </div>
        <div className="master-list">
          {!cases ? <div style={{ padding: 16 }}><Skeleton /></div> : null}
          {cases && !shown.length ? <div className="empty">{cases.length ? "No case matches that search." : "No cases yet. Start a run to request documents for the strongest leads."}</div> : null}
          {shown.map((c) => {
            const status = caseStatus(c);
            return (
              <a key={`${c.person_id}-${c.scheme}`} href={`/cases/${c.person_id}/${c.scheme}`}
                onMouseEnter={() => prefetchCase(c.person_id, c.scheme)}
                onClick={(e) => { e.preventDefault(); navigate(`/cases/${c.person_id}/${c.scheme}`); }}
                className={`master-item with-icon ${current === c ? "on" : ""}`} title={status.label}>
                <StatusIcon state={status.state} />
                <span className="master-title">{c.name}</span>
                <small>{schemeName[c.scheme] ?? c.scheme}</small>
              </a>
            );
          })}
        </div>
      </aside>
      <section className="detail">
        {current ? <CaseView key={`${current.person_id}-${current.scheme}`} personId={current.person_id} scheme={current.scheme} />
          : cases?.length ? <div className="empty">Select a case to review it.</div> : null}
      </section>
    </div>
  );
}
