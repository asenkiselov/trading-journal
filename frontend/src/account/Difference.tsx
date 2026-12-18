import { Card } from '@/components/ui/card';
import { money } from '@/money';
import { Explain } from './Explain';
import type { Account } from './types';

const PARTS = [
  ['realized', 'Realized balance'],
  ['unrealized', 'Open trades'],
  ['dividendAccrual', 'Dividends not yet paid'],
  ['interestAccrual', 'Interest not yet paid'],
  ['revaluation', 'Currency changes on cash'],
] as const;

export function Difference({ found }: { found: Account }) {
  const wrong = found.matches === false;
  return (
    <Card
      data-testid="account-difference"
      role={wrong ? 'alert' : undefined}
      className={`space-y-2 p-4 text-sm ${wrong ? 'border-destructive' : ''}`}
    >
      <h3 className="text-base font-semibold">
        {found.matches === true && 'Matches IBKR'}
        {wrong && `Differs from IBKR by ${money(found.difference)} USD`}
        {found.matches === null && 'This cannot be checked against IBKR yet'}
      </h3>
      {wrong && (
        <>
          <p>
            The app makes the account {money(found.appValue)}; IBKR says {money(found.value)}. The
            app's figure is made of:
          </p>
          <ul>
            {PARTS.map(([key, label]) => (
              <li key={key} className="tabular-nums">
                {label}:{' '}
                {found.components[key] === null ? 'not available' : money(found.components[key])}
              </li>
            ))}
          </ul>
          <p>
            Borrow fees on trades: {money(found.borrow.fees)}; charged by IBKR so far:{' '}
            {money(found.borrow.charged)}. Nothing is adjusted to make the figures agree.
          </p>
          <Explain broker={found.broker} account={found.account} />
        </>
      )}
      {found.problems.length > 0 && (
        <ul className="list-disc pl-5">
          {found.problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      )}
    </Card>
  );
}
