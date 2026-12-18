/** The stock split helper (SYNC-P1-003; D10db-4): preview the adjustments, then confirm them.
 * Executions never change; each gets an adjustment the trader can still correct. */
import { type FormEvent, useState } from 'react';
import { ApiError, request } from '@/api';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { easternTime } from '@/easternTime';
import { useSubmit } from '@/trades/useSubmit';

type Values = {
  broker: string;
  account: string;
  symbol: string;
  day: string;
  newShares: string;
  oldShares: string;
};

type Pair = { before: string; after: string };
export type SplitFound = {
  reason: string;
  fills: { fillId: string; quantity: Pair; price: Pair }[];
  refused: { fillId: string; why: string }[];
  stops: {
    id: string;
    trancheId: string;
    kind: string;
    price: string;
    effectiveAt: string;
    /** typed after the split day: it may already be in the new prices */
    typedAfter: boolean;
  }[];
};

const FIELDS: { name: keyof Values; label: string; type?: string; problem: string }[] = [
  { name: 'symbol', label: 'Ticker', problem: 'Up to 20 letters, digits or dots.' },
  { name: 'broker', label: 'Broker', problem: 'Lower-case letters and digits.' },
  { name: 'account', label: 'Account', problem: 'Letters and digits, up to 32.' },
  { name: 'day', label: 'Split day', type: 'date', problem: 'A day from 2000 to today.' },
  {
    name: 'newShares',
    label: 'New shares',
    type: 'number',
    problem: 'A whole number from 1 to 1000.',
  },
  {
    name: 'oldShares',
    label: 'For old shares',
    type: 'number',
    problem: 'A whole number from 1 to 1000.',
  },
];

const EMPTY: Values = {
  broker: 'ibkr',
  account: '',
  symbol: '',
  day: '',
  newShares: '',
  oldShares: '',
};

function bodyOf(values: Values) {
  return {
    broker: values.broker.trim(),
    account: values.account.trim(),
    symbol: values.symbol.trim().toUpperCase(),
    day: values.day,
    newShares: Number(values.newShares),
    oldShares: Number(values.oldShares),
  };
}

function byField(problem: unknown) {
  const found: Partial<Record<keyof Values, string>> = {};
  if (problem instanceof ApiError && Array.isArray(problem.detail)) {
    for (const item of problem.detail as { loc?: unknown[] }[]) {
      const field = FIELDS.find((f) => f.name === item.loc?.[1]);
      if (field) found[field.name] = field.problem;
    }
  }
  return found;
}

function effectOf(found: SplitFound) {
  const count = found.fills.length;
  if (!count && found.refused.length)
    return 'Nothing can be adjusted here: the trades below need correcting by hand.';
  if (!count) return 'No execution of this ticker and account was held across the split day.';
  const executions = count === 1 ? '1 execution gets' : `${count} executions get`;
  return (
    `${found.reason}: ${executions} an adjustment you can correct later. ` +
    'Executions themselves do not change. Stops are not changed: move or correct them.'
  );
}

export function SplitDialog({
  open,
  onClose,
  onSubmit,
}: {
  open: boolean;
  onClose: () => void;
  /** after the adjustments were made */
  onSubmit: () => void;
}) {
  const [values, setValues] = useState<Values>(EMPTY);
  const [found, setFound] = useState<SplitFound | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<keyof Values, string>>>({});
  const { send, sending, error, setError } = useSubmit();

  const change = (name: keyof Values, value: string) => {
    setValues((now) => ({ ...now, [name]: value }));
    setFound(null); // a preview stands only for the values it was made with
    setError(null);
  };

  const ask = (path: string, done: (answer: SplitFound) => void, fillIds?: string[]) =>
    send(async () => {
      setFieldErrors({});
      try {
        const body = fillIds ? { ...bodyOf(values), fillIds } : bodyOf(values);
        done(await request<SplitFound>(path, 'POST', body));
      } catch (problem) {
        setFieldErrors(byField(problem));
        // the executions changed since the preview: that preview no longer stands
        if (problem instanceof ApiError && problem.status === 409) setFound(null);
        throw problem;
      }
    });

  function confirm(event: FormEvent) {
    event.preventDefault();
    if (!found?.fills.length) return;
    // exactly what the preview listed; the server refuses if that has changed since
    const listed = found.fills.map((f) => f.fillId);
    void ask(
      '/api/splits',
      () => {
        onSubmit();
        onClose();
      },
      listed,
    );
  }

  return (
    <Dialog
      open={open}
      onClose={() => !sending && onClose()}
      title="Stock split"
      testId="split-modal"
    >
      <form onSubmit={confirm} noValidate className="space-y-3 text-sm">
        <p>
          When IBKR shows other shares than the journal after a split, enter it here. For a reverse
          split of 1 for 10, enter 1 new share for 10 old.
        </p>
        <div className="grid grid-cols-2 gap-2">
          {FIELDS.map((field) => (
            <div key={field.name}>
              <label className="block">
                {field.label}
                <Input
                  type={field.type ?? 'text'}
                  value={values[field.name]}
                  disabled={sending}
                  min={field.type === 'number' ? 1 : undefined}
                  step={field.type === 'number' ? 1 : undefined}
                  aria-invalid={Boolean(fieldErrors[field.name])}
                  aria-describedby={
                    fieldErrors[field.name] ? `split-error-${field.name}` : undefined
                  }
                  onChange={(event) => change(field.name, event.target.value)}
                />
              </label>
              {fieldErrors[field.name] && (
                <span
                  id={`split-error-${field.name}`}
                  data-testid={`split-error-${field.name}`}
                  className="text-destructive"
                >
                  {fieldErrors[field.name]}
                </span>
              )}
            </div>
          ))}
        </div>
        <Button
          type="button"
          data-testid="split-preview"
          disabled={sending}
          onClick={() => void ask('/api/splits/preview', setFound)}
        >
          Preview
        </Button>
        <p data-testid="split-effect" aria-live="polite">
          {found && effectOf(found)}
        </p>
        {found && (
          <div className="space-y-2">
            {found.fills.length > 0 && (
              <table className="w-full text-left">
                <caption className="sr-only">Executions to adjust</caption>
                <thead>
                  <tr>
                    <th scope="col">Shares</th>
                    <th scope="col">Price</th>
                  </tr>
                </thead>
                <tbody>
                  {found.fills.map((f) => (
                    <tr key={f.fillId} data-testid="split-row" data-id={f.fillId}>
                      <td>{`${f.quantity.before} → ${f.quantity.after}`}</td>
                      <td>{`${f.price.before} → ${f.price.after}`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {found.refused.length > 0 && (
              <ul className="list-disc pl-5" data-testid="split-refused">
                {[...new Set(found.refused.map((r) => r.why))].map((why) => {
                  const count = found.refused.filter((r) => r.why === why).length;
                  return (
                    <li
                      key={why}
                    >{`${count === 1 ? '1 execution' : `${count} executions`} not adjusted. ${why}`}</li>
                  );
                })}
              </ul>
            )}
            {found.stops.length > 0 && (
              <>
                <p>Stops in the old prices, to move or correct:</p>
                <ul className="list-disc pl-5">
                  {found.stops.map((s) => (
                    <li key={s.id} data-testid="split-stop">
                      {`${s.kind === 'move' ? 'Moved to' : 'Stop'} ${s.price}, ${easternTime(s.effectiveAt)}`}
                      {s.typedAfter &&
                        ' (typed after the split day: it may be in new prices already)'}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}
        {error && (
          <p role="alert" data-testid="split-error" className="text-destructive">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button
            variant="secondary"
            type="button"
            data-testid="split-cancel"
            disabled={sending}
            onClick={onClose}
          >
            Cancel
          </Button>
          <Button type="submit" data-testid="split-save" disabled={sending || !found?.fills.length}>
            Make the adjustments
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
