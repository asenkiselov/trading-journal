/** Plans: saved before the money moves, sized and checked (spec 5). */
import { useState } from 'react';
import { request } from '@/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Table, Td, Th } from '@/components/ui/table';
import { Select } from '@/components/ui/select';
import { easternTime } from '@/easternTime';
import { planHref, tradeHref } from '@/routes';
import { useSubmit } from '@/trades/useSubmit';
import type { Setup } from '@/types';
import { useLoad } from '@/useLoad';
import { PlanModal } from './PlanModal';
import { type Plan, type PlanState, type PlanValues, STATE_NAMES, VERDICT_NAMES } from './types';
import { usePlanSave } from './usePlans';

export const blankPlan = (): PlanValues => ({
  broker: '',
  account: '',
  symbol: '',
  direction: 'long',
  setupId: '',
  entry: '',
  stop: '',
  verdict: 'CONDITIONAL_PASS',
  conditions: '',
  analysisNote: '',
});

export function PlansPage() {
  // 'ready': open plans whose 24-hour wait is over (PLAN-P1-002)
  const [state, setState] = useState<PlanState | 'ready' | ''>('');
  const path =
    state === 'ready'
      ? '/api/plans?ready=true'
      : state
        ? `/api/plans?state=${state}`
        : '/api/plans';
  const { data, error: loadError, reload } = useLoad<Plan[]>(path);
  const setups = useLoad<{ items: Setup[] }>('/api/setups').data?.items ?? [];
  const accept = useSubmit();
  const { save, sending, error, fieldErrors, reset } = usePlanSave();
  const [adding, setAdding] = useState(false);

  return (
    <section aria-labelledby="plans-heading" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="plans-heading" className="text-2xl font-semibold tracking-tight">
          Plans
        </h2>
        <div className="flex items-center gap-2">
          <Select
            aria-label="Show plans that are"
            data-testid="plan-filter"
            value={state}
            onChange={(event) => setState(event.target.value as PlanState | 'ready' | '')}
          >
            <option value="">All</option>
            <option value="ready">Ready to enter</option>
            {Object.entries(STATE_NAMES).map(([value, name]) => (
              <option key={value} value={value}>
                {name}
              </option>
            ))}
          </Select>
          <Button
            className="whitespace-nowrap"
            data-testid="plan-add"
            onClick={() => {
              reset();
              setAdding(true);
            }}
          >
            New plan
          </Button>
        </div>
      </div>
      {loadError && (
        <p role="alert" data-testid="plan-load-error" className="text-destructive">
          {loadError}
        </p>
      )}
      {accept.error && (
        <p role="alert" data-testid="plan-accept-error" className="text-destructive">
          {accept.error}
        </p>
      )}
      {!data && !loadError && <p data-testid="plan-loading">Loading…</p>}
      {data?.length === 0 && <p data-testid="plan-empty">No plans yet.</p>}
      {data && data.length > 0 && (
        <Table label="List of plans">
          <thead>
            <tr className="text-left">
              <Th>Ticker</Th>
              <Th>Direction</Th>
              <Th>Verdict</Th>
              <Th className="text-right">Shares</Th>
              <Th>Saved</Th>
              <Th>Ready from</Th>
              <Th>State</Th>
              <Th>
                <span className="sr-only">Actions</span>
              </Th>
            </tr>
          </thead>
          <tbody>
            {data.map((plan) => (
              <tr key={plan.id} data-testid="plan-list-row" data-id={plan.id}>
                <Td>
                  <a
                    className="text-accent font-semibold underline-offset-2 hover:underline"
                    href={planHref(plan.id)}
                  >
                    {plan.symbol}
                  </a>
                </Td>
                <Td>{plan.direction}</Td>
                <Td>
                  <Badge
                    data-testid="plan-verdict"
                    tone={plan.current.verdict === 'FAIL' ? 'loss' : 'open'}
                  >
                    {VERDICT_NAMES[plan.current.verdict]}
                  </Badge>
                </Td>
                <Td className="text-right">{plan.current.shares ?? '—'}</Td>
                <Td>
                  {easternTime(plan.identifiedAt)}
                  {plan.byAgent && <span className="text-muted-foreground"> by {plan.author}</span>}
                </Td>
                <Td>{easternTime(plan.readyAt)}</Td>
                <Td>
                  {plan.tradeId ? (
                    <a className="underline" href={tradeHref(plan.tradeId)}>
                      {STATE_NAMES[plan.state]}
                    </a>
                  ) : (
                    STATE_NAMES[plan.state]
                  )}
                  {plan.ready && (
                    <span data-testid="plan-ready" className="text-gain ml-2 text-xs font-medium">
                      Ready
                    </span>
                  )}
                </Td>
                <Td>
                  {plan.state === 'awaiting_acceptance' && (
                    <Button
                      data-testid="plan-accept"
                      disabled={accept.sending}
                      onClick={() =>
                        void accept.send(async () => {
                          await request(
                            `/api/plans/${encodeURIComponent(plan.id)}/accept`,
                            'POST',
                            {
                              version: plan.current.number,
                            },
                          );
                          await reload();
                        })
                      }
                    >
                      Accept
                      <span className="sr-only"> the plan for {plan.symbol}</span>
                    </Button>
                  )}
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      {adding && (
        <PlanModal
          open
          start={blankPlan()}
          editing={false}
          sending={sending}
          error={error}
          fieldErrors={fieldErrors}
          setups={setups}
          onClose={() => !sending && setAdding(false)}
          onSubmit={(values) =>
            void save('/api/plans', 'POST', values, () => {
              setAdding(false);
              void reload();
            })
          }
        />
      )}
    </section>
  );
}
