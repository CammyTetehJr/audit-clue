import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { api, Overview } from "./api";
import { CaseFile } from "./pages/CaseFile";
import { Cases } from "./pages/Cases";
import { Cleared } from "./pages/Cleared";
import { Investigation } from "./pages/Investigation";
import { People } from "./pages/People";

export function App() {
  const [overview, setOverview] = useState<Overview | null>(null);

  useEffect(() => {
    const load = () => api.overview().then(setOverview).catch(() => setOverview(null));
    load();
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="shell">
      <aside className="rail">
        <div className="brand">
          Audit Clue
          <small>{overview ? `${overview.dataset} engagement` : "Connecting to the workbench"}</small>
        </div>
        <nav className="nav" aria-label="Sections">
          <NavLink to="/" end>Investigation</NavLink>
          <NavLink to="/cases">Cases <span className="ref">{overview?.cases ?? ""}</span></NavLink>
          <NavLink to="/people">People <span className="ref">{overview ? overview.leads : ""}</span></NavLink>
          <NavLink to="/cleared">Cleared <span className="ref">{overview?.cleared ?? ""}</span></NavLink>
        </nav>
        <div className="budget" aria-label="Document request budget">
          <div className="budget-row"><span className="muted">Units spent</span><strong>{overview?.usage?.metered_units ?? "–"}</strong></div>
          <div className="budget-row"><span className="muted">Cases built</span><strong>{overview?.cases ?? "–"}</strong></div>
          <div className="budget-row"><span className="muted">Documents held</span><strong>{overview?.documents ?? "–"}</strong></div>
          <span className="muted" style={{ fontSize: 12 }}>Narration: {overview?.narration ?? "–"}</span>
        </div>
      </aside>
      <main className="main">
        <Routes>
          <Route path="/" element={<Investigation overview={overview} />} />
          <Route path="/cases" element={<Cases />} />
          <Route path="/cases/:personId/:scheme" element={<CaseFile />} />
          <Route path="/people" element={<People />} />
          <Route path="/cleared" element={<Cleared />} />
        </Routes>
      </main>
    </div>
  );
}
