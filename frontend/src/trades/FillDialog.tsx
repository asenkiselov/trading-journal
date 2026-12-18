import { type FormEvent, useRef, useState } from 'react';
import { ApiError, request } from '@/api';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select } from '@/components/ui/select';
import { toInstant } from '@/easternTime';
import type { TradeSummary } from '@/types';
import { useLoad } from '@/useLoad';
import { isAmount, isPrice } from './price';
import { useSubmit } from './useSubmit';

export interface Position {
  broker: string;
  account: string;
  symbol: string;
}

interface Question {
  code: 'duplicate' | 'split';
  message: string;
  parts?: { direction: 'long' | 'short'; quantity: string }[];
}

interface Added {
  id: string;
  tradeId: string | null;
}

const EMPTY = {
  side: 'buy',
  quantity: '',
  price: '',
  commission: '0',
  time: '',
  type: 'STK',
  order: '',
};

const OTHER = 'other';

const asQuestion = (problem: unknown) => {
  const detail = problem instanceof ApiError ? (problem.detail as Question | undefined) : undefined;
  return detail?.code === 'duplicate' || detail?.code === 'split' ? detail : null;
};

/** One execution typed by hand (TRD-P0-012). */
export function FillDialog({
  open,
  preset,
  onClose,
  onSubmit,
}: {
  open: boolean;
  /** the position of the trade it is opened from */
  preset?: Position;
  onClose: () => void;
  onSubmit: (added: Added) => void | Promise<void>;
}) {
  const known = useLoad<{ items: TradeSummary[] }>('/api/trades');
  // an account whose only trade was voided must still be offered
  const voided = useLoad<{ items: TradeSummary[] }>('/api/trades?status=voided');
  const names = (items?: TradeSummary[]) => items?.map((t) => `${t.broker} ${t.account}`) ?? [];
  const inUse = [...new Set(names(known.data?.items))].sort();
  // offered, but never chosen for the user: it may be a mistyped one
  const onlyVoided = [...new Set(names(voided.data?.items))].filter((a) => !inUse.includes(a));
  const accounts = [...inUse, ...onlyVoided.sort()];
  // the choice must not change under the user's hands when the second list arrives
  const loaded = !!known.data && !!(voided.data ?? voided.error);
  const [fields, setFields] = useState({ ...EMPTY, symbol: preset?.symbol ?? '' });
  const [chosen, setChosen] = useState(preset ? `${preset.broker} ${preset.account}` : '');
  const [typedAccount, setTypedAccount] = useState('');
  const [question, setQuestion] = useState<Question | null>(null);
  const confirmed = useRef({ confirmDuplicate: false, confirmSplit: false });
  const timeBox = useRef<HTMLInputElement>(null);
  const { send, sending, error, setError } = useSubmit();

  const account = chosen || inUse[0] || OTHER;

  /** Any change withdraws earlier answers: they were about other values. */
  function changed() {
    confirmed.current = { confirmDuplicate: false, confirmSplit: false };
    setQuestion(null);
  }
  const set = (name: keyof typeof fields) => (event: { target: { value: string } }) => {
    changed();
    setFields({ ...fields, [name]: event.target.value });
  };

  function body() {
    const symbol = fields.symbol.trim().toUpperCase();
    const [broker, name] = account === OTHER ? ['ibkr', typedAccount.trim()] : account.split(' ');
    const commission = fields.commission.trim() || '0';
    const order = fields.order.trim();
    if (!/^[A-Z0-9. ]{1,20}$/.test(symbol)) return 'Enter the ticker.';
    if (!/^[A-Za-z0-9_-]{1,32}$/.test(name)) return 'Enter the account number.';
    if (!isPrice(fields.quantity.trim())) return 'Enter the number of shares, such as 100.';
    if (!isPrice(fields.price.trim())) return 'Enter the price, such as 45.50.';
    if (!isAmount(commission)) return 'Enter the commission as a number, or 0.';
    if (timeBox.current?.validity.badInput || !fields.time) return 'Enter the date and time.';
    const executedAt = toInstant(fields.time);
    if (!executedAt) return 'That time cannot be read.';
    if (Date.parse(executedAt) > Date.now() + 86_400_000) return 'That time is in the future.';
    if (order && !/^[A-Za-z0-9._:-]{1,80}$/.test(order))
      return 'The order number may hold letters, numbers and . _ : - only.';
    return {
      broker,
      account: name,
      symbol,
      side: fields.side,
      instrumentType: fields.type,
      quantity: fields.quantity.trim(),
      price: fields.price.trim(),
      commission,
      executedAt,
      ...(order ? { orderRef: order } : {}),
    };
  }

  function save() {
    const values = body();
    if (typeof values === 'string') return setError(values);
    void send(async () => {
      let added: Added;
      const yes = confirmed.current;
      try {
        added = await request<Added>('/api/fills', 'POST', {
          ...values,
          ...(yes.confirmDuplicate ? { confirmDuplicate: true } : {}),
          ...(yes.confirmSplit ? { confirmSplit: true } : {}),
        });
      } catch (problem) {
        const asked = asQuestion(problem);
        if (!asked) {
          // the server may have saved it, so a retry must be checked from the start
          changed();
          throw problem;
        }
        return setQuestion(asked);
      }
      await onSubmit(added);
      onClose();
    });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!question) save();
  }

  function confirm() {
    confirmed.current[question!.code === 'duplicate' ? 'confirmDuplicate' : 'confirmSplit'] = true;
    setQuestion(null);
    save();
  }

  const text = (name: 'symbol' | 'quantity' | 'price' | 'commission' | 'order', label: string) => (
    <div>
      <Label htmlFor={`fill-${name}`}>{label}</Label>
      <Input
        id={`fill-${name}`}
        data-testid={`fill-${name}`}
        inputMode={name === 'symbol' || name === 'order' ? undefined : 'decimal'}
        autoCapitalize={name === 'symbol' ? 'characters' : undefined}
        value={fields[name]}
        onChange={set(name)}
      />
    </div>
  );

  return (
    <Dialog
      open={open}
      onClose={() => !sending && onClose()}
      title="Add an execution"
      testId="fill-modal"
    >
      <form onSubmit={submit} noValidate className="space-y-3">
        {/* what is on its way cannot be edited under the server's feet */}
        <fieldset disabled={sending} className="space-y-3">
          {(known.error ?? voided.error) && (
            <p role="alert" data-testid="fill-accounts-error" className="text-destructive text-sm">
              Your accounts could not be loaded. {known.error ?? voided.error}
            </p>
          )}
          {loaded && accounts.length > 0 && (
            <div>
              <Label htmlFor="fill-account">Account</Label>
              <Select
                id="fill-account"
                data-testid="fill-account"
                value={account}
                onChange={(event) => {
                  changed();
                  setChosen(event.target.value);
                }}
              >
                {accounts.map((a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ))}
                <option value={OTHER}>Another account…</option>
              </Select>
            </div>
          )}
          {loaded && account === OTHER && (
            <div>
              <Label htmlFor="fill-account-new">IBKR account number</Label>
              <Input
                id="fill-account-new"
                data-testid={accounts.length ? 'fill-account-new' : 'fill-account'}
                value={typedAccount}
                onChange={(event) => {
                  changed();
                  setTypedAccount(event.target.value);
                }}
              />
            </div>
          )}
          <div className="grid grid-cols-2 gap-3">
            {text('symbol', 'Ticker')}
            <div>
              <Label htmlFor="fill-side">Side</Label>
              <Select
                id="fill-side"
                data-testid="fill-side"
                value={fields.side}
                onChange={set('side')}
              >
                <option value="buy">Buy</option>
                <option value="sell">Sell</option>
              </Select>
            </div>
            {text('quantity', 'Shares')}
            {text('price', 'Price')}
            {text('commission', 'Commission')}
            <div>
              <Label htmlFor="fill-type">Type</Label>
              <Select
                id="fill-type"
                data-testid="fill-type"
                value={fields.type}
                onChange={set('type')}
              >
                <option value="STK">Stock</option>
                <option value="ETF">ETF</option>
              </Select>
            </div>
          </div>
          <div>
            <Label htmlFor="fill-time">Date and time, US Eastern</Label>
            <Input
              id="fill-time"
              data-testid="fill-time"
              type="datetime-local"
              ref={timeBox}
              value={fields.time}
              onChange={set('time')}
            />
          </div>
          {text('order', 'Order number (optional)')}
          <p className="text-muted-foreground text-xs">
            Executions with the same order number make one entry or add.
          </p>
          {error && (
            <p role="alert" data-testid="fill-error" className="text-destructive text-sm">
              {error}
            </p>
          )}
          {question && (
            <div
              role="alert"
              data-testid="fill-question"
              className="border-open rounded-md border p-3"
            >
              <p className="text-sm">{question.message}</p>
              {question.parts && (
                <ul className="list-disc pl-5 text-sm">
                  {question.parts.map((part, index) => (
                    <li key={index}>
                      {part.quantity} shares {index === 0 ? 'close the' : 'open a'} {part.direction}
                    </li>
                  ))}
                </ul>
              )}
              <Button
                type="button"
                data-testid="fill-confirm"
                className="mt-2"
                disabled={sending}
                onClick={confirm}
              >
                Yes, save it
              </Button>
            </div>
          )}
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              type="button"
              data-testid="fill-cancel"
              disabled={sending}
              onClick={onClose}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              data-testid="fill-save"
              disabled={sending || !loaded || question !== null}
            >
              Save
            </Button>
          </div>
        </fieldset>
      </form>
    </Dialog>
  );
}
