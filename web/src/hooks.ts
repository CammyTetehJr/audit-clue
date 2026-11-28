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

export function prefetchCase(pid: string, scheme: string) {
  prefetch(`case:${pid}:${scheme}`, () => api.caseDetail(pid, scheme));
  prefetch(`case-summary:${pid}:${scheme}`, () => api.caseSummary(pid, scheme));
}
