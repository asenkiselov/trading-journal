import { useState } from 'react';
import { Tab, Tabs } from '@/components/ui/tabs';
import { Card } from '@/components/ui/card';
import { cn } from '@/lib/utils';
import { easternTime } from '@/easternTime';
import { tradeHref } from '@/routes';
import { BreakRow } from './BreakRow';
import { ruleOf, STATES } from './names';
import type { BreakList, BreakState } from './types';
import { useBreaks } from './useBreaks';

const ORDER = Object.keys(STATES) as BreakState[];
const EMPTY: Record<BreakState, string> = {
  unexplained: 'Every break so far has a reason or was cleared.',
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
          <Headline waiting={data.counts.unexplained} />
          <Checked data={data} />
          <Tabs aria-label="Show">
            {ORDER.map((name) => (
              <Tab
                key={name}
                data-testid={`breaks-filter-${name}`}
                selected={state === name}
                onClick={() => {
                  setState(name);
                  setDone(false);
                }}
              >
                {STATES[name]} ({data.counts[name]})
              </Tab>
            ))}
          </Tabs>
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

/** The screen's one large line: how many breaks still wait for a reason. */
function Headline({ waiting }: { waiting: number }) {
  return (
    <p
      data-testid="breaks-headline"
      className={cn('text-2xl font-bold tracking-tight sm:text-3xl', waiting > 0 && 'text-loss')}
    >
      {waiting === 0
        ? 'No break waits for a reason.'
        : `${waiting} ${waiting === 1 ? 'break waits' : 'breaks wait'} for a reason.`}
    </p>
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
