import { Amount } from '@/Amount';
import { Card } from '@/components/ui/card';
import { percent } from '@/format';
import { money } from '@/money';
import type { Account } from './types';

const or = (value: string | null, shown: (v: string) => string = money) =>
  value === null ? 'not available' : shown(value);

export function Figures({ found }: { found: Account }) {
  return (
    <Card data-testid="account-figures" className="space-y-2 p-4 text-sm">
      <h3 className="text-base font-semibold">
        {found.account} · as of {found.asOf}
      </h3>
      <dl className="grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-[auto_1fr]">
        <dt className="text-muted-foreground">Account value (IBKR)</dt>
        <dd className="tabular-nums">
          {or(found.value)} USD{found.valueEur !== null && ` · ${money(found.valueEur)} EUR`}
        </dd>
        <dt className="text-muted-foreground">Realized balance</dt>
        <dd className="tabular-nums">{money(found.realized)} USD</dd>
        <dt className="text-muted-foreground">Return, deposits left out</dt>
        <dd className="tabular-nums">
          {found.return === null ? (
            'not available'
          ) : (
            <Amount value={found.return} text={percent(found.return)} />
          )}
          {found.approximate && ' (approximate)'}
        </dd>
        <dt className="text-muted-foreground">Result in dollars</dt>
        <dd className="tabular-nums">
          {found.result === null ? 'not available' : <Amount value={found.result} />}
        </dd>
        <dt className="text-muted-foreground">Money put in, less taken out</dt>
        <dd className="tabular-nums">{money(found.netPutIn)} USD</dd>
        <dt className="text-muted-foreground">Starting capital</dt>
        <dd className="tabular-nums">
          {found.initialCapital
            ? `${money(found.initialCapital.amount)} USD on ${found.initialCapital.date}`
            : 'not available'}
        </dd>
      </dl>
    </Card>
  );
}
