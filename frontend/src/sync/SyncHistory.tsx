import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { easternTime } from '@/easternTime';
import { useLoad } from '@/useLoad';
import { countsText } from './counts';
import type { SyncRunRow } from './types';

const SOURCE = { service: 'IBKR', file: 'Downloaded file' } as const;
const STATUS = { ok: 'Done', failed: 'Failed', running: 'Running' } as const;

/** Every sync, newest first, 50 a page (SYNC-P1-002). */
export function SyncHistory() {
  const [page, setPage] = useState(1);
  const { data, error } = useLoad<{ items: SyncRunRow[]; next: number | null }>(
    `/api/sync/runs?page=${page}`,
  );

  return (
    <Card data-testid="sync-history" className="space-y-2 p-4 text-sm">
      <h3 className="text-base font-semibold">Sync history</h3>
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      {data && data.items.length === 0 && <p data-testid="sync-history-empty">No syncs yet.</p>}
      {data && data.items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <caption className="sr-only">Sync history</caption>
            <thead>
              <tr>
                <th scope="col">Started</th>
                <th scope="col">From</th>
                <th scope="col">Result</th>
                <th scope="col">Period</th>
                <th scope="col">What changed</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((run) => (
                <tr
                  key={run.id}
                  data-testid="sync-history-row"
                  data-id={run.id}
                  className="align-top"
                >
                  <td>{easternTime(run.startedAt)}</td>
                  <td>{SOURCE[run.source]}</td>
                  <td className={run.status === 'failed' ? 'text-destructive' : undefined}>
                    {STATUS[run.status]}
                    {run.error && <span className="block">{run.error}</span>}
                  </td>
                  <td>{run.periodFrom ? `${run.periodFrom} to ${run.periodTo}` : '—'}</td>
                  <td>
                    {run.status === 'ok' && (countsText(run.counts) || 'nothing new')}
                    {run.skipped.length > 0 && (
                      <ul className="list-disc pl-5">
                        {run.skipped.map((line) => (
                          <li key={line}>{line}</li>
                        ))}
                      </ul>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="flex gap-2">
        {page > 1 && (
          <Button
            variant="secondary"
            data-testid="sync-history-newer"
            onClick={() => setPage(page - 1)}
          >
            Newer
          </Button>
        )}
        {data?.next && (
          <Button
            variant="secondary"
            data-testid="sync-history-more"
            onClick={() => setPage(data.next!)}
          >
            Older
          </Button>
        )}
      </div>
    </Card>
  );
}
