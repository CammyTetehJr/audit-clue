import { useEffect, useState } from "react";
import { api } from "./api";
import { prefetch, useResource } from "./data";

export const useOverviewData = () => useResource("overview", api.overview);
export const useCases = () => useResource("cases", api.cases);
export const useRuns = () => useResource("runs", api.runs);
export const usePeople = () => useResource("people", api.people);
export const useCleared = () => useResource("cleared", api.cleared);

export const useCase = (pid: string, scheme: string) => useResource(`case:${pid}:${scheme}`, () => api.caseDetail(pid, scheme));
export const useCaseSummary = (pid: string, scheme: string) => useResource(`case-summary:${pid}:${scheme}`, () => api.caseSummary(pid, scheme));
export const useRunSummary = (runId: string | null) => useResource(runId ? `run-summary:${runId}` : null, () => api.runSummary(runId!));

// Closed runs never change, so their whole log is fetched once and cached.
export const useRunLog = (runId: string | null) => useResource(runId ? `run-log:${runId}` : null, () => api.runLog(runId!));
export const prefetchRunLog = (runId: string) => prefetch(`run-log:${runId}`, () => api.runLog(runId));
// Only for runs whose summary is already written: asking for others would start Gemini.
export const prefetchRunSummary = (runId: string) => prefetch(`run-summary:${runId}`, () => api.runSummary(runId));

export function prefetchCase(pid: string, scheme: string) {
  prefetch(`case:${pid}:${scheme}`, () => api.caseDetail(pid, scheme));
  prefetch(`case-summary:${pid}:${scheme}`, () => api.caseSummary(pid, scheme));
}

// Seconds since an ISO timestamp, ticking every second while active.
export function useElapsed(since: string | null | undefined, active = true) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [active]);
  return since ? Math.max(0, (now - new Date(since).getTime()) / 1000) : 0;
}

// While a summary is still being written, ask again every few seconds.
export function useRefreshWhilePending(pending: boolean | undefined, reload: () => unknown) {
  useEffect(() => {
    if (!pending) return;
    const timer = setInterval(reload, 4000);
    return () => clearInterval(timer);
  }, [pending, reload]);
}
