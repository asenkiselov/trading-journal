import { type FormEvent, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select } from '@/components/ui/select';
import { WATCH_STATUSES, type WatchValues } from './types';

export function WatchModal({
  open,
  onClose,
  onSubmit,
  start,
  sending,
  error,
}: {
  open: boolean;
  onClose: () => void;
  onSubmit: (values: WatchValues) => void;
  start: WatchValues;
  sending: boolean;
  error: string | null;
}) {
  const [values, setValues] = useState(start);
  const field = (name: keyof WatchValues) => ({
    id: `watch-${name}`,
    'data-testid': `watch-${name}`,
    value: values[name],
    onChange: (event: { target: { value: string } }) =>
      setValues({ ...values, [name]: event.target.value }),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(values);
  }

  return (
    <Dialog open={open} title="Add to the watchlist" testId="watch-modal" onClose={onClose}>
      <form className="space-y-3 text-sm" onSubmit={submit}>
        <div>
          <Label htmlFor="watch-symbol">Ticker</Label>
          <Input required maxLength={40} autoCapitalize="characters" {...field('symbol')} />
        </div>
        <div>
          <Label htmlFor="watch-direction">Direction</Label>
          <Select {...field('direction')}>
            <option value="long">long</option>
            <option value="short">short</option>
          </Select>
        </div>
        <div>
          <Label htmlFor="watch-status">Status</Label>
          <Select {...field('status')}>
            {WATCH_STATUSES.map((status) => (
              <option key={status} value={status}>
                {status}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="watch-pivot">Pivot</Label>
          <Input inputMode="decimal" {...field('pivot')} />
        </div>
        <div>
          <Label htmlFor="watch-alertPrice">Alert price</Label>
          <Input inputMode="decimal" {...field('alertPrice')} />
        </div>
        <div>
          <Label htmlFor="watch-entryDate">Date</Label>
          <Input type="date" required {...field('entryDate')} />
        </div>
        <div>
          <Label htmlFor="watch-note">Note</Label>
          <Input maxLength={10000} {...field('note')} />
        </div>
        {error && (
          <p role="alert" data-testid="watchlist-error" className="text-destructive">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" type="button" data-testid="watch-cancel" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" data-testid="watch-save" disabled={sending}>
            Save
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
