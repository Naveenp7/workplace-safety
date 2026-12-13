import { useCallback, useEffect, useRef, useState } from 'react';

interface Options {
  /** Re-fetch every N ms while mounted (and the tab is visible). */
  interval?: number;
  enabled?: boolean;
}

export function useQuery<T>(fetcher: () => Promise<T>, deps: unknown[] = [], opts: Options = {}) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const fetchRef = useRef(fetcher);
  fetchRef.current = fetcher;
  const alive = useRef(true);
  const seq = useRef(0);

  const refetch = useCallback(async (silent = false) => {
    const id = ++seq.current;
    if (!silent) setLoading(true);
    try {
      const res = await fetchRef.current();
      if (alive.current && id === seq.current) {
        setData(res);
        setError(null);
      }
    } catch (e) {
      if (alive.current && id === seq.current) setError(e as Error);
    } finally {
      if (alive.current && id === seq.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    if (opts.enabled === false) return;
    refetch();
    return () => {
      alive.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, opts.enabled]);

  useEffect(() => {
    if (!opts.interval || opts.enabled === false) return;
    const t = window.setInterval(() => {
      if (document.visibilityState === 'visible') refetch(true);
    }, opts.interval);
    return () => window.clearInterval(t);
  }, [opts.interval, opts.enabled, refetch]);

  return { data, error, loading, refetch, setData };
}
