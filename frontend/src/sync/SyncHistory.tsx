import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Table, Td, Th } from '@/components/ui/table';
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
        <Table label="Sync history table">
          <caption className="sr-only">Sync history</caption>
          <thead>
            <tr>
              <Th>Started</Th>
              <Th>From</Th>
              <Th>Result</Th>
              <Th>Period</Th>
              <Th>What changed</Th>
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
                <Td className="align-top">{easternTime(run.startedAt)}</Td>
                <Td className="align-top">{SOURCE[run.source]}</Td>
                <Td
                  className={`align-top whitespace-normal ${run.status === 'failed' ? 'text-destructive' : ''}`}
                >
                  {STATUS[run.status]}
                  {run.error && <span className="block">{run.error}</span>}
                </Td>
                <Td className="align-top">
                  {run.periodFrom ? `${run.periodFrom} to ${run.periodTo}` : '—'}
                </Td>
                <Td className="align-top whitespace-normal">
                  {run.status === 'ok' && (countsText(run.counts) || 'nothing new')}
                  {run.skipped.length > 0 && (
                    <ul className="list-disc pl-5">
                      {run.skipped.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                  )}
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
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
