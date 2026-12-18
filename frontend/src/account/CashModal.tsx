import { type FormEvent, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select } from '@/components/ui/select';
import type { CashValues } from './types';

export const KINDS = ['deposit', 'withdrawal', 'dividend', 'tax', 'interest', 'fx', 'fee', 'other'];

const CURRENCIES = 'USD EUR GBP CHF CAD AUD JPY HKD SEK NOK DKK PLN BGN'.split(' ');

export function CashModal({
  open,
  onClose,
  onSubmit,
  start,
  editing,
  sending,
  error,
  accounts,
}: {
  open: boolean;
  onClose: () => void;
  onSubmit: (values: CashValues) => void;
  start: CashValues;
  editing: boolean;
  sending: boolean;
  error: string | null;
  /** offered as the account is typed, so that a slip does not make a new one */
  accounts: string[];
}) {
  const [values, setValues] = useState(start);
  const field = (name: keyof CashValues) => ({
    id: `cash-${name}`,
    'data-testid': `account-cash-${name}`,
    value: values[name],
    onChange: (event: { target: { value: string } }) =>
      setValues({ ...values, [name]: event.target.value }),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(values);
  }

  return (
    <Dialog
      open={open}
      title={editing ? 'Change a cash item' : 'Add a cash item'}
      testId="account-cash-modal"
      onClose={onClose}
    >
      <form className="space-y-3 text-sm" onSubmit={submit}>
        <div>
          <Label htmlFor="cash-kind">Type</Label>
          <Select {...field('kind')}>
            {KINDS.map((kind) => (
              <option key={kind} value={kind}>
                {kind}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="cash-day">Date</Label>
          <Input type="date" required {...field('day')} />
        </div>
        <div>
          <Label htmlFor="cash-amount">Amount (negative for a cost)</Label>
          <Input inputMode="decimal" required {...field('amount')} />
        </div>
        <div>
          <Label htmlFor="cash-currency">Currency</Label>
          <Select {...field('currency')}>
            {CURRENCIES.map((currency) => (
              <option key={currency} value={currency}>
                {currency}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="cash-account">Account</Label>
          <Input required list="cash-accounts" {...field('account')} />
          <datalist id="cash-accounts">
            {accounts.map((account) => (
              <option key={account} value={account} />
            ))}
          </datalist>
        </div>
        <div>
          <Label htmlFor="cash-note">Note</Label>
          <Input maxLength={500} {...field('note')} />
        </div>
        {error && (
          <p role="alert" data-testid="account-cash-error" className="text-destructive">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button
            variant="secondary"
            type="button"
            data-testid="account-cash-cancel"
            onClick={onClose}
          >
            Cancel
          </Button>
          <Button type="submit" data-testid="account-cash-save" disabled={sending}>
            Save
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
