import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { easternTime } from '@/easternTime';
import { tradeHref } from '@/routes';
import { BreakRow } from './BreakRow';
import { ruleOf, STATES } from './names';
import type { BreakList, BreakState } from './types';
import { useBreaks } from './useBreaks';

const ORDER = Object.keys(STATES) as BreakState[];
const EMPTY: Record<BreakState, string> = {
  unexplained: 'No break waits for a reason.',
  explained: 'No explained breaks.',
  cleared: 'No break was cleared by a correction.',
  retrospective: 'No breaks from before your first limits.',
};

/** Every broken rule, and why (RUL-P0-017 to 019). */
export function BreaksPage() {
  const { data, error } = useBreaks();
  const [state, setState] = useState<BreakState>('unexplained');
  const [done, setDone] = useState(false);
  const items = data?.items.filter((item) => item.state === state) ?? [];

  return (
    <section aria-labelledby="breaks-heading" className="space-y-4">
      <h2 id="breaks-heading" className="text-2xl font-semibold tracking-tight">
        Broken rules
      </h2>
      {error && (
        <p role="alert" data-testid="breaks-load-error" className="text-destructive">
          {error} {data && 'What is shown may be out of date.'}
        </p>
      )}
      {!data && !error && <p data-testid="breaks-loading">Loading…</p>}
      {data && (
        <>
          <Checked data={data} />
          <div role="group" aria-label="Show" className="flex flex-wrap gap-2">
            {ORDER.map((name) => (
              <Button
                key={name}
                data-testid={`breaks-filter-${name}`}
                aria-pressed={state === name}
                className="aria-pressed:border-accent aria-pressed:font-semibold"
                onClick={() => {
                  setState(name);
                  setDone(false);
                }}
              >
                {STATES[name]} ({data.counts[name]})
              </Button>
            ))}
          </div>
          <p role="status" data-testid="breaks-done" className="text-sm">
            {done && 'The reason is saved.'}
          </p>
          {items.map((item) => (
            <BreakRow key={item.id} item={item} linked onSaved={() => setDone(true)} />
          ))}
          {items.length === 0 && data.checkedAt && <p data-testid="breaks-empty">{EMPTY[state]}</p>}
          <Unknown unknown={data.unknown} />
        </>
      )}
    </section>
  );
}

function Checked({ data }: { data: BreakList }) {
  return (
    <>
      {data.failedAt && (
        <p role="alert" data-testid="breaks-stale" className="text-destructive">
          The check of {easternTime(data.failedAt)} failed, so this list may be out of date. It is
          tried again after the next change or sync.
        </p>
      )}
      <p data-testid="breaks-checked" className="text-muted-foreground text-sm">
        {data.checkedAt
          ? `Last checked ${easternTime(data.checkedAt)}.`
          : 'Your trades have not been checked yet. That happens after the next change or sync.'}
      </p>
    </>
  );
}

function Unknown({ unknown }: { unknown: BreakList['unknown'] }) {
  if (unknown.length === 0) return null;
  return (
    <Card data-testid="breaks-unknown" className="p-4 text-sm">
      <h3 className="mb-1 text-base font-semibold">Could not be checked ({unknown.length})</h3>
      <p className="text-muted-foreground mb-2">
        Something is missing, so these are not counted as passed. Open the trade to see what.
      </p>
      <ul className="space-y-1">
        {unknown.map((trade) => (
          <li key={trade.tradeId}>
            <a href={tradeHref(trade.tradeId)} className="underline">
              {trade.symbol}
            </a>
            : {trade.rules.map((rule) => ruleOf(rule).name).join(', ')}
          </li>
        ))}
      </ul>
    </Card>
  );
}
