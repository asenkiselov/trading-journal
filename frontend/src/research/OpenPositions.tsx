/**
 * The viewer's own open positions, from their journal, beside a market update (D8bc-3).
 * Never part of the update: a shared update shows each reader their own positions.
 */
import { tradeHref } from '@/routes';
import type { TradeSummary } from '@/types';
import { useLoad } from '@/useLoad';
import type { MarketBlocks } from './types';

export function OpenPositions({ gate }: { gate: MarketBlocks['gate'] }) {
  const { data, error } = useLoad<{ items: TradeSummary[] }>('/api/trades?status=open');
  const red = gate?.status === 'RED';
  return (
    <section
      aria-labelledby="market-positions-heading"
      className="space-y-2 rounded-xl border border-dashed p-4"
    >
      <h3 id="market-positions-heading" className="text-base font-semibold">
        Your open positions
      </h3>
      <p className="text-muted-foreground text-sm">
        From your journal, not from the update; never shared.
      </p>
      {error && (
        <p role="alert" className="text-destructive text-sm">
          {error}
        </p>
      )}
      {data && !data.items.length && <p className="text-sm">No open positions.</p>}
      {data && data.items.length > 0 && (
        <ul className="text-sm">
          {data.items.map((trade) => (
            <li
              key={trade.id}
              data-testid="market-position"
              className="flex flex-wrap gap-x-2 border-t py-1.5"
            >
              <a href={tradeHref(trade.id)} className="font-semibold underline">
                {trade.symbol}
              </a>
              <span>
                {trade.direction} since {trade.entryDate}
              </span>
              {red && trade.direction === 'long' && (
                <span className="text-warn font-semibold">long against a RED gate</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
