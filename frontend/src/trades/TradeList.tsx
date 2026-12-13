import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { Table, Td, Th } from '@/components/ui/table';
import { easternTime } from '@/easternTime';
import { DIRECTIONS, RESULTS, shown, STATUSES } from '@/format';
import { type Filters, query, tradeHref, tradesHref } from '@/routes';
import type { FillView, Setup, TradeSummary } from '@/types';
import { useLoad } from '@/useLoad';
import { TradeFilters } from './TradeFilters';

interface Listed {
  items: TradeSummary[];
  notScored: FillView[];
}

const COLUMNS = [
  'Ticker',
  'Direction',
  'Status',
  'Entered',
  'Exited',
  'Shares',
  'Net',
  'R',
  'Result',
  'Setup',
];

export function TradeList({ filters }: { filters: Filters }) {
  const { data, error } = useLoad<Listed>(`/api/trades${query(filters)}`);
  const loaded = useLoad<{ items: Setup[] }>('/api/setups');
  const setups = loaded.data?.items ?? [];
  const filtered = query(filters) !== '';

  return (
    <section aria-labelledby="trades-heading">
      <h2 id="trades-heading" className="mb-3 text-lg font-semibold">
        Trades
      </h2>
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
      {data && data.items.length > 0 && <Trades items={data.items} />}
      {data && data.notScored.length > 0 && <NotScored fills={data.notScored} />}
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
              <Th key={name}>{name}</Th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((t) => (
            <tr key={t.id} data-testid="trade-list-row" data-id={t.id}>
              <Td>
                <a href={tradeHref(t.id)} data-testid="trade-list-open" className="underline">
                  {t.symbol}
                </a>
              </Td>
              <Td>{DIRECTIONS[t.direction]}</Td>
              <Td>
                {STATUSES[t.status]}
                {t.needsReview && <Badge className="ml-2">Needs review</Badge>}
              </Td>
              <Td>{t.entryDate}</Td>
              <Td>{shown(t.exitDate)}</Td>
              <Td>{t.quantity}</Td>
              <Td>{t.net}</Td>
              <Td>{shown(t.r)}</Td>
              <Td>{RESULTS[t.result]}</Td>
              <Td>{t.setup?.name ?? (t.noPlan ? 'No plan' : shown(null))}</Td>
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
      <h3 className="mb-2 font-semibold">Not scored</h3>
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
              <Td>{f.price}</Td>
              <Td>{easternTime(f.executedAt)}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}
