import { type FormEvent, useState } from 'react';
import { request } from '@/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { easternTime } from '@/easternTime';
import { trancheName } from '@/format';
import { tradeHref } from '@/routes';
import { useSubmit } from '@/trades/useSubmit';
import { figure, figureNames, ruleOf, STATES } from './names';
import type { Break } from './types';

interface Props {
  item: Break;
  /** on the trade's own page the trade is not named again */
  linked?: boolean;
  onSaved?: () => void;
}

export function BreakRow({ item, linked, onSaved }: Props) {
  const [limitName, actualName] = figureNames(item.rule);
  const about = item.tranche === null ? '' : `, ${trancheName(item.tranche)}`;
  return (
    <Card data-testid="break-row" data-id={item.id} className="space-y-2 p-4 text-sm">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-semibold">{ruleOf(item.rule).broken}</span>
        {linked && item.tradeId ? (
          <a href={tradeHref(item.tradeId)} data-testid="break-trade" className="underline">
            {item.symbol}
            {about}
          </a>
        ) : (
          (linked || about) && (
            <span>{linked ? item.symbol + about : trancheName(item.tranche ?? 0)}</span>
          )
        )}
        <span className="text-muted-foreground">{easternTime(item.at)}</span>
        <Badge tone={item.state === 'unexplained' ? 'loss' : 'none'}>{STATES[item.state]}</Badge>
      </div>
      {item.actual !== null && (
        <dl className="flex flex-wrap gap-x-6 gap-y-1">
          {item.limit !== null && (
            <div className="flex gap-2">
              <dt className="text-muted-foreground">{limitName}</dt>
              <dd>{figure(item.limit, item.unit, item.actual)}</dd>
            </div>
          )}
          <div className="flex gap-2">
            <dt className="text-muted-foreground">{actualName}</dt>
            <dd className="font-semibold">{figure(item.actual, item.unit, item.limit)}</dd>
          </div>
        </dl>
      )}
      {item.state === 'cleared' && item.clearedAt && (
        <p>Cleared by correction {easternTime(item.clearedAt)}</p>
      )}
      {item.state === 'retrospective' && (
        <p>From before your first limits, judged by the current ones. It needs no reason.</p>
      )}
      <Reason item={item} onSaved={onSaved} />
    </Card>
  );
}

function Reason({ item, onSaved }: Props) {
  const [typed, setTyped] = useState<string | null>(null);
  const { send, sending, error, setError } = useSubmit();
  const open = item.state === 'unexplained' || (item.state === 'explained' && typed !== null);
  const id = `break-reason-${item.id}`;

  function submit(event: FormEvent) {
    event.preventDefault();
    const reason = (typed ?? '').trim();
    if (!reason) return setError('Write why the rule was broken.');
    void send(async () => {
      await request(`/api/breaks/${item.id}/reason`, 'PUT', { reason });
      setTyped(null);
      onSaved?.();
    });
  }

  if (!open)
    return (
      item.reason && (
        <div className="space-y-1">
          <p className="whitespace-pre-wrap">Reason: {item.reason}</p>
          {item.explainedActual !== item.actual && (
            <p className="text-muted-foreground">
              This reason was written when the figure was{' '}
              {figure(item.explainedActual, item.unit, item.actual)}.
            </p>
          )}
          {item.state === 'explained' && (
            <Button
              data-testid="break-reword"
              aria-label={`Reword: ${ruleOf(item.rule).broken}, ${item.symbol}`}
              onClick={() => setTyped(item.reason)}
            >
              Reword
            </Button>
          )}
        </div>
      )
    );
  return (
    <form onSubmit={submit} className="space-y-2">
      <Label htmlFor={id}>Why?</Label>
      <textarea
        id={id}
        data-testid="break-reason"
        className="bg-card text-card-foreground border-input w-full rounded-md border px-2 py-1.5 text-sm focus-visible:outline-2 focus-visible:outline-offset-2"
        rows={2}
        maxLength={500}
        value={typed ?? ''}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(event) => setTyped(event.target.value)}
      />
      {error && (
        <p role="alert" id={`${id}-error`} data-testid="break-error" className="text-destructive">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <Button
          type="submit"
          data-testid="break-save"
          aria-label={`Save reason: ${ruleOf(item.rule).broken}, ${item.symbol}`}
          disabled={sending}
        >
          Save reason
        </Button>
        {item.state === 'explained' && (
          <Button
            variant="secondary"
            data-testid="break-keep"
            type="button"
            onClick={() => setTyped(null)}
          >
            Keep as it was
          </Button>
        )}
      </div>
    </form>
  );
}
