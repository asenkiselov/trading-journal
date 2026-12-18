import { type FormEvent, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useSubmit } from './useSubmit';

/** Voiding needs a reason, and there is no way back. */
export function VoidDialog({
  open,
  title,
  warning,
  onClose,
  onSubmit,
}: {
  open: boolean;
  title: string;
  warning: string;
  onClose: () => void;
  onSubmit: (values: { reason: string }) => Promise<void>;
}) {
  const [reason, setReason] = useState('');
  const { send, sending, error, setError } = useSubmit();

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!reason.trim()) return setError('Give a reason.');
    void send(async () => {
      await onSubmit({ reason: reason.trim() });
      onClose();
    });
  }

  return (
    <Dialog open={open} onClose={() => !sending && onClose()} title={title} testId="void-modal">
      <p className="mb-3 text-sm">{warning} This cannot be undone.</p>
      <form onSubmit={submit} noValidate className="space-y-3">
        <div>
          <Label htmlFor="void-reason">Reason</Label>
          <Input
            id="void-reason"
            data-testid="void-reason"
            autoFocus
            maxLength={500}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </div>
        {error && (
          <p role="alert" data-testid="void-error" className="text-destructive text-sm">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button
            variant="secondary"
            type="button"
            data-testid="void-cancel"
            disabled={sending}
            onClick={onClose}
          >
            Cancel
          </Button>
          <Button type="submit" data-testid="void-save" disabled={sending}>
            Void
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
