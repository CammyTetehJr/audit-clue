import { FolderSearch, LayoutDashboard, MessageSquareText, PlayCircle, Users } from "lucide-react";
import { createContext, useContext, useEffect, useRef } from "react";
import { Link, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { Overview, sentence } from "./api";
import { RunIndicator } from "./components/RunIndicator";
import { useToast } from "./components/ui";
import { invalidate } from "./data";
import { useOverviewData } from "./hooks";
import { Ask } from "./pages/Ask";
import { Cases } from "./pages/Cases";
import { Home } from "./pages/Home";
import { People } from "./pages/People";
import { Runs } from "./pages/Runs";

const OverviewContext = createContext<{ overview: Overview | null; reload: () => void }>({ overview: null, reload: () => undefined });
export const useOverview = () => useContext(OverviewContext);

export function App() {
  const { data, reload } = useOverviewData();
  const overview = data ?? null;
  const running = overview?.running ?? null;
  const toast = useToast();
  const lastRunning = useRef<string | null>(null);

  // Poll faster while a run is going, so the sidebar keeps up.
  useEffect(() => {
    const timer = setInterval(reload, running ? 2000 : 8000);
    return () => clearInterval(timer);
  }, [reload, running]);

  useEffect(() => {
    document.title = running ? "(Running) Audit Clue" : "Audit Clue";
    const finished = lastRunning.current;
    if (finished && !running) {
      ["runs", "run-summary", "cases", "case", "people", "cleared"].forEach(invalidate);
      toast(`Run finished: ${overview?.cases ?? 0} cases, ${overview?.cleared ?? 0} cleared.`, { label: "View run", to: `/runs/${finished}` });
    }
    lastRunning.current = running;
  }, [running]);

  return (
    <OverviewContext.Provider value={{ overview, reload }}>
      <div className="shell">
        <aside className="sidebar">
          <Link to="/" className="product" aria-label="Audit Clue overview">
            <strong>Audit Clue</strong>
            <span>{overview ? `${sentence(overview.dataset)} engagement` : "Connecting"}</span>
          </Link>
          <nav className="nav" aria-label="Main">
            <NavLink to="/" end><LayoutDashboard size={17} /> Overview</NavLink>
            <NavLink to="/cases"><FolderSearch size={17} /> Cases <span className="count">{overview?.cases ?? ""}</span></NavLink>
            <NavLink to="/runs"><PlayCircle size={17} /> Runs</NavLink>
            <NavLink to="/people"><Users size={17} /> People</NavLink>
            <NavLink to="/ask"><MessageSquareText size={17} /> Ask the ledger</NavLink>
          </nav>
          <div className="sidebar-foot">
            {overview?.run_progress ? <RunIndicator progress={overview.run_progress} /> : null}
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
            <Route path="/ask" element={<Ask />} />
            <Route path="/cleared" element={<Navigate to="/people?status=cleared" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </OverviewContext.Provider>
  );
}

