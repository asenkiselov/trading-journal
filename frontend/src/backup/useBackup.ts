import { useEffect } from 'react';
import { useLoad } from '@/useLoad';

export interface Backup {
  enabled: boolean;
  overdue: boolean;
  lastSuccess: string | null;
  lastSize: number | null;
  lastError: string | null;
}

/** The backup state, asked again while the page stays open. */
export function useBackup() {
  const loaded = useLoad<Backup>('/api/backup/status');
  const { reload } = loaded;
  useEffect(() => {
    const timer = setInterval(() => void reload(), 5 * 60_000);
    return () => clearInterval(timer);
  }, [reload]);
  return loaded;
}
