import { type FormEvent, useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { easternTime } from '@/easternTime';
import { useSubmit } from '@/trades/useSubmit';
import { read, TIER_NAMES, TIERS, typedFrom } from './fields';
import { TierForm } from './TierForm';
import type { RulesState, SavedLimits, TierName } from './types';

/** Both tiers and the switch between them, saved together. */
export function LimitsForm({
  saved,
  onSaved,
}: {
  saved: SavedLimits | null;
  onSaved: (state: RulesState) => void;
}) {
  const [active, setActive] = useState<TierName | null>(saved?.active ?? null);
  const [typed, setTyped] = useState(() => typedFrom(saved));
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [done, setDone] = useState(false);
  const { send, sending, error, setError } = useSubmit();

  function submit(event: FormEvent) {
    event.preventDefault();
    setDone(false);
    setError(null);
    const { drawdown, normal, fieldErrors: wrong } = read(typed);
    setFieldErrors(wrong);
    if (Object.keys(wrong).length) return setError('Some limits cannot be used. See the boxes.');
    if (!active) return setError('Choose which tier is active.');
    void send(async () => {
      const body = { basedOn: saved?.id ?? null, active, drawdown, normal };
      const state = await request<RulesState>('/api/rules/limits', 'POST', body);
      onSaved(state);
      setTyped(typedFrom(state.limits));
      setDone(true);
    });
  }

  return (
    <form onSubmit={submit} className="space-y-3 text-sm">
      <p data-testid="limits-saved">
        {saved
          ? `${TIERS[saved.active]} tier is active. Saved ${easternTime(saved.savedAt)}.`
          : 'Limits are not set yet, so nothing is checked against them.'}
      </p>
      <p id="limits-from-now" data-testid="limits-from-now" className="text-muted-foreground">
        New limits and a change of tier count from the moment you save, not for earlier trades.
        Trades from before your very first save are judged by the current limits and marked so.
      </p>
      <fieldset className="flex flex-wrap gap-4">
        <legend className="text-muted-foreground mb-1 text-xs font-medium">Active tier</legend>
        {TIER_NAMES.map((tier) => (
          <label key={tier} className="flex items-center gap-2">
            <input
              type="radio"
              name="limits-active"
              data-testid={`limits-active-${tier}`}
              checked={active === tier}
              onChange={() => setActive(tier)}
            />
            {TIERS[tier]}
          </label>
        ))}
      </fieldset>
      <div className="grid gap-3 md:grid-cols-2">
        {TIER_NAMES.map((tier) => (
          <TierForm
            key={tier}
            tier={tier}
            values={typed[tier]}
            fieldErrors={fieldErrors}
            onChange={(field, value) => {
              setDone(false);
              setTyped((now) => ({ ...now, [tier]: { ...now[tier], [field]: value } }));
            }}
          />
        ))}
      </div>
      {error && (
        <p role="alert" data-testid="limits-error" className="text-destructive">
          {error}
        </p>
      )}
      {done && (
        <p role="status" data-testid="limits-done">
          Saved. These limits count from now on, not for earlier trades.
        </p>
      )}
      <Button
        type="submit"
        data-testid="limits-save"
        aria-describedby="limits-from-now"
        disabled={sending}
      >
        Save limits
      </Button>
    </form>
  );
}
