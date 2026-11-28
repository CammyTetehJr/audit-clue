import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, Case, schemeName } from "../api";
import { Tick } from "../components/Tick";

export function Cases() {
  const [cases, setCases] = useState<Case[] | null>(null);
  const navigate = useNavigate();
  useEffect(() => { api.cases().then(setCases); }, []);

  return (
    <section className="page">
      <h1>Cases</h1>
      <p className="lede">People a document ties to a scheme. Open a case to check every proof element against its source before accusing.</p>
      {cases?.length === 0 ? <p className="notice">No cases yet. Request documents for the strongest leads from the Investigation page.</p> : null}
      <table>
        <thead>
          <tr><th>Person</th><th>Scheme</th><th>Proof</th><th className="num">Entries</th><th className="num">Documents</th></tr>
        </thead>
        <tbody>
          {cases?.map((c) => {
            const met = c.checklist.filter((i) => i.met).length;
            return (
              <tr key={`${c.person_id}-${c.scheme}`} className="link" onClick={() => navigate(`/cases/${c.person_id}/${c.scheme}`)}>
                <td><strong>{c.name}</strong> <span className="ref muted">{c.person_id}</span></td>
                <td>{schemeName[c.scheme] ?? c.scheme}</td>
                <td>
                  <span style={{ display: "inline-flex", gap: 4 }}>
                    {c.checklist.map((i) => <Tick key={i.label} kind={i.met ? "agreed" : "open"} />)}
                  </span>{" "}
                  <span className="ref muted">{met} of {c.checklist.length}</span>
                </td>
                <td className="num">{c.entries.length}</td>
                <td className="num">{c.document_ids.length}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
