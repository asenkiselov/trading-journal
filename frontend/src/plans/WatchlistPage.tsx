/** The watchlist (PLAN-P0-001): tickers to watch, with every change kept. */
import { Fragment, useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Table, Td, Th } from '@/components/ui/table';
import { Select } from '@/components/ui/select';
import { wallClock } from '@/easternTime';
import { useSubmit } from '@/trades/useSubmit';
import { ResearchPanel } from '@/research/ResearchPanel';
import { useLoad } from '@/useLoad';
import { WATCH_STATUSES, type WatchChange, type WatchEntry, type WatchValues } from './types';
import { WatchModal } from './WatchModal';

const blank = (): WatchValues => ({
  symbol: '',
  direction: 'long',
  status: 'WATCH',
  pivot: '',
  alertPrice: '',
  note: '',
  entryDate: wallClock(new Date()).slice(0, 10),
});

function describe(change: WatchChange) {
  if (!change.old) return 'Added';
  return Object.keys(change.new)
    .filter((name) => change.old![name] !== change.new[name])
    .map((name) => `${name}: ${change.old![name] ?? '—'} → ${change.new[name] ?? '—'}`)
    .join('; ');
}

function History({ id }: { id: string }) {
  const { data, error } = useLoad<WatchChange[]>(
    `/api/watchlist/${encodeURIComponent(id)}/history`,
  );
  if (error) return <p className="text-destructive">{error}</p>;
  if (!data) return <p>Loading…</p>;
  return (
    <ul className="text-muted-foreground space-y-1 text-xs">
      {data.map((change, index) => (
        <li key={index} data-testid="watchlist-change">
          {wallClock(new Date(change.at))} · {change.author} · {describe(change)}
        </li>
      ))}
    </ul>
  );
}

export function WatchlistPage() {
  const { data, error: loadError, reload } = useLoad<WatchEntry[]>('/api/watchlist');
  const { send, sending, error, setError } = useSubmit();
  const [adding, setAdding] = useState(false);
  const [shown, setShown] = useState<string | null>(null);
  const toggle = (what: string) => setShown(shown === what ? null : what);

  const add = (values: WatchValues) =>
    void send(async () => {
      await request('/api/watchlist', 'POST', {
        ...values,
        pivot: values.pivot.trim() || null,
        alertPrice: values.alertPrice.trim() || null,
      });
      setAdding(false);
      await reload();
    });

  const setStatus = (row: WatchEntry, status: string) =>
    void send(async () => {
      await request(`/api/watchlist/${encodeURIComponent(row.id)}`, 'PATCH', { status });
      await reload();
    });

  return (
    <section aria-labelledby="watchlist-heading" className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2 id="watchlist-heading" className="text-2xl font-semibold tracking-tight">
          Watchlist
        </h2>
        <Button
          data-testid="watchlist-add"
          onClick={() => {
            setError(null);
            setAdding(true);
          }}
        >
          Add a ticker
        </Button>
      </div>
      {loadError && (
        <p role="alert" data-testid="watchlist-load-error" className="text-destructive">
          {loadError}
        </p>
      )}
      {!adding && error && (
        <p role="alert" data-testid="watchlist-error" className="text-destructive">
          {error}
        </p>
      )}
      {!data && !loadError && <p data-testid="watchlist-loading">Loading…</p>}
      {data?.length === 0 && <p data-testid="watchlist-empty">Nothing on the watchlist yet.</p>}
      {data && data.length > 0 && (
        <Table label="Watched tickers">
          <thead>
            <tr className="text-left">
              <Th>Ticker</Th>
              <Th>Direction</Th>
              <Th>Status</Th>
              <Th className="text-right">Pivot</Th>
              <Th className="text-right">Alert</Th>
              <Th>Date</Th>
              <Th>Note</Th>
              <Th>
                <span className="sr-only">History and research</span>
              </Th>
            </tr>
          </thead>
          <tbody>
            {data.map((row) => (
              <Fragment key={row.id}>
                <tr data-testid="watchlist-list-row" data-id={row.id}>
                  <Td className="font-semibold">{row.symbol}</Td>
                  <Td>{row.direction}</Td>
                  <Td>
                    <Select
                      aria-label={`Status of ${row.symbol}`}
                      data-testid="watchlist-status"
                      value={row.status}
                      disabled={sending}
                      onChange={(event) => setStatus(row, event.target.value)}
                    >
                      {WATCH_STATUSES.map((status) => (
                        <option key={status} value={status}>
                          {status}
                        </option>
                      ))}
                    </Select>
                  </Td>
                  <Td className="text-right">{row.pivot ?? '—'}</Td>
                  <Td className="text-right">{row.alertPrice ?? '—'}</Td>
                  <Td>{row.entryDate}</Td>
                  <Td className="max-w-80 break-words whitespace-normal">{row.note}</Td>
                  <Td>
                    <div className="flex gap-1">
                      <Button
                        variant="secondary"
                        className="px-2 py-1 text-xs"
                        data-testid="watchlist-history"
                        aria-expanded={shown === `history:${row.id}`}
                        onClick={() => toggle(`history:${row.id}`)}
                      >
                        History
                        <span className="sr-only"> of {row.symbol}</span>
                      </Button>
                      <Button
                        variant="secondary"
                        className="px-2 py-1 text-xs"
                        data-testid="watchlist-research"
                        aria-expanded={shown === `research:${row.id}`}
                        onClick={() => toggle(`research:${row.id}`)}
                      >
                        Research
                        <span className="sr-only"> on {row.symbol}</span>
                      </Button>
                    </div>
                  </Td>
                </tr>
                {shown === `history:${row.id}` && (
                  <tr>
                    <Td colSpan={8}>
                      <History id={row.id} />
                    </Td>
                  </tr>
                )}
                {shown === `research:${row.id}` && (
                  <tr>
                    <Td colSpan={8}>
                      <ResearchPanel symbol={row.symbol} />
                    </Td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </Table>
      )}
      {adding && (
        <WatchModal
          open
          start={blank()}
          sending={sending}
          error={error}
          onClose={() => !sending && setAdding(false)}
          onSubmit={add}
        />
      )}
    </section>
  );
}
