/** The plan that covers a trade, what it suggests, and the choice of another (spec 5). */
import { AgainstActual } from './AgainstActual';
import { request } from '@/api';
import { useFresh } from '@/breaks/useBreaks';
import { Button } from '@/components/ui/button';
import { Select } from '@/components/ui/select';
import { easternTime } from '@/easternTime';
import { money } from '@/money';
import { planHref } from '@/routes';
import { useSubmit } from '@/trades/useSubmit';
import type { Setup } from '@/types';
import { useLoad } from '@/useLoad';
import { type TradePlanView, VERDICT_NAMES } from './types';

export function TradePlan({ tradeId, onChanged }: { tradeId: string; onChanged: () => void }) {
  const path = `/api/trades/${encodeURIComponent(tradeId)}/plan`;
  const { data, error: loadError, set } = useFresh<TradePlanView>(path);
  const setups = useLoad<{ items: Setup[] }>('/api/setups').data?.items ?? [];
  const { send, sending, error } = useSubmit();
  const change = (action: () => Promise<void>) =>
    void send(async () => {
      await action();
      onChanged();
    });
  const choose = (planId: string | null) =>
    change(async () => set(await request<TradePlanView>(path, 'PUT', { planId })));

  const plan = data?.plan;
  const others = data?.choices.filter((c) => c.id !== plan?.id) ?? [];
  const setupName = (id: string) => setups.find((s) => s.id === id)?.name ?? 'the planned setup';

  return (
    <section
      aria-labelledby="trade-plan-heading"
      data-testid="trade-plan"
      className="space-y-2 text-sm"
    >
      <h3 id="trade-plan-heading" className="text-base font-semibold">
        Plan
      </h3>
      {(loadError || error) && (
        <p role="alert" data-testid="trade-plan-error" className="text-destructive">
          {error ?? loadError}
        </p>
      )}
      {!data && !loadError && <p>Loading…</p>}
      {data && !plan && <p>No plan is linked to this trade.</p>}
      {plan && (
        <div className="space-y-1">
          <p>
            <a className="underline" href={planHref(plan.id)}>
              {VERDICT_NAMES[plan.version.verdict]}
            </a>{' '}
            · saved {easternTime(plan.identifiedAt)}
            {plan.byAgent && ` by ${plan.author}`} ·{' '}
            {plan.linkKind === 'user' ? 'chosen by you' : 'linked by the app'}
          </p>
          <p>
            Planned: entry {money(plan.version.entry)}, stop {money(plan.version.stop)},{' '}
            {plan.version.shares === null ? 'no size' : `${plan.version.shares} shares`} (version{' '}
            {plan.version.number})
          </p>
          <AgainstActual compared={plan.againstActual} />
        </div>
      )}
      {data?.suggested.setupId && (
        <p className="flex flex-wrap items-center gap-2">
          Suggested by the plan: setup {setupName(data.suggested.setupId)}
          <Button
            data-testid="trade-plan-confirm-setup"
            disabled={sending}
            onClick={() =>
              change(async () => {
                await request(`/api/trades/${encodeURIComponent(tradeId)}`, 'PATCH', {
                  setupId: data.suggested.setupId,
                });
              })
            }
          >
            Confirm the setup
          </Button>
        </p>
      )}
      {data?.suggested.stop && (
        <p className="flex flex-wrap items-center gap-2">
          Suggested by the plan: stop {money(data.suggested.stop)}
          <Button
            data-testid="trade-plan-confirm-stop"
            disabled={sending}
            onClick={() =>
              change(async () => set(await request<TradePlanView>(`${path}/confirm-stop`, 'POST')))
            }
          >
            Confirm the stop
          </Button>
        </p>
      )}
      {data && (others.length > 0 || plan) && (
        <div className="flex flex-wrap items-center gap-2">
          {others.length > 0 && (
            <Select
              aria-label="Choose another plan"
              data-testid="trade-plan-choose"
              value=""
              disabled={sending}
              onChange={(event) => event.target.value && choose(event.target.value)}
            >
              <option value="">Choose another plan…</option>
              {others.map((other) => (
                <option key={other.id} value={other.id}>
                  {easternTime(other.identifiedAt)} · {VERDICT_NAMES[other.current.verdict]} · entry{' '}
                  {other.current.entry}, stop {other.current.stop}
                </option>
              ))}
            </Select>
          )}
          {plan && (
            <Button data-testid="trade-plan-unlink" disabled={sending} onClick={() => choose(null)}>
              Unlink: no plan
            </Button>
          )}
        </div>
      )}
    </section>
  );
}
