import { type FormEvent, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { toInstant } from '@/easternTime';
import { isPrice } from './price';
import { useSubmit } from './useSubmit';

export interface StopValues {
  price: string;
  at?: string;
}

export function StopDialog({
  open,
  title,
  onClose,
  onSubmit,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  onSubmit: (values: StopValues) => Promise<void>;
}) {
  const [price, setPrice] = useState('');
  const [time, setTime] = useState('');
  const timeBox = useRef<HTMLInputElement>(null);
  const { send, sending, error, setError } = useSubmit();

  function submit(event: FormEvent) {
    event.preventDefault();
    // a half-typed date and time has an empty value; that must not mean "now"
    if (timeBox.current?.validity.badInput)
      return setError('Finish the time, or clear it to mean now.');
    const at = time ? toInstant(time) : null;
    if (!isPrice(price.trim())) return setError('Enter the stop price, such as 45.50.');
    if (time && !at) return setError('That time cannot be read.');
    void send(async () => {
      await onSubmit({ price: price.trim(), ...(at ? { at } : {}) });
      onClose();
    });
  }

  return (
    <Dialog open={open} onClose={() => !sending && onClose()} title={title} testId="stop-modal">
      <form onSubmit={submit} noValidate className="space-y-4">
        <div>
          <Label htmlFor="stop-price">Stop price</Label>
          <Input
            id="stop-price"
            data-testid="stop-price"
            inputMode="decimal"
            autoFocus
            value={price}
            onChange={(event) => setPrice(event.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="stop-time">Time, US Eastern (empty means now)</Label>
          <Input
            id="stop-time"
            data-testid="stop-time"
            type="datetime-local"
            ref={timeBox}
            value={time}
            onChange={(event) => setTime(event.target.value)}
          />
        </div>
        {error && (
          <p role="alert" data-testid="stop-error" className="text-destructive text-sm">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button
            variant="secondary"
            type="button"
            data-testid="stop-cancel"
            onClick={onClose}
            disabled={sending}
          >
            Cancel
          </Button>
          <Button type="submit" data-testid="stop-save" disabled={sending}>
            Save stop
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
