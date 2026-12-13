import type { FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Select } from '@/components/ui/select';
import type { Setup, TradeDetail } from '@/types';
import { useLoad } from '@/useLoad';
import { useDraft } from './useDraft';

const storedIn = (trade: TradeDetail) => ({
  setupId: trade.setup?.id ?? '',
  noPlan: trade.noPlan,
  notes: trade.notes,
});

/** What only the user knows. Only fields the user changed are sent. */
export function CompleteTrade({
  trade,
  stale,
  onSaved,
}: {
  trade: TradeDetail;
  stale?: boolean;
  onSaved: (trade: TradeDetail) => void;
}) {
  const loaded = useLoad<{ items: Setup[] }>('/api/setups');
  const setups = loaded.data?.items ?? [];
  const stored = storedIn(trade);
  const { now, dirty, typed, change, save, sending, error } = useDraft(
    trade,
    trade.id,
    storedIn,
    onSaved,
  );

  // a retired setup is offered only to the trade that already has it
  const choices = setups.filter((s) => !s.retired || s.id === stored.setupId);
  if (trade.setup && !choices.some((s) => s.id === trade.setup!.id))
    choices.push({ id: trade.setup.id, name: trade.setup.name, retired: false });
  const nameOf = (id: string) => setups.find((s) => s.id === id)?.name ?? 'another setup';

  function submit(event: FormEvent) {
    event.preventDefault();
    save();
  }

  return (
    <Card className="p-4">
      <form onSubmit={submit} className="space-y-4">
        {loaded.error && (
          <p role="alert" data-testid="complete-setups-error" className="text-destructive text-sm">
            The list of setups could not be loaded. {loaded.error}
          </p>
        )}
        <div>
          <Label htmlFor="complete-setup">Setup</Label>
          <Select
            id="complete-setup"
            data-testid="complete-setup"
            className="max-w-sm"
            value={now.setupId}
            onChange={(event) => typed({ setupId: event.target.value })}
          >
            <option value="">No setup</option>
            {choices.map((s) => (
              <option key={s.id} value={s.id}>
                {s.retired ? `${s.name} (retired)` : s.name}
              </option>
            ))}
          </Select>
          {trade.conflict?.setupId && (
            <div data-testid="complete-conflict-setup" className="mt-2 text-sm">
              <p>After a sync these disagree: {trade.conflict.setupId.map(nameOf).join(', ')}.</p>
              <Button
                type="button"
                data-testid="complete-keep-setup"
                disabled={sending || stale}
                onClick={() => change({ setupId: now.setupId || null })}
              >
                Keep the setup shown above
              </Button>
            </div>
          )}
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            data-testid="complete-noplan"
            checked={now.noPlan}
            onChange={(event) => typed({ noPlan: event.target.checked })}
          />
          No plan: I took this trade without one
        </label>
        <div>
          <Label htmlFor="complete-notes">Notes</Label>
          <textarea
            id="complete-notes"
            data-testid="complete-notes"
            rows={4}
            maxLength={10000}
            className="bg-card text-card-foreground border-input w-full rounded-md border px-3 py-2"
            value={now.notes}
            onChange={(event) => typed({ notes: event.target.value })}
          />
          {trade.conflict?.notes && (
            <div data-testid="complete-conflict-notes" className="mt-2 text-sm">
              <p>After a sync these notes disagree:</p>
              <ul className="list-disc pl-5">
                {trade.conflict.notes.map((note) => (
                  <li key={note} className="whitespace-pre-wrap">
                    {note}
                  </li>
                ))}
              </ul>
              <Button
                type="button"
                data-testid="complete-keep-notes"
                disabled={sending || stale}
                onClick={() => change({ notes: now.notes })}
              >
                Keep the notes in the box
              </Button>
            </div>
          )}
        </div>
        {error && (
          <p role="alert" data-testid="complete-error" className="text-destructive text-sm">
            {error}
          </p>
        )}
        <Button type="submit" data-testid="complete-save" disabled={sending || stale}>
          Save
        </Button>
        {dirty && (
          <span data-testid="complete-unsaved" className="text-muted-foreground ml-3 text-sm">
            Not saved yet
          </span>
        )}
      </form>
    </Card>
  );
}
