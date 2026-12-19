import type { ReactNode } from 'react';
import { Amount } from '@/Amount';
import { Card } from '@/components/ui/card';
import { percent } from '@/format';
import { money } from '@/money';
import type { Account } from './types';

const NONE = 'not available';

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b py-1.5 last:border-b-0">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right tabular-nums">{children}</dd>
    </div>
  );
}

export function Figures({ found }: { found: Account }) {
  return (
    <Card data-testid="account-figures" className="space-y-2 p-4 text-sm">
      <h3 className="text-base font-semibold">
        {found.account}, as of {found.asOf}
      </h3>
      <dl>
        <Row label="Account value (IBKR)">
          {found.value === null ? (
            NONE
          ) : (
            <>
              {money(found.value)} USD
              {found.valueEur !== null && (
                <span className="text-muted-foreground block text-xs">
                  {money(found.valueEur)} EUR
                </span>
              )}
            </>
          )}
        </Row>
        <Row label="Realized balance">{money(found.realized)} USD</Row>
        <Row label="Return, deposits left out">
          {found.return === null ? (
            NONE
          ) : (
            <Amount value={found.return} text={percent(found.return)} />
          )}
          {found.approximate && ' (approximate)'}
        </Row>
        <Row label="Result in dollars">
          {found.result === null ? NONE : <Amount value={found.result} />}
        </Row>
        <Row label="Money put in, less taken out">{money(found.netPutIn)} USD</Row>
        <Row label="Starting capital">
          {found.initialCapital
            ? `${money(found.initialCapital.amount)} USD on ${found.initialCapital.date}`
            : NONE}
        </Row>
      </dl>
    </Card>
  );
}
