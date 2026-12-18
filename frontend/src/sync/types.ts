/** One sync as the history lists it (SYNC-P1-002). */
export type SyncRunRow = {
  id: string;
  startedAt: string;
  finishedAt: string | null;
  /** IBKR's web service, or a downloaded Flex file (SYNC-P1-001) */
  source: 'service' | 'file';
  status: 'running' | 'ok' | 'failed';
  periodFrom: string | null;
  periodTo: string | null;
  counts: Record<string, number> | null;
  skipped: string[];
  error: string | null;
};

export type FileLoaded = {
  status: 'ok';
  counts: Record<string, number>;
  skipped: string[];
};
