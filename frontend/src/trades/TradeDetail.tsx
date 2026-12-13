import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { DIRECTIONS, percent, RESULTS, shown, STATUSES } from '@/format';
import { tradesHref } from '@/routes';
import type { TradeDetail as Trade } from '@/types';
import { useLoad } from '@/useLoad';
import { CompleteTrade } from './CompleteTrade';
import { FillTable } from './FillTable';
import { ReviewReasons } from './ReviewReasons';
import { TrancheTable } from './TrancheTable';

const Back = () => (
  <a href={tradesHref()} data-testid="trade-detail-back" className="text-sm underline">
    All trades
  </a>
);

export function TradeDetail({ id }: { id: string }) {
  const { data, error, missing, reload, set } = useLoad<Trade>(
    `/api/trades/${encodeURIComponent(id)}`,
  );

  if (missing)
    return (
      <Card data-testid="trade-detail-empty">
        <p className="mb-2">This trade is not found. A sync may have merged or cancelled it.</p>
        <Back />
      </Card>
    );
  if (!data)
    return error ? (
      <p role="alert" data-testid="trade-detail-error" className="text-destructive">
        {error}
      </p>
    ) : (
      <p data-testid="trade-detail-loading">Loading…</p>
    );

  const figures: [string, string][] = [
    ['Entered (US Eastern)', data.entryDate],
    ['Exited (US Eastern)', shown(data.exitDate)],
    ['Days held', shown(data.holdDays)],
    ['Shares', data.quantity],
    ['Still open', data.openQuantity],
    ['Average entry', data.avgEntry],
    ['Average exit', shown(data.avgExit)],
    ['Gross', data.gross],
    ['Fees', data.fees],
    ['Net', data.net],
    ['Initial risk', shown(data.risk)],
    ['R', shown(data.r)],
    ['Profit or loss on entry value', percent(data.pnlPercent)],
    ['Result', RESULTS[data.result]],
  ];

  return (
    <section className="space-y-4" aria-labelledby="trade-heading">
      <Back />
      <h2 id="trade-heading" className="text-lg font-semibold">
        {data.symbol} {DIRECTIONS[data.direction].toLowerCase()},{' '}
        {STATUSES[data.status].toLowerCase()}
        {data.needsReview && <Badge className="ml-2">Needs review</Badge>}
      </h2>
      {error && (
        <p role="alert" data-testid="trade-detail-error" className="text-destructive">
          {error} What is shown may be out of date. Reload the page before changing stops.
        </p>
      )}
      {data.status === 'voided' && (
        <Card data-testid="trade-voided" className="p-4 text-sm">
          <p>Voided and left out of all totals: {data.voidReason}</p>
          <p>Setup: {data.setup?.name ?? shown(null)}</p>
          {data.noPlan && <p>No plan</p>}
          {data.notes && <p className="whitespace-pre-wrap">Notes: {data.notes}</p>}
        </Card>
      )}
      {data.needsReview && <ReviewReasons trade={data} />}
      <Card className="p-4">
        <dl
          data-testid="trade-detail-summary"
          className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm md:grid-cols-4"
        >
          {figures.map(([label, value]) => (
            <div key={label}>
              <dt className="text-muted-foreground">{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </Card>
      {data.status !== 'voided' && <CompleteTrade trade={data} onSaved={set} />}
      <TrancheTable trade={data} stale={!!error} reload={reload} />
      <h3 className="font-semibold">Executions</h3>
      <FillTable fills={data.fills} />
    </section>
  );
}
