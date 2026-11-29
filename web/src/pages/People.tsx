import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { schemeName } from "../api";
import { Segmented, Skeleton, Status } from "../components/ui";
import { prefetchCase, useCleared, usePeople } from "../hooks";

type Filter = "all" | "case" | "lead" | "cleared";
const statusLabel = { case: ["Case", "danger"], lead: ["Lead", "warning"], cleared: ["Cleared", "success"] } as const;

export function People() {
  const [params, setParams] = useSearchParams();
  const filter = (params.get("status") as Filter) || "all";
  const { data: people } = usePeople();
  const { data: cleared } = useCleared();
  const [query, setQuery] = useState(params.get("q") ?? "");
  const navigate = useNavigate();


  const reasons = useMemo(() => Object.fromEntries((cleared ?? []).map((c) => [c.subject, c.reason])), [cleared]);
  const suppliers = (cleared ?? []).filter((c) => !c.subject.startsWith("p-"));
  const shown = (people ?? []).filter((p) => (filter === "all" || p.status === filter) && `${p.name} ${p.title} ${p.person_id}`.toLowerCase().includes(query.toLowerCase()));

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>People</h1>
          <p>Everyone a lead, a document or a clearance has named, and where they stand.</p>
        </div>
      </div>
      <div className="row" style={{ flexWrap: "wrap" }}>
        <Segmented<Filter> label="Status" value={filter} onChange={(v) => setParams(v === "all" ? {} : { status: v })}
          options={[{ id: "all", label: "All" }, { id: "case", label: "Cases" }, { id: "lead", label: "Leads" }, { id: "cleared", label: "Cleared" }]} />
        <span className="spacer" />
        <div className="row" style={{ position: "relative" }}>
          <Search size={15} style={{ position: "absolute", left: 10, color: "var(--text-3)" }} />
          <input className="field" style={{ width: 280, paddingLeft: 32 }} placeholder="Search by name, title or ID" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search people" />
        </div>
      </div>
      <section className="panel">
        {!people || !cleared ? <div className="panel-body"><Skeleton lines={8} /></div> : (
          <table className="table">
            <thead><tr><th style={{ width: "26%" }}>Person</th><th style={{ width: 100 }}>Status</th><th style={{ width: "34%" }}>Lead or scheme</th><th>Why cleared</th></tr></thead>
            <tbody>
              {shown.map((p) => {
                const caseScheme = p.status === "case" ? p.schemes.find((x) => !x.startsWith("self_approval_outside")) ?? p.schemes[0] : null;
                const [label, tone] = statusLabel[p.status];
                return (
                  <tr key={p.person_id} className={caseScheme ? "clickable" : ""}
                    onMouseEnter={() => caseScheme && prefetchCase(p.person_id, caseScheme)}
                    onClick={() => caseScheme && navigate(`/cases/${p.person_id}/${caseScheme}`)}>
                    <td><strong>{p.name}</strong><div className="secondary">{p.title}</div></td>
                    <td><Status tone={tone}>{label}</Status></td>
                    <td className="secondary">{p.schemes.map((x) => schemeName[x] ?? x).join(", ")}</td>
                    <td className="secondary">{reasons[p.person_id] ?? ""}</td>
                  </tr>
                );
              })}
              {!shown.length ? <tr><td colSpan={4} className="secondary">Nobody matches this filter.</td></tr> : null}
            </tbody>
          </table>
        )}
      </section>
      {people && cleared && (filter === "all" || filter === "cleared") && suppliers.length ? (
        <section className="panel">
          <div className="panel-head"><h2>Suppliers cleared</h2><span className="tertiary">{suppliers.length}</span></div>
          <table className="table">
            <tbody>
              {suppliers.map((c) => <tr key={c.subject}><td className="id" style={{ width: 160 }}>{c.subject}</td><td>{c.reason}.</td></tr>)}
            </tbody>
          </table>
        </section>
      ) : null}
    </div>
  );
}
