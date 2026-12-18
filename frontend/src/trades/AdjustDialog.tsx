import { type FormEvent, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { toInstant, wallClock } from '@/easternTime';
import type { FillView } from '@/types';
import { isAmount, isPrice } from './price';
import { useSubmit } from './useSubmit';

export interface Adjust {
  quantity?: string;
  price?: string;
  commission?: string;
  executedAt?: string;
  reason: string;
}

/** A correction shown beside what was received (TRD-P0-011). */
export function AdjustDialog({
  open,
  fill,
  onClose,
  onSubmit,
}: {
  open: boolean;
  fill: FillView;
  onClose: () => void;
  onSubmit: (values: Adjust) => Promise<void>;
}) {
  const [before] = useState(() => ({
    quantity: fill.quantity,
    price: fill.price,
    commission: fill.commission,
    time: wallClock(new Date(fill.executedAt)),
  }));
  const [fields, setFields] = useState({ ...before, reason: '' });
  const timeBox = useRef<HTMLInputElement>(null);
  const { send, sending, error, setError } = useSubmit();

  function values(): Adjust | string {
    const reason = fields.reason.trim();
    const found: Adjust = { reason };
    for (const name of ['quantity', 'price', 'commission'] as const) {
      const text = fields[name].trim();
      if (text === before[name]) continue;
      if (name === 'commission' ? !isAmount(text) : !isPrice(text))
        return `Enter the ${name === 'quantity' ? 'number of shares' : name} as a number.`;
      found[name] = text;
    }
    if (timeBox.current?.validity.badInput || !fields.time) return 'Finish the date and time.';
    if (fields.time !== before.time) {
      const at = toInstant(fields.time);
      if (!at) return 'That time cannot be read.';
      if (Date.parse(at) > Date.now() + 86_400_000) return 'That time is in the future.';
      found.executedAt = at;
    }
    if (Object.keys(found).length === 1) return 'Change at least one value.';
    return reason ? found : 'Give a reason for the correction.';
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const found = values();
    if (typeof found === 'string') return setError(found);
    void send(async () => {
      await onSubmit(found);
      onClose();
    });
  }

  const box = (name: 'quantity' | 'price' | 'commission', label: string) => (
    <div>
      <Label htmlFor={`adjust-${name}`}>{label}</Label>
      <Input
        id={`adjust-${name}`}
        data-testid={`adjust-${name}`}
        inputMode="decimal"
        value={fields[name]}
        onChange={(event) => setFields({ ...fields, [name]: event.target.value })}
      />
    </div>
  );

  return (
    <Dialog
      open={open}
      onClose={() => !sending && onClose()}
      title={`Correct ${fill.side === 'buy' ? 'buy' : 'sell'} execution`}
      testId="adjust-modal"
    >
      <p className="text-muted-foreground mb-3 text-sm">
        What was received stays visible beside your correction.
      </p>
      <form onSubmit={submit} noValidate className="space-y-3">
        <fieldset disabled={sending} className="space-y-3">
          {box('quantity', 'Shares')}
          {box('price', 'Price')}
          {box('commission', 'Commission')}
          <div>
            <Label htmlFor="adjust-time">Date and time, US Eastern</Label>
            <Input
              id="adjust-time"
              data-testid="adjust-time"
              type="datetime-local"
              ref={timeBox}
              value={fields.time}
              onChange={(event) => setFields({ ...fields, time: event.target.value })}
            />
          </div>
          <div>
            <Label htmlFor="adjust-reason">Reason</Label>
            <Input
              id="adjust-reason"
              data-testid="adjust-reason"
              maxLength={500}
              value={fields.reason}
              onChange={(event) => setFields({ ...fields, reason: event.target.value })}
            />
          </div>
          {error && (
            <p role="alert" data-testid="adjust-error" className="text-destructive text-sm">
              {error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              type="button"
              data-testid="adjust-cancel"
              disabled={sending}
              onClick={onClose}
            >
              Cancel
            </Button>
            <Button type="submit" data-testid="adjust-save" disabled={sending}>
              Save correction
            </Button>
          </div>
        </fieldset>
      </form>
    </Dialog>
  );
}
