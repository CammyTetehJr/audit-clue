import { FolderSearch, LayoutDashboard, PlayCircle, Users } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes } from "react-router-dom";
import { api, Overview, sentence } from "./api";
import { Cases } from "./pages/Cases";
import { Home } from "./pages/Home";
import { People } from "./pages/People";
import { Runs } from "./pages/Runs";

const OverviewContext = createContext<{ overview: Overview | null; reload: () => void }>({ overview: null, reload: () => undefined });
export const useOverview = () => useContext(OverviewContext);

export function App() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const reload = useCallback(() => { api.overview().then(setOverview).catch(() => undefined); }, []);

  useEffect(() => {
    reload();
    const timer = setInterval(reload, 8000);
    return () => clearInterval(timer);
  }, [reload]);

  return (
    <OverviewContext.Provider value={{ overview, reload }}>
      <div className="shell">
        <aside className="sidebar">
          <div className="product">
            <strong>Audit Clue</strong>
            <span>{overview ? `${sentence(overview.dataset)} engagement` : "Connecting"}</span>
          </div>
          <nav className="nav" aria-label="Main">
            <NavLink to="/" end><LayoutDashboard size={17} /> Overview</NavLink>
            <NavLink to="/cases"><FolderSearch size={17} /> Cases <span className="count">{overview?.cases ?? ""}</span></NavLink>
            <NavLink to="/runs"><PlayCircle size={17} /> Runs</NavLink>
            <NavLink to="/people"><Users size={17} /> People</NavLink>
          </nav>
          <div className="sidebar-foot">
            <div><span>Units spent</span><strong>{overview?.usage?.metered_units ?? "Offline"}</strong></div>
            <div><span>Documents held</span><strong>{overview?.documents ?? ""}</strong></div>
            <div><span>Narration</span><strong>{overview?.narration ?? ""}</strong></div>
          </div>
        </aside>
        <main className="content">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/cases" element={<Cases />} />
            <Route path="/cases/:personId/:scheme" element={<Cases />} />
            <Route path="/runs" element={<Runs />} />
            <Route path="/runs/:runId" element={<Runs />} />
            <Route path="/people" element={<People />} />
            <Route path="/cleared" element={<Navigate to="/people?status=cleared" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </OverviewContext.Provider>
  );
}

