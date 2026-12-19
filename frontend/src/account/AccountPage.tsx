import { useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { wallClock } from '@/easternTime';
import { money } from '@/money';
import { useSubmit } from '@/trades/useSubmit';
import { useLoad } from '@/useLoad';
import { CashList } from './CashList';
import { CashModal } from './CashModal';
import { Difference } from './Difference';
import { Figures } from './Figures';
import { PeriodReturn } from './PeriodReturn';
import type { AccountState, CashItem, CashValues } from './types';

export function AccountPage() {
  const { data, error: loadError, set } = useLoad<AccountState>('/api/account');
  const { send, sending, error, setError } = useSubmit();
  // null: closed; "new": adding; otherwise the item being changed
  const [open, setOpen] = useState<CashItem | 'new' | null>(null);

  const change = (path: string, method: string, body?: unknown) =>
    send(async () => {
      set(await request<AccountState>(path, method, body));
      setOpen(null);
    });

  const first = data?.accounts[0];
  const start: CashValues =
    open && open !== 'new'
      ? {
          broker: open.broker,
          account: open.account,
          kind: open.kind,
          day: open.day,
          amount: open.amount,
          currency: open.currency,
          note: open.note,
        }
      : {
          broker: first?.broker ?? 'ibkr',
          account: first?.account ?? '',
          kind: 'deposit',
          day: wallClock(new Date()).slice(0, 10),
          amount: '',
          currency: 'USD',
          note: '',
        };

  return (
    <section aria-labelledby="account-heading" className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2 id="account-heading" className="text-2xl font-semibold tracking-tight">
          Account
        </h2>
        <Button
          data-testid="account-add"
          disabled={!data}
          onClick={() => {
            setError(null);
            setOpen('new');
          }}
        >
          Add a cash item
        </Button>
      </div>
      {loadError && (
        <p role="alert" data-testid="account-load-error" className="text-destructive">
          {loadError}
        </p>
      )}
      {!open && error && (
        <p role="alert" data-testid="account-change-error" className="text-destructive">
          {error}
        </p>
      )}
      {!data && !loadError && <p data-testid="account-loading">Loading…</p>}
      {data && data.accounts.length === 0 && (
        <p data-testid="account-empty">
          Nothing here yet. It fills with the first sync, or with an item you add.
        </p>
      )}
      {data?.accounts.map((found) => (
        <div
          key={`${found.broker}/${found.account}`}
          data-testid="account-row"
          data-id={`${found.broker}/${found.account}`}
          className="grid gap-3 lg:grid-cols-2"
        >
          <Figures found={found} />
          <Difference found={found} />
          <PeriodReturn broker={found.broker} account={found.account} today={found.asOf} />
        </div>
      ))}
      {data?.questions.map((question) => (
        <Card
          key={question.manualId}
          data-testid="account-question"
          className="flex flex-wrap items-center gap-2 p-4 text-sm"
        >
          <p>
            The {question.item.kind} of {money(question.item.amount)} {question.item.currency} on{' '}
            {question.item.day} that you typed also came from IBKR. Is it the same money?
          </p>
          {([true, false] as const).map((same) => (
            <Button
              key={String(same)}
              variant="secondary"
              data-testid={same ? 'account-match-same' : 'account-match-different'}
              disabled={sending}
              onClick={() =>
                void change(`/api/account/cash/${question.manualId}/match`, 'POST', {
                  reference: question.reference,
                  same,
                })
              }
            >
              {same ? 'Same: count once' : 'Different: count both'}
            </Button>
          ))}
        </Card>
      ))}
      {data && data.items.length > 0 && (
        <CashList
          items={data.items}
          sending={sending}
          onEdit={(item) => {
            setError(null);
            setOpen(item);
          }}
          onVoid={(item) => void change(`/api/account/cash/${item.id}/void`, 'POST')}
        />
      )}
      {open && (
        <CashModal
          open
          key={open === 'new' ? 'new' : open.id}
          start={start}
          editing={open !== 'new'}
          sending={sending}
          error={error}
          accounts={data?.accounts.map((a) => a.account) ?? []}
          onClose={() => !sending && setOpen(null)}
          onSubmit={(values) =>
            void (open === 'new'
              ? change('/api/account/cash', 'POST', values)
              : change(`/api/account/cash/${open.id}`, 'PUT', values))
          }
        />
      )}
    </section>
  );
}
