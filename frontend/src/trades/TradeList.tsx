import { useState } from 'react';
import { Amount } from '@/Amount';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Table, Td, Th } from '@/components/ui/table';
import { easternTime } from '@/easternTime';
import { percent, shown } from '@/format';
import { money } from '@/money';
import { type Filters, query, tradeHref, tradesHref } from '@/routes';
import { needsLook } from '@/sync/needsLook';
import { SyncNow } from '@/sync/SyncNow';
import type { FillView, Setup, Status, Totals as Figures, TradeSummary } from '@/types';
import { useLoad } from '@/useLoad';
import { FillDialog } from './FillDialog';
import { ResultLabel, SideLabel } from './Labels';
import { Totals } from './Totals';
import { TradeFilters } from './TradeFilters';

interface Listed {
  items: TradeSummary[];
  notScored: FillView[];
  totals: Figures;
}

// figures sit right-aligned, so their digits line up down the column
const NUMBERS = new Set(['Entry', 'Shares', 'Exit', 'Cost', 'Net', 'Net %', 'R']);
const COLUMNS = [
  'Result',
  'Side',
  'Ticker',
  'Entered',
  'Entry',
  'Shares',
  'Exited',
  'Exit',
  'Cost',
  'Net',
  'Net %',
  'R',
  'Setup',
  'Mistakes',
  'Note',
];

export function TradeList({ filters }: { filters: Filters }) {
  const { data, error, reload } = useLoad<Listed>(`/api/trades${query(filters)}`);
  const [adding, setAdding] = useState(false);
  const sync = useLoad<Status>('/api/sync/status');
  const loaded = useLoad<{ items: Setup[] }>('/api/setups');
  const setups = loaded.data?.items ?? [];
  const filtered = query(filters) !== '';

  return (
    <section aria-labelledby="trades-heading">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 id="trades-heading" className="text-2xl font-semibold tracking-tight">
          Trades
        </h2>
        <div className="flex gap-2">
          <a
            href="#/review"
            data-testid="trade-list-review-queue"
            className="self-center text-sm underline"
          >
            Review needs-review trades
          </a>
          {sync.data?.connected && (
            <SyncNow
              onDone={() => {
                void reload();
                void sync.reload();
              }}
            />
          )}
          <Button
            data-testid="fill-add"
            disabled={!!data && !!error}
            onClick={() => setAdding(true)}
          >
            Add execution
          </Button>
        </div>
      </div>
      {sync.data && needsLook(sync.data) && (
        <p
          data-testid="trade-sync-notice"
          className="border-open mb-3 rounded-md border p-2 text-sm"
        >
          Something needs a look after the last sync.{' '}
          <a href="#/sync" className="underline">
            Open Sync
          </a>
        </p>
      )}
      {sync.error && (
        <p data-testid="trade-sync-error" className="text-muted-foreground mb-3 text-sm">
          The sync status could not be loaded.
        </p>
      )}
      <TradeFilters filters={filters} setups={setups} />
      {loaded.error && (
        <p role="alert" data-testid="trade-filter-error" className="text-destructive mb-3">
          The list of setups could not be loaded. {loaded.error}
        </p>
      )}
      {filtered && (
        <p className="mb-3 text-sm">
          <a href={tradesHref()} data-testid="trade-filter-clear" className="underline">
            Clear filters
          </a>
        </p>
      )}
      {error && (
        <p role="alert" data-testid="trade-list-error" className="text-destructive">
          {error}
        </p>
      )}
      {!data && !error && <p data-testid="trade-list-loading">Loading…</p>}
      {data && data.items.length === 0 && (
        <Card>
          <p data-testid="trade-list-empty">
            {filtered
              ? 'No trades match these filters.'
              : 'No trades yet. They appear here after a sync.'}
          </p>
        </Card>
      )}
      {data && data.items.length > 0 && (
        <>
          <Totals totals={data.totals} />
          <Trades items={data.items} />
        </>
      )}
      {data && data.notScored.length > 0 && <NotScored fills={data.notScored} />}
      {adding && (
        <FillDialog
          open
          onClose={() => setAdding(false)}
          onSubmit={async ({ tradeId }) => {
            if (tradeId) location.hash = tradeHref(tradeId);
            else await reload();
          }}
        />
      )}
    </section>
  );
}

function Trades({ items }: { items: TradeSummary[] }) {
  return (
    <>
      <p className="text-muted-foreground mb-2 text-sm">
        {items.length === 1 ? '1 trade' : `${items.length} trades`}, newest first. Dates are US
        Eastern.
      </p>
      <Table label="Trades">
        <thead>
          <tr>
            {COLUMNS.map((name) => (
              <Th key={name} className={NUMBERS.has(name) ? 'text-right' : undefined}>
                {name}
              </Th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((t) => (
            <tr key={t.id} data-testid="trade-list-row" data-id={t.id}>
              <Td>
                <ResultLabel trade={t} />
              </Td>
              <Td>
                <SideLabel direction={t.direction} />
              </Td>
              <Td>
                <a
                  href={tradeHref(t.id)}
                  data-testid="trade-list-open"
                  className="text-accent font-semibold underline-offset-2 hover:underline"
                >
                  {t.symbol}
                </a>
                {t.needsReview && (
                  <Badge tone="open" className="ml-2">
                    Needs review
                  </Badge>
                )}
                {t.changedSinceReview && <Badge className="ml-2">Changed since review</Badge>}
              </Td>
              <Td>{t.entryDate}</Td>
              <Td className="text-right">{money(t.avgEntry)}</Td>
              <Td className="text-right">{t.quantity}</Td>
              <Td>{shown(t.exitDate)}</Td>
              <Td className="text-right">{money(t.avgExit)}</Td>
              <Td className="text-right">{money(t.cost)}</Td>
              <Td className="text-right">
                <Amount value={t.net} />
              </Td>
              <Td className="text-right">
                <Amount value={t.netPercent} text={percent(t.netPercent)} />
              </Td>
              <Td className="text-right">
                <Amount value={t.r} text={shown(t.r)} />
              </Td>
              <Td>{t.setup?.name ?? (t.noPlan ? 'No plan' : shown(null))}</Td>
              <Td className="max-w-48 truncate" title={t.mistakeTags.join(', ') || undefined}>
                {shown(t.mistakeTags.join(', '))}
              </Td>
              <Td className="max-w-48 truncate" title={t.notes || undefined}>
                {shown(t.notes)}
              </Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </>
  );
}

function NotScored({ fills }: { fills: FillView[] }) {
  return (
    <div data-testid="trade-unscored" className="mt-6">
      <h3 className="mb-2 text-base font-semibold">Not scored</h3>
      <p className="text-muted-foreground mb-2 text-sm">
        Only stocks and ETFs in US dollars are scored. These executions are kept.
      </p>
      <Table label="Executions not scored">
        <thead>
          <tr>
            {['Ticker', 'Type', 'Side', 'Shares', 'Price', 'Time'].map((name) => (
              <Th key={name}>{name}</Th>
            ))}
          </tr>
        </thead>
        <tbody>
          {fills.map((f) => (
            <tr key={f.id}>
              <Td>{f.symbol}</Td>
              <Td>{f.instrumentType}</Td>
              <Td>{f.side}</Td>
              <Td>{f.quantity}</Td>
              <Td>{money(f.price)}</Td>
              <Td>{easternTime(f.executedAt)}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}
