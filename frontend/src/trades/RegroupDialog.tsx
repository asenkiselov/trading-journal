/** Merge entries of a trade, or split an entry's fills into a new add (TRD-P1-001, D10da-2/3).
 * Only the grouping changes; the server works out every figure again. */
import { type FormEvent, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { addDecimals, trancheName } from '@/format';
import type { FillView, TradeDetail, Tranche } from '@/types';
import { useSubmit } from './useSubmit';

export type Regroup =
  { kind: 'merge'; trancheIds: string[] } | { kind: 'split'; trancheId: string; fillIds: string[] };

const names = (items: string[]) =>
  items.length <= 2
    ? items.join(' and ')
    : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;

export function RegroupDialog({
  open,
  trade,
  tranche,
  onClose,
  onSubmit,
}: {
  open: boolean;
  trade: TradeDetail;
  /** the entry to split; none to merge */
  tranche: Tranche | null;
  onClose: () => void;
  onSubmit: (values: Regroup) => Promise<void>;
}) {
  const [picked, setPicked] = useState<string[]>([]);
  const { send, sending, error, setError } = useSubmit();
  const entries = trade.tranches
    .map((t, index) => ({ t, name: trancheName(index) }))
    .filter(({ t }) => t.id);
  // each fill with the shares it put into this entry, which for a fill that also closed the
  // trade before is only a part of it
  const fills: (FillView & { here: string })[] = tranche
    ? tranche.entries.flatMap(({ fillId, quantity }) => {
        const found = trade.fills.find((f) => f.id === fillId);
        return found ? [{ ...found, here: quantity }] : [];
      })
    : [];
  const toggle = (id: string) =>
    setPicked((now) => (now.includes(id) ? now.filter((i) => i !== id) : [...now, id]));

  let effect = '';
  if (!tranche && picked.length >= 2) {
    const chosen = entries.filter(({ t }) => picked.includes(t.id!));
    const shares = addDecimals(chosen.map(({ t }) => t.quantity));
    effect = `${names(chosen.map(({ name }) => name))} become one entry of ${shares} shares.`;
  }
  if (tranche && picked.length > 0 && picked.length < fills.length) {
    const moving = addDecimals(fills.filter((f) => picked.includes(f.id)).map((f) => f.here));
    const staying = addDecimals(fills.filter((f) => !picked.includes(f.id)).map((f) => f.here));
    const name = trancheName(trade.tranches.indexOf(tranche));
    effect = `${moving} shares become a new add without a stop; ${staying} shares stay in ${name}.`;
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!effect)
      return setError(tranche ? 'Pick some, not all, of its fills.' : 'Pick two or more entries.');
    void send(async () => {
      await onSubmit(
        tranche
          ? { kind: 'split', trancheId: tranche.id!, fillIds: picked }
          : {
              kind: 'merge',
              trancheIds: entries.map(({ t }) => t.id!).filter((id) => picked.includes(id)),
            },
      );
      onClose();
    });
  }

  const title = tranche ? `Split ${trancheName(trade.tranches.indexOf(tranche))}` : 'Merge entries';
  return (
    <Dialog open={open} onClose={() => !sending && onClose()} title={title} testId="regroup-modal">
      <form onSubmit={submit} noValidate className="space-y-3">
        <fieldset className="space-y-1">
          <legend className="mb-1 text-sm">
            {tranche ? 'Fills to move to a new add' : 'Entries to merge into one'}
          </legend>
          {tranche
            ? fills.map((f) => (
                <label key={f.id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={picked.includes(f.id)}
                    onChange={() => toggle(f.id)}
                  />
                  {f.here === f.quantity
                    ? `${f.quantity} shares at ${f.price} on ${f.executedAt.slice(0, 10)}`
                    : `${f.here} of ${f.quantity} shares at ${f.price} on ${f.executedAt.slice(0, 10)}`}
                </label>
              ))
            : entries.map(({ t, name }) => (
                <label key={t.id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={picked.includes(t.id!)}
                    onChange={() => toggle(t.id!)}
                  />
                  {`${name}: ${t.quantity} shares at ${t.avgEntry}`}
                </label>
              ))}
        </fieldset>
        <p data-testid="regroup-effect" className="text-sm" aria-live="polite">
          {effect && `${effect} Fills do not change.`}
        </p>
        {error && (
          <p role="alert" data-testid="regroup-error" className="text-destructive text-sm">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button
            variant="secondary"
            type="button"
            data-testid="regroup-cancel"
            disabled={sending}
            onClick={onClose}
          >
            Cancel
          </Button>
          <Button type="submit" data-testid="regroup-save" disabled={sending}>
            {tranche ? 'Split' : 'Merge'}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
