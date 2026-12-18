/** The return of a chosen period: month, quarter, year or custom days (CAP-P1-001). */
import { useState } from 'react';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Select } from '@/components/ui/select';
import { percent } from '@/format';
import { useLoad } from '@/useLoad';

export type Kind = 'month' | 'quarter' | 'year' | 'custom';
// around the account's last value, which may be days before today
const KINDS: Record<Kind, string> = {
  month: 'Month of the last value',
  quarter: 'Quarter of the last value',
  year: 'Year of the last value',
  custom: 'Days of my choice',
};

type Found = {
  from: string;
  to: string;
  firstDay: string | null;
  lastDay: string | null;
  /** measured from this day's close; null: from the first deposit */
  baseDay: string | null;
  return: string | null;
  approximate: boolean;
  why: string | null;
};

const pad = (n: number) => String(n).padStart(2, '0');
const lastDayOf = (year: number, month: number) => new Date(Date.UTC(year, month, 0)).getUTCDate();

/** The calendar month, quarter or year holding `day` (YYYY-MM-DD). */
export function periodOf(kind: Exclude<Kind, 'custom'>, day: string) {
  const year = Number(day.slice(0, 4));
  const month = Number(day.slice(5, 7));
  const [first, last] =
    kind === 'month'
      ? [month, month]
      : kind === 'quarter'
        ? [month - ((month - 1) % 3), month - ((month - 1) % 3) + 2]
        : [1, 12];
  return {
    from: `${year}-${pad(first)}-01`,
    to: `${year}-${pad(last)}-${pad(lastDayOf(year, last))}`,
  };
}

export function PeriodReturn({
  broker,
  account,
  today,
}: {
  broker: string;
  account: string;
  /** the day the month, quarter and year are taken around: the last day with a value */
  today: string;
}) {
  const [kind, setKind] = useState<Kind>('month');
  const [custom, setCustom] = useState({ from: '', to: '' });
  const bounds = kind === 'custom' ? custom : periodOf(kind, today);
  const ready = Boolean(bounds.from && bounds.to && bounds.from <= bounds.to);
  const query = new URLSearchParams({ broker, account, from: bounds.from, to: bounds.to });

  return (
    <Card data-testid="period-return" className="space-y-2 p-4 text-sm">
      <h3 className="text-base font-semibold">Return of a period</h3>
      <label className="block">
        Period
        <Select value={kind} onChange={(event) => setKind(event.target.value as Kind)}>
          {Object.entries(KINDS).map(([value, name]) => (
            <option key={value} value={value}>
              {name}
            </option>
          ))}
        </Select>
      </label>
      {kind !== 'custom' && (
        <p data-testid="period-return-bounds" className="text-muted-foreground">
          {`${bounds.from} to ${bounds.to}`}
        </p>
      )}
      {kind === 'custom' && (
        <div className="grid grid-cols-2 gap-2">
          <label className="block">
            From
            <Input
              type="date"
              value={custom.from}
              onChange={(event) => setCustom((now) => ({ ...now, from: event.target.value }))}
            />
          </label>
          <label className="block">
            To
            <Input
              type="date"
              value={custom.to}
              onChange={(event) => setCustom((now) => ({ ...now, to: event.target.value }))}
            />
          </label>
        </div>
      )}
      {kind === 'custom' && custom.from && custom.to && !ready && (
        <p role="alert" className="text-destructive">
          The first day comes after the last.
        </p>
      )}
      {ready && <Figure path={`/api/account/returns?${query}`} />}
    </Card>
  );
}

/** Loaded only once the period is complete. */
function Figure({ path }: { path: string }) {
  const { data, error } = useLoad<Found>(path);
  return (
    <>
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      {data && data.return !== null && (
        <>
          <p data-testid="period-return-value" className="text-lg font-semibold">
            {percent(data.return)}
            {data.approximate && ' (approximate)'}
          </p>
          <p data-testid="period-return-days" className="text-muted-foreground">
            {data.baseDay
              ? `From the close of ${data.baseDay} to ${data.lastDay}.`
              : `From the first deposit to ${data.lastDay}.`}
          </p>
        </>
      )}
      {data && data.return === null && <p data-testid="period-return-why">{data.why}</p>}
    </>
  );
}
