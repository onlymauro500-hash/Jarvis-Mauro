import { useCallback, useEffect, useRef, useState } from "react";

/** Fetch now and every `ms`, pausing while the tab is hidden. Live updates move to WebSocket in Phase 4. */
export function usePolling<T>(fn: () => Promise<T>, ms: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const reload = useCallback(async () => {
    try {
      setData(await fnRef.current());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void reload();
    const id = window.setInterval(() => { if (!document.hidden) void reload(); }, ms);
    const onVis = () => { if (!document.hidden) void reload(); };
    document.addEventListener("visibilitychange", onVis);
    return () => { window.clearInterval(id); document.removeEventListener("visibilitychange", onVis); };
  }, [ms, reload]);

  return { data, error, reload };
}
