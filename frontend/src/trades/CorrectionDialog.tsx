import { type FormEvent, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { isPrice } from './price';
import { useSubmit } from './useSubmit';

export interface CorrectionValues {
  price: string;
  reason: string;
}

export function CorrectionDialog({
  open,
  title,
  onClose,
  onSubmit,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  onSubmit: (values: CorrectionValues) => Promise<void>;
}) {
  const [price, setPrice] = useState('');
  const [reason, setReason] = useState('');
  const { send, sending, error, setError } = useSubmit();

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!isPrice(price.trim())) return setError('Enter the right stop price.');
    if (!reason.trim()) return setError('Give a reason for the correction.');
    void send(async () => {
      await onSubmit({ price: price.trim(), reason: reason.trim() });
      onClose();
    });
  }

  return (
    <Dialog
      open={open}
      onClose={() => !sending && onClose()}
      title={title}
      testId="correction-modal"
    >
      <p className="text-muted-foreground mb-4 text-sm">
        Use this only if the original stop was entered wrongly. To record that you moved your stop,
        use Move stop.
      </p>
      <form onSubmit={submit} noValidate className="space-y-4">
        <div>
          <Label htmlFor="correction-price">Right original stop</Label>
          <Input
            id="correction-price"
            data-testid="correction-price"
            inputMode="decimal"
            autoFocus
            value={price}
            onChange={(event) => setPrice(event.target.value)}
          />
        </div>
        <div>
          <Label htmlFor="correction-reason">Reason</Label>
          <Input
            id="correction-reason"
            data-testid="correction-reason"
            maxLength={500}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </div>
        {error && (
          <p role="alert" data-testid="correction-error" className="text-destructive text-sm">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button
            variant="secondary"
            type="button"
            data-testid="correction-cancel"
            onClick={onClose}
            disabled={sending}
          >
            Cancel
          </Button>
          <Button type="submit" data-testid="correction-save" disabled={sending}>
            Save correction
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
