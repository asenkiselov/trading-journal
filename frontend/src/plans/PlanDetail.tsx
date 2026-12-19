/** One plan: its versions, which limits it would break now, and what can still be done. */
import { AgainstActual } from './AgainstActual';
import { useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { easternTime } from '@/easternTime';
import { money } from '@/money';
import { tradeHref } from '@/routes';
import { useSubmit } from '@/trades/useSubmit';
import type { Setup } from '@/types';
import { ResearchPanel } from '@/research/ResearchPanel';
import { useLoad } from '@/useLoad';
import { PlanModal } from './PlanModal';
import { Preview } from './Preview';
import { type PlanDetail, type PlanValues, STATE_NAMES, VERDICT_NAMES } from './types';
import { usePlanSave } from './usePlans';

export function PlanDetailPage({ id }: { id: string }) {
  const path = `/api/plans/${encodeURIComponent(id)}`;
  const { data, error: loadError, set } = useLoad<PlanDetail>(path);
  const setups = useLoad<{ items: Setup[] }>('/api/setups').data?.items ?? [];
  const action = useSubmit();
  const { save, sending, error, fieldErrors, reset } = usePlanSave();
  const [editing, setEditing] = useState(false);
  const setupName = (setupId: string | null) =>
    setupId ? (setups.find((s) => s.id === setupId)?.name ?? 'A setup') : 'None';

  if (loadError)
    return (
      <p role="alert" data-testid="plan-load-error" className="text-destructive">
        {loadError}
      </p>
    );
  if (!data) return <p data-testid="plan-loading">Loading…</p>;

  const changeable = !data.frozen && ['open', 'awaiting_acceptance'].includes(data.state);
  const now = data.current;
  const start: PlanValues = {
    broker: data.broker,
    account: data.account,
    symbol: data.symbol,
    direction: data.direction,
    setupId: now.setupId ?? '',
    entry: now.entry,
    stop: now.stop,
    verdict: now.verdict,
    conditions: now.conditions,
    analysisNote: now.analysisNote,
  };
  const post = (what: string, body?: unknown) =>
    void action.send(async () => set(await request<PlanDetail>(`${path}/${what}`, 'POST', body)));

  return (
    <section aria-labelledby="plan-heading" className="space-y-3">
      <h2 id="plan-heading" className="text-2xl font-semibold tracking-tight">
        Plan: {data.symbol} {data.direction} ({data.broker} {data.account})
      </h2>
      <p data-testid="plan-state">
        {STATE_NAMES[data.state]} · saved {easternTime(data.identifiedAt)}
        {data.byAgent && ` by ${data.author}`} · ready from {easternTime(data.readyAt)} · expires{' '}
        {easternTime(data.expiresAt)}
        {data.tradeId && (
          <>
            {' · '}
            <a className="underline" href={tradeHref(data.tradeId)}>
              the trade
            </a>
          </>
        )}
      </p>
      {data.frozen && (
        <p data-testid="plan-frozen">
          This plan is frozen: it was linked to a trade, so it can no longer change.
        </p>
      )}
      {action.error && (
        <p role="alert" data-testid="plan-error" className="text-destructive">
          {action.error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {data.state === 'awaiting_acceptance' && (
          <Button
            data-testid="plan-accept"
            disabled={action.sending}
            // accepting names the version shown, so a change made meanwhile is not accepted unseen
            onClick={() => post('accept', { version: data.current.number })}
          >
            Accept
          </Button>
        )}
        {changeable && (
          <>
            <Button
              data-testid="plan-edit"
              onClick={() => {
                reset();
                setEditing(true);
              }}
            >
              Change
            </Button>
            <Button
              variant="secondary"
              data-testid="plan-cancel"
              disabled={action.sending}
              onClick={() => post('cancel')}
            >
              Cancel the plan
            </Button>
          </>
        )}
      </div>
      {data.againstActual && (
        <Card className="p-4">
          <AgainstActual compared={data.againstActual} />
        </Card>
      )}
      <Card className="p-4">
        <h3 className="mb-2 text-base font-semibold">If it were entered now</h3>
        <Preview
          shares={now.shares}
          risk={now.risk}
          position={now.position}
          target2r={now.target2r}
          target3r={now.target3r}
          sizeReason={now.sizeReason}
          items={data.preview}
          ban={data.ban}
        />
      </Card>
      <h3 className="text-base font-semibold">Versions, newest first</h3>
      <ul className="space-y-2">
        {data.versions.map((v) => (
          <li key={v.number}>
            <Card data-testid="plan-version" className="space-y-1 p-4 text-sm">
              <p className="font-semibold">
                Version {v.number} · {easternTime(v.createdAt)} · {v.author}
              </p>
              <p>
                {VERDICT_NAMES[v.verdict]} · setup {setupName(v.setupId)}
                {v.setupText && ` (${v.setupText})`} · entry {money(v.entry)} · stop {money(v.stop)}{' '}
                · {v.shares === null ? 'no size' : `${v.shares} shares`}
              </p>
              <p className="text-muted-foreground">
                Sized from account value {money(v.accountValue)}, risk limit {v.riskLimit ?? '—'}%,
                position limit {v.positionLimit ?? '—'}%
              </p>
              {v.conditions && <p>Conditions: {v.conditions}</p>}
              {v.analysisNote && <p className="whitespace-pre-wrap">{v.analysisNote}</p>}
            </Card>
          </li>
        ))}
      </ul>
      <ResearchPanel symbol={data.symbol} planId={data.id} />
      {editing && (
        <PlanModal
          open
          start={start}
          editing
          sending={sending}
          error={error}
          fieldErrors={fieldErrors}
          setups={setups}
          onClose={() => !sending && setEditing(false)}
          onSubmit={(values) =>
            void save(path, 'PUT', values, (found) => {
              set(found);
              setEditing(false);
            })
          }
        />
      )}
    </section>
  );
}
