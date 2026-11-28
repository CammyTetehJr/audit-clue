import { useEffect, useState } from "react";
import { api, Clearance } from "../api";
import { Tick } from "../components/Tick";

export function Cleared() {
  const [cleared, setCleared] = useState<Clearance[] | null>(null);
  useEffect(() => { api.cleared().then(setCleared); }, []);

  return (
    <section className="page">
      <h1>Cleared</h1>
      <p className="lede">Leads that looked like fraud and were not. Each line records the evidence that cleared it, so the decision can be reviewed later.</p>
      <table>
        <thead><tr><th style={{ width: 28 }} /><th style={{ width: 180 }}>Subject</th><th>Why it was cleared</th></tr></thead>
        <tbody>
          {cleared?.map((c, i) => (
            <tr key={i}>
              <td><Tick kind="agreed" /></td>
              <td className="ref">{c.subject}</td>
              <td>{c.reason}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
