// Stale-while-revalidate cache. Screens render the last known data at once (also after a reload,
// via sessionStorage), then refresh quietly. Concurrent requests for the same key are shared.
import { useCallback, useEffect, useState } from "react";

type Entry = { data?: unknown; promise?: Promise<unknown>; error?: string };

const STORAGE_KEY = "auditclue:cache:v1";
const entries = new Map<string, Entry>();
const listeners = new Map<string, Set<() => void>>();
const fetchers = new Map<string, () => Promise<unknown>>();

try {
  const saved = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? "{}") as Record<string, unknown>;
  Object.entries(saved).forEach(([key, data]) => entries.set(key, { data }));
} catch {
  // Storage can be unavailable (private mode); the cache then lives in memory only.
}

let persistTimer: number | undefined;
function persist() {
  clearTimeout(persistTimer);
  persistTimer = window.setTimeout(() => {
    try {
      const snapshot = Object.fromEntries([...entries].filter(([, e]) => e.data !== undefined).map(([k, e]) => [k, e.data]));
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(snapshot));
    } catch {
      // Quota or privacy settings: skip persisting, the in-memory cache still works.
    }
  }, 300);
}

function notify(key: string) {
  listeners.get(key)?.forEach((fn) => fn());
}

export function fetchCached<T>(key: string, fetcher: () => Promise<T>): Promise<T> {
  fetchers.set(key, fetcher);
  const entry = entries.get(key) ?? {};
  if (entry.promise) return entry.promise as Promise<T>;
  const promise = fetcher()
    .then((data) => {
      entries.set(key, { data });
      persist();
      return data;
    })
    .catch((e: Error) => {
      entries.set(key, { data: entry.data, error: e.message });
      throw e;
    })
    .finally(() => notify(key));
  entries.set(key, { ...entry, promise });
  return promise;
}

// Store data we already have (e.g. a live run's streamed events) so the next read is instant.
export function prime<T>(key: string, data: T) {
  entries.set(key, { data });
  persist();
  notify(key);
}

export function prefetch<T>(key: string, fetcher: () => Promise<T>) {
  if (!entries.get(key)?.data) fetchCached(key, fetcher).catch(() => undefined);
}

// Refetch every cached key starting with prefix; screens keep showing the old data until the new arrives.
export function invalidate(prefix: string) {
  [...entries.keys()].filter((k) => k.startsWith(prefix)).forEach((k) => {
    const fetcher = fetchers.get(k);
    if (fetcher) fetchCached(k, fetcher).catch(() => undefined);
  });
}

export function useResource<T>(key: string | null, fetcher: () => Promise<T>) {
  const read = () => (key ? (entries.get(key) as Entry | undefined) : undefined);
  const [, setVersion] = useState(0);

  useEffect(() => {
    if (!key) return;
    const rerender = () => setVersion((v) => v + 1);
    if (!listeners.has(key)) listeners.set(key, new Set());
    listeners.get(key)!.add(rerender);
    if (!read()?.promise) fetchCached(key, fetcher).catch(() => undefined);
    return () => void listeners.get(key)?.delete(rerender);
  }, [key]);

  const reload = useCallback(() => (key ? fetchCached(key, fetcher).catch(() => undefined) : undefined), [key]);
  const entry = read();
  return { data: entry?.data as T | undefined, error: entry?.data === undefined ? entry?.error : undefined, reload };
}
