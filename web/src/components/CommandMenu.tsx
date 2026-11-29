import { FolderSearch, LayoutDashboard, MessageSquareText, Play, PlayCircle, User, Users } from "lucide-react";
import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { caseStatus, schemeName } from "../api";
import { useCases, usePeople } from "../hooks";
import { StartRunModal } from "./StartRun";
import { StatusIcon } from "./StatusIcon";

type Item = { id: string; group: string; label: string; detail?: string; keys?: string; icon: ReactNode; run: () => void };

export const SCREENS = [
  { key: "o", path: "/", label: "Overview", icon: <LayoutDashboard size={15} /> },
  { key: "c", path: "/cases", label: "Cases", icon: <FolderSearch size={15} /> },
  { key: "r", path: "/runs", label: "Runs", icon: <PlayCircle size={15} /> },
  { key: "p", path: "/people", label: "People", icon: <Users size={15} /> },
  { key: "a", path: "/ask", label: "Ask the ledger", icon: <MessageSquareText size={15} /> },
];

const typing = (e: KeyboardEvent) => !!(e.target as HTMLElement).closest("input, textarea, [contenteditable]");

// Global keys: Cmd/Ctrl+K opens the menu; G then a letter goes to a screen.
export function useGlobalKeys(open: () => void) {
  const navigate = useNavigate();
  useEffect(() => {
    let pendingG = 0;
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); open(); return; }
      if (typing(e) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "g") { pendingG = Date.now(); return; }
      const screen = SCREENS.find((s) => s.key === e.key);
      if (screen && Date.now() - pendingG < 1200) { pendingG = 0; navigate(screen.path); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, navigate]);
}

export function CommandMenu({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const { data: cases } = useCases();
  const { data: people } = usePeople();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [startRun, setStartRun] = useState(false);
  const list = useRef<HTMLDivElement>(null);
  const go = (path: string) => () => { onClose(); navigate(path); };

  const items = useMemo(() => {
    const all: Item[] = [
      ...SCREENS.map((s) => ({ id: `go-${s.key}`, group: "Go to", label: s.label, keys: `G ${s.key.toUpperCase()}`, icon: s.icon, run: go(s.path) })),
      ...(cases ?? []).map((c) => ({
        id: `case-${c.person_id}-${c.scheme}`, group: "Cases", label: c.name, detail: schemeName[c.scheme] ?? c.scheme,
        icon: <StatusIcon state={caseStatus(c).state} />, run: go(`/cases/${c.person_id}/${c.scheme}`),
      })),
      ...(people ?? []).filter((p) => p.status !== "case").map((p) => ({
        id: `person-${p.person_id}`, group: "People", label: p.name, detail: `${p.title}, ${p.status === "cleared" ? "cleared" : "lead"}`,
        icon: <User size={15} />, run: go(`/people?q=${encodeURIComponent(p.name)}`),
      })),
      { id: "start-run", group: "Actions", label: "Start a run", icon: <Play size={15} />, run: () => setStartRun(true) },
    ];
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    const shown = words.length ? all.filter((i) => words.every((w) => `${i.label} ${i.detail ?? ""}`.toLowerCase().includes(w))) : all.filter((i) => i.group !== "People");
    if (query.trim().length >= 3) {
      const ask: Item = { id: "ask", group: "Ask the ledger", label: query.trim(), detail: "Answer with ClickHouse", icon: <MessageSquareText size={15} />,
                          run: go(`/ask?q=${encodeURIComponent(query.trim())}`) };
      return shown.length ? [...shown.slice(0, 30), ask] : [ask];
    }
    return shown.slice(0, 30);
  }, [cases, people, query]);

  useEffect(() => setActive(0), [query]);
  useEffect(() => { list.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" }); }, [active]);

  function onKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => Math.min(items.length - 1, i + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => Math.max(0, i - 1)); }
    else if (e.key === "Enter") { e.preventDefault(); items[active]?.run(); }
    else if (e.key === "Escape") { e.preventDefault(); onClose(); }
  }

  if (startRun) return <StartRunModal onClose={onClose} />;
  let lastGroup = "";
  return (
    <>
      <div className="scrim" onClick={onClose} />
      <div className="command" role="dialog" aria-label="Command menu" onKeyDown={onKey}>
        <input autoFocus className="command-input" placeholder="Jump to a case, a person or a screen, or ask the ledger" value={query}
               onChange={(e) => setQuery(e.target.value)} aria-label="Command" aria-controls="command-list"
               aria-activedescendant={items[active] ? `command-${items[active].id}` : undefined} />
        <div className="command-list" id="command-list" role="listbox" ref={list}>
          {items.map((item, i) => {
            const header = item.group !== lastGroup ? <div className="command-group" key={`g-${item.group}`}>{item.group}</div> : null;
            lastGroup = item.group;
            return [header,
              <div key={item.id} id={`command-${item.id}`} data-index={i} role="option" aria-selected={i === active}
                   className={`command-item ${i === active ? "on" : ""}`} onMouseMove={() => setActive(i)} onClick={item.run}>
                <span className="command-icon">{item.icon}</span>
                <span className="command-label">{item.label}</span>
                {item.detail ? <span className="command-detail">{item.detail}</span> : null}
                {item.keys ? <span className="command-keys">{item.keys.split(" ").map((k) => <span key={k} className="kbd">{k}</span>)}</span> : null}
              </div>];
          })}
          {!items.length ? <div className="command-empty">Type at least three characters to ask the ledger.</div> : null}
        </div>
        <div className="command-foot"><span><span className="kbd">↑</span> <span className="kbd">↓</span> to move</span><span><span className="kbd">Enter</span> to open</span><span><span className="kbd">Esc</span> to close</span></div>
      </div>
    </>
  );
}
