/** The watchlist (PLAN-P0-001): tickers to watch, with every change kept. */
import { Fragment, useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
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
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left">
              <th scope="col">Ticker</th>
              <th scope="col">Direction</th>
              <th scope="col">Status</th>
              <th scope="col">Pivot</th>
              <th scope="col">Alert</th>
              <th scope="col">Date</th>
              <th scope="col">Note</th>
              <th scope="col">
                <span className="sr-only">History and research</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {data.map((row) => (
              <Fragment key={row.id}>
                <tr data-testid="watchlist-list-row" data-id={row.id} className="border-t">
                  <td className="font-semibold">{row.symbol}</td>
                  <td>{row.direction}</td>
                  <td>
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
                  </td>
                  <td>{row.pivot ?? '—'}</td>
                  <td>{row.alertPrice ?? '—'}</td>
                  <td>{row.entryDate}</td>
                  <td className="break-words">{row.note}</td>
                  <td>
                    <div className="flex gap-1">
                      <Button
                        data-testid="watchlist-history"
                        aria-expanded={shown === `history:${row.id}`}
                        onClick={() => toggle(`history:${row.id}`)}
                      >
                        History
                        <span className="sr-only"> of {row.symbol}</span>
                      </Button>
                      <Button
                        data-testid="watchlist-research"
                        aria-expanded={shown === `research:${row.id}`}
                        onClick={() => toggle(`research:${row.id}`)}
                      >
                        Research
                        <span className="sr-only"> on {row.symbol}</span>
                      </Button>
                    </div>
                  </td>
                </tr>
                {shown === `history:${row.id}` && (
                  <tr>
                    <td colSpan={8}>
                      <History id={row.id} />
                    </td>
                  </tr>
                )}
                {shown === `research:${row.id}` && (
                  <tr>
                    <td colSpan={8}>
                      <ResearchPanel symbol={row.symbol} />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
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
