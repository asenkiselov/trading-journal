import { useEffect } from 'react';
import { whenChanged } from '@/api';
import { useLoad } from '@/useLoad';
import type { BreakList } from './types';

/** Loads a path, and again after every change made in this page and every few minutes. */
export function useFresh<T>(path: string) {
  const loaded = useLoad<T>(path);
  const { reload } = loaded;
  useEffect(() => {
    const stop = whenChanged(() => void reload());
    // a sync in the background can find breaks too
    const timer = setInterval(() => void reload(), 5 * 60_000);
    return () => {
      stop();
      clearInterval(timer);
    };
  }, [reload]);
  return loaded;
}

export const useBreaks = (tradeId?: string) =>
  useFresh<BreakList>(
    tradeId ? `/api/breaks?tradeId=${encodeURIComponent(tradeId)}` : '/api/breaks',
  );
