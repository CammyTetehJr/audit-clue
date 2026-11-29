import { Search } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Link, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { Overview, sentence } from "./api";
import { CommandMenu, SCREENS, useGlobalKeys } from "./components/CommandMenu";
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
  const [command, setCommand] = useState(false);
  const openCommand = useCallback(() => setCommand(true), []);
  useGlobalKeys(openCommand);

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
          <button className="command-trigger" onClick={openCommand}>
            <Search size={14} /> Search or jump to <span className="spacer" /><span className="kbd">⌘K</span>
          </button>
          <nav className="nav" aria-label="Main">
            {SCREENS.map((s) => (
              <NavLink key={s.path} to={s.path} end={s.path === "/"} title={`${s.label}  (G then ${s.key.toUpperCase()})`}>
                {s.icon} {s.label}
                {s.path === "/cases" ? <span className="count">{overview?.cases ?? ""}</span> : null}
              </NavLink>
            ))}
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
      {command ? <CommandMenu onClose={() => setCommand(false)} /> : null}
    </OverviewContext.Provider>
  );
}

