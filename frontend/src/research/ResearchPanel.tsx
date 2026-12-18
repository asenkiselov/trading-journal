/** Research on a ticker, shown on its trades, plans and watchlist entries (API-P0-014). */
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { useLoad } from '@/useLoad';
import { NothingFound, useResearchSearch, withWords } from './ResearchSearch';
import { AnalysisView } from './AnalysisView';
import type { AnalysisItem, AnalysisList } from './types';

const TYPE_NAMES: Record<string, string> = {
  setup: 'Setup',
  news: 'News',
  sentiment: 'Sentiment',
  review: 'Review',
  other: 'Other',
  market: 'Market',
};

function Item({ item, here }: { item: AnalysisItem; here: string | null }) {
  const [open, setOpen] = useState(false);
  const latest = item.latest;
  return (
    <li data-testid="research-list-row" data-id={item.id} className="space-y-2 border-t py-2">
      <div className="flex flex-wrap items-baseline gap-x-2">
        <Button
          data-testid="research-open"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="font-semibold"
        >
          {latest.title}
        </Button>
        <span className="text-muted-foreground text-xs">
          {TYPE_NAMES[item.type] ?? item.type} · {latest.date} · {item.author}
          {latest.verdict && ` · ${latest.verdict}`}
          {item.versions > 1 && ` · ${item.versions} versions`}
          {item.newTicker && ' · new ticker'}
          {here && ` · ${here}`}
        </span>
      </div>
      {open && <AnalysisView id={item.id} />}
    </li>
  );
}

export function ResearchPanel({
  symbol,
  planId,
  tradeId,
}: {
  symbol: string;
  planId?: string;
  tradeId?: string;
}) {
  const { words, form } = useResearchSearch(`Search research on ${symbol}`);
  const { data, error } = useLoad<AnalysisList>(
    withWords(`/api/analyses?subject=ticker&symbol=${encodeURIComponent(symbol)}`, words),
  );
  const here = (item: AnalysisItem) =>
    (planId && item.planId === planId && 'on this plan') ||
    (tradeId && item.tradeId === tradeId && 'on this trade') ||
    null;
  return (
    <section aria-labelledby={`research-${symbol}`} data-testid="research" className="space-y-2">
      <h3 id={`research-${symbol}`} className="text-base font-semibold">
        Research on {symbol}
      </h3>
      {form}
      {error && (
        <p role="alert" data-testid="research-error" className="text-destructive">
          {error}
        </p>
      )}
      {data && !data.items.length && words && <NothingFound words={words} />}
      {data && !data.items.length && !words && (
        <p data-testid="research-empty" className="text-muted-foreground text-sm">
          No research yet.
        </p>
      )}
      {data && data.items.length > 0 && (
        <ul className="text-sm">
          {data.items.map((item) => (
            <Item key={item.id} item={item} here={here(item)} />
          ))}
        </ul>
      )}
    </section>
  );
}
