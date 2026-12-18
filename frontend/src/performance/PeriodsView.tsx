/** Weekly and monthly views: setup, direction and account filters; every period, newest first. */
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { CsvButton } from './CsvButton';
import { monthCsv, weekCsv } from './csv';
import { Label } from '@/components/ui/label';
import { Select } from '@/components/ui/select';
import { money } from '@/money';
import type { Setup } from '@/types';
import { useLoad } from '@/useLoad';
import { MonthTable, WeekTable } from './PeriodTable';
import { Provisional } from './Provisional';
import type { AccountName, Monthly, Weekly } from './types';

type Filter = { setupId: string; direction: string; account: string };
const NO_FILTER: Filter = { setupId: '', direction: '', account: '' };

function address(kind: 'weekly' | 'monthly', filter: Filter, accounts: AccountName[]) {
  const params = new URLSearchParams();
  if (filter.setupId) params.set('setupId', filter.setupId);
  if (filter.direction) params.set('direction', filter.direction);
  const picked = filter.account === '' ? undefined : accounts[Number(filter.account)];
  if (picked) {
    params.set('broker', picked.broker);
    params.set('account', picked.account);
  }
  const text = params.toString();
  return `/api/statistics/${kind}${text ? `?${text}` : ''}`;
}

const nameOf = (a: AccountName) => `${a.broker} ${a.account}`;

export function PeriodsView({ kind }: { kind: 'weekly' | 'monthly' }) {
  const [filter, setFilter] = useState<Filter>(NO_FILTER);
  // the accounts there are, kept from the first answer so a pick stays put
  const [accounts, setAccounts] = useState<AccountName[]>([]);
  const { data, error } = useLoad<Weekly | Monthly>(address(kind, filter, accounts));
  const setups = useLoad<{ items: Setup[] }>('/api/setups').data?.items ?? [];
  if (data && accounts.length === 0 && data.accounts.length > 0) setAccounts(data.accounts);
  const change = (name: keyof Filter) => (value: string) => setFilter({ ...filter, [name]: value });

  return (
    <div className="space-y-4">
      <form
        className="grid grid-cols-2 gap-3 md:grid-cols-4"
        aria-label="Filters"
        onSubmit={(event) => event.preventDefault()}
      >
        <div>
          <Label htmlFor="period-setup">Setup</Label>
          <Select
            id="period-setup"
            data-testid="statistics-filter-setup"
            value={filter.setupId}
            onChange={(event) => change('setupId')(event.target.value)}
          >
            <option value="">All setups</option>
            {setups.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="period-direction">Direction</Label>
          <Select
            id="period-direction"
            data-testid="statistics-filter-direction"
            value={filter.direction}
            onChange={(event) => change('direction')(event.target.value)}
          >
            <option value="">Long and short</option>
            <option value="long">Long</option>
            <option value="short">Short</option>
          </Select>
        </div>
        {accounts.length > 1 && (
          <div>
            <Label htmlFor="period-account">Account</Label>
            <Select
              id="period-account"
              data-testid="statistics-account-pick"
              value={filter.account}
              onChange={(event) => change('account')(event.target.value)}
            >
              <option value="">All accounts</option>
              {accounts.map((a, index) => (
                <option key={nameOf(a)} value={String(index)}>
                  {nameOf(a)}
                </option>
              ))}
            </Select>
          </div>
        )}
        <div className="flex items-end">
          <Button
            variant="secondary"
            type="button"
            data-testid="statistics-filter-clear"
            onClick={() => setFilter(NO_FILTER)}
          >
            Clear filters
          </Button>
        </div>
      </form>
      {error && (
        <p data-testid="statistics-error" role="alert" className="text-loss">
          {error}
        </p>
      )}
      <Provisional state={data?.provisional} />
      {data && 'weeks' in data && <Weeks data={data} />}
      {data && 'months' in data && <Months data={data} several={accounts.length > 1} />}
    </div>
  );
}

function Empty() {
  return (
    <p data-testid="statistics-empty" className="text-muted-foreground">
      No closed trades yet.
    </p>
  );
}

/** The latest periods first; every one the server sent on request. */
function useLatest<T>(rows: T[], count: number, what: string) {
  const [all, setAll] = useState(false);
  const shown = all ? rows : rows.slice(0, count);
  const more =
    rows.length > count && !all ? (
      <Button type="button" data-testid="period-show-all" onClick={() => setAll(true)}>
        Show all {rows.length} {what}
      </Button>
    ) : null;
  return [shown, more] as const;
}

function Weeks({ data }: { data: Weekly }) {
  const [rows, more] = useLatest(data.weeks, 26, 'weeks');
  if (data.weeks.length === 0) return <Empty />;
  return (
    <>
      <p className="text-muted-foreground text-xs">
        Weeks run Monday to Sunday; a trade counts in the week it closed.
      </p>
      <WeekTable rows={rows} />
      <div className="flex flex-wrap gap-2">
        {more}
        <CsvButton
          testId="statistics-weekly-csv"
          name="weekly"
          what="the weeks"
          make={() => weekCsv(data.weeks)}
        />
      </div>
    </>
  );
}

function Months({ data, several }: { data: Monthly; several: boolean }) {
  const [rows, more] = useLatest(data.months, 24, 'months');
  if (data.months.length === 0) return <Empty />;
  const held = data.balancesFor;
  return (
    <>
      <p data-testid="period-balances-note" className="text-muted-foreground text-xs">
        {held
          ? `Balances are ${nameOf(held)}'s and do not follow the filters. Trade net is all of the ` +
            "account's trades closed between the start and end values; Other is everything else that moved the " +
            'balance: open trades, interest, dividends and fees. Start + trade net + deposits − ' +
            'withdrawals + other = end.'
          : several
            ? 'Pick an account to see its balances.'
            : 'No account has values from the broker yet, so there are no balances.'}
      </p>
      <MonthTable rows={rows} balances={Boolean(held)} />
      <div className="flex flex-wrap gap-2">
        {more}
        <CsvButton
          testId="statistics-monthly-csv"
          name="monthly"
          what="the months"
          make={() => monthCsv(data.months, Boolean(held))}
        />
      </div>
      {data.months.map(
        (row) =>
          row.balance?.notYetValued && (
            <p key={row.month} data-testid="period-not-yet-valued" className="text-warn text-sm">
              {`${row.month}: ${money(row.balance.notYetValued)} moved after the broker's latest ` +
                `value, on ${row.balance.endDate}; it counts once the broker reports again.`}
            </p>
          ),
      )}
    </>
  );
}
