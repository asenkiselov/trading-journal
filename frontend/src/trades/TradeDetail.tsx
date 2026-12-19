import { type ReactNode, useState } from 'react';
import { request } from '@/api';
import { easternTime } from '@/easternTime';
import { TradeChecks } from '@/breaks/TradeChecks';
import { TradeAgentEntries } from '@/agents/TradeAgentEntries';
import { TradePlan } from '@/plans/TradePlan';
import { ResearchPanel } from '@/research/ResearchPanel';
import { Amount } from '@/Amount';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { percent, shown } from '@/format';
import { money } from '@/money';
import { tradeHref, tradesHref } from '@/routes';
import type { FillView, TradeDetail as Trade } from '@/types';
import { useLoad } from '@/useLoad';
import { AdjustDialog } from './AdjustDialog';
import { CompleteTrade } from './CompleteTrade';
import { FillDialog } from './FillDialog';
import { FillTable } from './FillTable';
import { ResultLabel, SideLabel } from './Labels';
import { ReviewPanel } from './ReviewPanel';
import { ReviewReasons } from './ReviewReasons';
import { Screenshots } from './Screenshots';
import { ReviewQueue } from './ReviewQueue';
import { TrancheTable } from './TrancheTable';
import { VoidDialog } from './VoidDialog';

const Back = () => (
  <a href={tradesHref()} data-testid="trade-detail-back" className="text-sm underline">
    All trades
  </a>
);

type Asking =
  { kind: 'add' } | { kind: 'void-trade' } | { kind: 'correct' | 'void'; fill: FillView } | null;

const named = (f: FillView) =>
  `${f.side} of ${f.quantity} ${f.symbol} at ${money(f.price)}, ${easternTime(f.executedAt)},`;

/** The trade's answer, set large: what it made or lost, or how much is still open. */
function Result({ trade }: { trade: Trade }) {
  if (trade.status === 'voided') return null;
  const open = Number(trade.openQuantity) !== 0;
  return (
    <div
      data-testid="trade-detail-result"
      className="flex flex-wrap items-baseline gap-x-6 gap-y-1"
    >
      <p className="text-4xl font-bold tracking-tight">
        <Amount value={trade.net} />
      </p>
      <p className="text-muted-foreground text-lg">
        <Amount value={trade.netPercent} text={percent(trade.netPercent)} /> of the entry value
      </p>
      <p className="text-lg font-semibold">
        {trade.r === null ? (
          <span className="text-muted-foreground font-normal">No R yet</span>
        ) : (
          <Amount value={trade.r} text={`${trade.r} R`} />
        )}
      </p>
      {open && (
        <p className="text-open text-lg font-semibold">{trade.openQuantity} shares still open</p>
      )}
    </div>
  );
}

export function TradeDetail({ id, queue = false }: { id: string; queue?: boolean }) {
  const [asking, setAsking] = useState<Asking>(null);
  const { data, error, missing, reload, set } = useLoad<Trade>(
    `/api/trades/${encodeURIComponent(id)}`,
  );

  const path = `/api/trades/${encodeURIComponent(id)}`;

  if (missing)
    return (
      <Card data-testid="trade-detail-empty">
        {data ? (
          <p className="mb-2">
            This change replaced or removed the trade.{' '}
            <a
              href={tradesHref({ symbol: data.symbol })}
              data-testid="trade-detail-symbol"
              className="underline"
            >
              See the {data.symbol} trades
            </a>
          </p>
        ) : (
          <p className="mb-2">This trade is not found. A sync may have merged or cancelled it.</p>
        )}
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

  // every figure of the trade, in groups by what it is about
  const groups: [string, [string, ReactNode][]][] = [
    [
      'Dates',
      [
        ['Entered (US Eastern)', data.entryDate],
        ['Exited (US Eastern)', shown(data.exitDate)],
        ['Days held', shown(data.holdDays)],
      ],
    ],
    [
      'Size',
      [
        ['Shares', data.quantity],
        ['Still open', data.openQuantity],
        ['Average entry', money(data.avgEntry)],
        ['Average exit', money(data.avgExit)],
        ['Cost', money(data.cost)],
      ],
    ],
    [
      'Money',
      [
        ['Gross', money(data.gross)],
        ['Fees', money(data.fees)],
        ['Net', <Amount value={data.net} />],
        ['Net on entry value', percent(data.netPercent)],
        ['Gross on entry value', percent(data.pnlPercent)],
      ],
    ],
    [
      'Risk',
      [
        ['Initial risk', money(data.risk)],
        ['R', shown(data.r)],
      ],
    ],
  ];

  const editable = data.status !== 'voided';
  const stale = !!error;
  const close = () => setAsking(null);

  async function changeFill(fill: FillView, what: 'adjustments' | 'void', values: object) {
    await request(`/api/fills/${fill.id}/${what}`, 'POST', values);
    await reload();
  }

  return (
    <section className="space-y-4" aria-labelledby="trade-heading">
      <Back />
      {queue && <ReviewQueue current={data.id} changed={data} />}
      <h2 id="trade-heading" className="text-2xl font-semibold tracking-tight">
        {data.symbol} <SideLabel direction={data.direction} /> <ResultLabel trade={data} />
        {data.needsReview && (
          <Badge tone="open" className="ml-2">
            Needs review
          </Badge>
        )}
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
      <Result trade={data} />
      <div
        data-testid="trade-detail-summary"
        className="bg-card grid grid-cols-1 divide-y rounded-md border text-sm sm:grid-cols-2 sm:divide-y-0 xl:grid-cols-4 xl:divide-x"
      >
        {groups.map(([name, figures]) => (
          <section key={name} aria-label={name} className="px-4 py-3">
            <h3 className="text-muted-foreground mb-1.5 text-xs font-medium">{name}</h3>
            <dl className="space-y-1">
              {figures.map(([label, value]) => (
                <div key={label} className="flex justify-between gap-4">
                  <dt className="text-muted-foreground">{label}</dt>
                  <dd className="text-right font-medium">{value}</dd>
                </div>
              ))}
            </dl>
          </section>
        ))}
      </div>
      {/* wide windows: the trade on the left; what was checked, planned and offered beside it */}
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(18rem,24rem)]">
        <div className="min-w-0 space-y-4">
          {data.needsReview && <ReviewReasons trade={data} />}
          {data.status !== 'voided' && <CompleteTrade trade={data} stale={!!error} onSaved={set} />}
          <TrancheTable trade={data} stale={stale} reload={reload} />
          <ReviewPanel trade={data} stale={stale} onSaved={set} />
          <Screenshots trade={data} stale={stale} reload={reload} />
          <ResearchPanel symbol={data.symbol} tradeId={data.id} />
        </div>
        <div className="min-w-0 space-y-4">
          <TradeChecks tradeId={data.id} />
          <TradePlan tradeId={data.id} onChanged={() => void reload()} />
          <TradeAgentEntries tradeId={data.id} onChanged={() => void reload()} />
        </div>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold">Executions</h3>
        {editable && (
          <div className="flex gap-2">
            <Button
              data-testid="fill-add"
              disabled={stale}
              onClick={() => setAsking({ kind: 'add' })}
            >
              Add execution
            </Button>
            <Button
              variant="secondary"
              data-testid="trade-void"
              disabled={stale}
              onClick={() => setAsking({ kind: 'void-trade' })}
            >
              Void trade
            </Button>
          </div>
        )}
      </div>
      <FillTable
        fills={data.fills}
        actions={
          editable
            ? {
                disabled: stale,
                onCorrect: (fill) => setAsking({ kind: 'correct', fill }),
                onVoid: (fill) => setAsking({ kind: 'void', fill }),
              }
            : undefined
        }
      />

      {asking?.kind === 'add' && (
        <FillDialog
          open
          preset={data}
          onClose={close}
          onSubmit={async ({ tradeId }) => {
            if (tradeId && tradeId !== data.id) location.hash = tradeHref(tradeId);
            else await reload();
          }}
        />
      )}
      {asking?.kind === 'correct' && (
        <AdjustDialog
          open
          fill={asking.fill}
          onClose={close}
          onSubmit={(values) => changeFill(asking.fill, 'adjustments', values)}
        />
      )}
      {asking?.kind === 'void' && (
        <VoidDialog
          open
          title="Void execution"
          warning={`The ${named(asking.fill)} leaves every figure, in every trade that holds it.`}
          onClose={close}
          onSubmit={(values) => changeFill(asking.fill, 'void', values)}
        />
      )}
      {asking?.kind === 'void-trade' && (
        <VoidDialog
          open
          title="Void trade"
          warning="The trade and all its executions leave every total."
          onClose={close}
          onSubmit={async (values) => set(await request<Trade>(`${path}/void`, 'POST', values))}
        />
      )}
    </section>
  );
}
