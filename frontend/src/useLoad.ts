import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, messageOf, request } from './api';

/** Loads a path; an answer to an earlier path never replaces a later one. */
export function useLoad<T>(path: string) {
  const [loaded, setLoaded] = useState<{ path: string; data: T } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const mine = ++latest.current;
    try {
      const data = await request<T>(path);
      if (mine !== latest.current) return true;
      setLoaded({ path, data });
      setError(null);
      setMissing(false);
      return true;
    } catch (problem) {
      if (mine !== latest.current) return true;
      // 422 to a read means the address names nothing that could exist
      setMissing(problem instanceof ApiError && [404, 422].includes(problem.status));
      setError(messageOf(problem));
      return false;
    }
  }, [path]);

  useEffect(() => {
    setError(null);
    setMissing(false);
    void reload();
  }, [reload]);

  const set = useCallback((data: T) => setLoaded({ path, data }), [path]);
  const data = loaded?.path === path ? loaded.data : null;
  return { data, error, missing, reload, set };
}
