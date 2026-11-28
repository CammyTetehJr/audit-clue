import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, Person, schemeName } from "../api";
import { Tick } from "../components/Tick";

const statusTick = { case: "exception", lead: "open", cleared: "agreed" } as const;
const statusText = { case: "Case built", lead: "Lead, not yet evidenced", cleared: "Cleared" };

export function People() {
  const [people, setPeople] = useState<Person[] | null>(null);
  const [query, setQuery] = useState("");
  const navigate = useNavigate();
  useEffect(() => { api.people().then(setPeople); }, []);

  const shown = (people ?? []).filter((p) => `${p.name} ${p.title} ${p.person_id}`.toLowerCase().includes(query.toLowerCase()));

  return (
    <section className="page">
      <h1>People</h1>
      <p className="lede">Everyone a lead, a document or a clearance has named, with where they stand.</p>
      <div className="toolbar">
        <input className="field" placeholder="Filter by name, title or person ID" value={query} onChange={(e) => setQuery(e.target.value)} style={{ width: 320 }} />
      </div>
      <table>
        <thead><tr><th style={{ width: 28 }} /><th>Person</th><th>Title</th><th>Status</th><th>Schemes</th></tr></thead>
        <tbody>
          {shown.map((p) => {
            const caseScheme = p.status === "case" ? p.schemes.find((s) => !s.startsWith("self_approval_outside")) ?? p.schemes[0] : null;
            return (
              <tr key={p.person_id} className={caseScheme ? "link" : ""} onClick={() => caseScheme && navigate(`/cases/${p.person_id}/${caseScheme}`)}>
                <td><Tick kind={statusTick[p.status]} /></td>
                <td><strong>{p.name}</strong> <span className="ref muted">{p.person_id}</span></td>
                <td className="muted">{p.title}</td>
                <td>{statusText[p.status]}</td>
                <td>{p.schemes.map((s) => schemeName[s] ?? s).join(", ")}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
