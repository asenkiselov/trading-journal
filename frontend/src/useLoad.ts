import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, messageOf, request } from './api';

/** Loads a path; an answer to an earlier path never replaces a later one. */
export function useLoad<T>(path: string) {
  const [loaded, setLoaded] = useState<{ path: string; data: T } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const latest = useRef(0);
  const waiting = useRef(0);

  const reload = useCallback(async () => {
    const mine = ++latest.current;
    waiting.current++;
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
    } finally {
      waiting.current--;
    }
  }, [path]);

  useEffect(() => {
    setError(null);
    setMissing(false);
    void reload();
  }, [reload]);

  /** Shows the answer to a change. A reload already on its way may be older, so it is redone. */
  const set = useCallback(
    (data: T) => {
      latest.current++;
      setLoaded({ path, data });
      if (waiting.current) void reload();
    },
    [path, reload],
  );
  const data = loaded?.path === path ? loaded.data : null;
  return { data, error, missing, reload, set };
}
