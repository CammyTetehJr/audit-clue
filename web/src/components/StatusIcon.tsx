import { CaseState } from "../api";

// One glyph per case state, so status reads at a glance in dense lists.
export function StatusIcon({ state, size = 14 }: { state: CaseState; size?: number }) {
  const common = { width: size, height: size, viewBox: "0 0 14 14", "aria-hidden": true, className: `status-icon ${state}` };
  if (state === "evidence") return <svg {...common}><circle cx="7" cy="7" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="2.2 2" /></svg>;
  if (state === "ready") return <svg {...common}><circle cx="7" cy="7" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.5" /><path d="M7 3.2 A3.8 3.8 0 0 1 7 10.8 Z" fill="currentColor" /></svg>;
  if (state === "accused") return <svg {...common}><circle cx="7" cy="7" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.5" /><circle cx="7" cy="7" r="3" fill="currentColor" /></svg>;
  return <svg {...common}><circle cx="7" cy="7" r="6.25" fill="currentColor" /><path d="M4.3 7.2 6.2 9 9.8 5.2" fill="none" stroke="var(--bg)" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}
