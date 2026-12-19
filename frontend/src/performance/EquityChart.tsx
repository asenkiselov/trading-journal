/** Each account's value day by day, money in and out, and drawdown from the highest point
 * (PERF-P0-010, D9b-4). The server works out every figure; here points are only placed. */
import { percent } from '@/format';
import { money } from '@/money';
import { useLoad } from '@/useLoad';
import { Provisional } from './Provisional';
import type { Equity, EquityAccount, EquityPoint } from './types';

const WIDTH = 600;
const VALUE_TOP = 8;
const VALUE_BOTTOM = 150;
const DRAWDOWN_TOP = 166;
const DRAWDOWN_BOTTOM = 214;

const signed = (value: string) => (value.startsWith('-') ? money(value) : `+${money(value)}`);
const nameOf = (a: EquityAccount) => `${a.broker} ${a.account}`;

function placed(points: EquityPoint[]) {
  const values = points.map((p) => Number(p.value));
  const low = Math.min(...values);
  const high = Math.max(...values);
  const span = high - low || 1;
  const deepest = Math.max(...points.map((p) => -Number(p.drawdown)), 0) || 1;
  const x = (index: number) =>
    points.length === 1 ? WIDTH / 2 : 10 + (index * (WIDTH - 20)) / (points.length - 1);
  return points.map((p, index) => ({
    point: p,
    x: x(index),
    y: VALUE_BOTTOM - ((Number(p.value) - low) / span) * (VALUE_BOTTOM - VALUE_TOP),
    down: DRAWDOWN_TOP + (-Number(p.drawdown) / deepest) * (DRAWDOWN_BOTTOM - DRAWDOWN_TOP),
  }));
}

function Chart({ account }: { account: EquityAccount }) {
  const spots = placed(account.points);
  const first = account.points[0];
  const last = account.points[account.points.length - 1];
  const line = spots.map((s) => `${s.x},${s.y}`).join(' ');
  const area = [
    `${spots[0].x},${DRAWDOWN_TOP}`,
    ...spots.map((s) => `${s.x},${s.down}`),
    `${spots[spots.length - 1].x},${DRAWDOWN_TOP}`,
  ].join(' ');
  return (
    <svg
      data-testid="equity-chart"
      role="img"
      aria-label={
        `Equity of ${nameOf(account)}: ${money(first.value)} on ${first.date} to ` +
        `${money(last.value)} on ${last.date}; drawdown below.`
      }
      viewBox={`0 0 ${WIDTH} ${DRAWDOWN_BOTTOM + 6}`}
      className="h-auto w-full"
    >
      <line
        x1="0"
        x2={WIDTH}
        y1={DRAWDOWN_TOP}
        y2={DRAWDOWN_TOP}
        className="stroke-border"
        strokeWidth="1"
      />
      <polygon points={area} className="fill-loss-soft stroke-loss" strokeWidth="1" />
      <polyline points={line} fill="none" className="stroke-foreground" strokeWidth="2" />
      {spots
        .filter((s) => Number(s.point.flow) !== 0)
        .map((s) => (
          <circle
            key={s.point.date}
            data-flow={s.point.flow}
            cx={s.x}
            cy={s.y}
            r="5"
            className={Number(s.point.flow) > 0 ? 'fill-gain' : 'fill-loss'}
          >
            <title>
              {`${Number(s.point.flow) > 0 ? 'Money in' : 'Money out'} ${signed(s.point.flow)} on ${s.point.date}`}
            </title>
          </circle>
        ))}
    </svg>
  );
}

const RETURN_TOP = 8;
const RETURN_BOTTOM = 150;

/** The account's return beside the S&P 500's, both from the curve's first day (D10c-1). */
function AgainstSp({ account }: { account: EquityAccount }) {
  const label = account.benchmark.label;
  const priced = account.points.filter((p) => p.spReturn !== null);
  if (priced.length === 0)
    return (
      <p data-testid="equity-sp-no-data" className="text-muted-foreground text-sm">
        No {label} prices yet, so there is nothing to compare the return with. Your agent sends them
        with the other daily prices.
      </p>
    );
  const points = account.points;
  const all = points.flatMap((p) => [
    Number(p.return),
    ...(p.spReturn === null ? [] : [Number(p.spReturn)]),
  ]);
  const low = Math.min(...all, 0);
  const high = Math.max(...all, 0);
  const span = high - low || 1;
  const x = (index: number) =>
    points.length === 1 ? WIDTH / 2 : 10 + (index * (WIDTH - 20)) / (points.length - 1);
  const y = (value: string) =>
    RETURN_BOTTOM - ((Number(value) - low) / span) * (RETURN_BOTTOM - RETURN_TOP);
  const mine = points.map((p, i) => `${x(i)},${y(p.return)}`).join(' ');
  const theirs = points
    .map((p, i) => (p.spReturn === null ? null : `${x(i)},${y(p.spReturn)}`))
    .filter(Boolean)
    .join(' ');
  const first = points[0];
  const last = points[points.length - 1];
  const lastSp = priced[priced.length - 1];
  const missing = account.benchmark.missingDays;
  return (
    <div className="space-y-1">
      <h4 className="text-sm font-medium">Return against {label}</h4>
      <svg
        data-testid="equity-vs-sp"
        role="img"
        aria-label={
          `Return of ${nameOf(account)} since ${first.date}: ${percent(last.return)} on ` +
          `${last.date}, against ${percent(lastSp.spReturn)} for ${label}.`
        }
        viewBox={`0 0 ${WIDTH} ${RETURN_BOTTOM + 6}`}
        className="h-auto w-full"
      >
        <line x1="0" x2={WIDTH} y1={y('0')} y2={y('0')} className="stroke-border" strokeWidth="1" />
        <polyline
          data-testid="equity-line-sp"
          points={theirs}
          fill="none"
          className="stroke-muted-foreground"
          strokeWidth="2"
          strokeDasharray="6 4"
        />
        <polyline
          data-testid="equity-line-account"
          points={mine}
          fill="none"
          className="stroke-foreground"
          strokeWidth="2"
        />
      </svg>
      <p data-testid="equity-sp-legend" className="text-muted-foreground text-xs">
        Solid line: this account. Dashed line: {label}. Both from {first.date}.
      </p>
      <p className="text-muted-foreground text-xs">
        {label} is the price return of the fund, without dividends; bars may be adjusted for splits
        by the broker.
      </p>
      {missing > 0 && (
        <p data-testid="equity-sp-missing" className="text-warn text-xs">
          {missing} trading {missing === 1 ? 'day has' : 'days have'} no {label} price yet; the day
          before is carried over.
        </p>
      )}
    </div>
  );
}

function Points({ account }: { account: EquityAccount }) {
  return (
    <div
      className="bg-card max-h-64 overflow-auto rounded-md border"
      tabIndex={0}
      role="region"
      aria-label={`Daily values of ${nameOf(account)}`}
    >
      <table className="w-full text-sm tabular-nums [&_td:not(:first-child)]:text-right [&_th:not(:first-child)]:text-right">
        <caption className="sr-only">Daily values of {nameOf(account)}</caption>
        <thead>
          <tr className="text-muted-foreground border-b text-left">
            {[
              'Date',
              'Value',
              'Money in or out',
              'Return',
              account.benchmark.label,
              'Drawdown',
            ].map((name) => (
              <th key={name} scope="col" className="px-2 py-1 font-medium whitespace-nowrap">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[...account.points].reverse().map((p) => (
            <tr key={p.date} className="border-b last:border-0">
              <td className="px-2 py-1 whitespace-nowrap">
                {p.date}
                {p.approximate && <span className="text-muted-foreground"> (approximate)</span>}
              </td>
              <td className="px-2 py-1">{money(p.value)}</td>
              <td className="px-2 py-1">{Number(p.flow) === 0 ? '' : signed(p.flow)}</td>
              <td className="px-2 py-1">{percent(p.return)}</td>
              <td className="px-2 py-1">{percent(p.spReturn)}</td>
              <td className="px-2 py-1">{percent(p.drawdown)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AccountCurve({ account }: { account: EquityAccount }) {
  const deepest = account.deepest;
  return (
    <section aria-label={`Equity of ${nameOf(account)}`} className="space-y-2">
      <h3 className="text-base font-semibold">{nameOf(account)}</h3>
      {account.points.length === 0 && account.brokenOn && (
        <p data-testid="equity-broken" className="text-warn text-sm">
          From {account.brokenOn}, the first day, the account's figures do not fit together, so
          there is no curve. Check the money put in and taken out around that day.
        </p>
      )}
      {account.points.length === 0 ? (
        !account.brokenOn && (
          <p data-testid="equity-no-values" className="text-muted-foreground text-sm">
            No daily values from the broker yet for {nameOf(account)}.
          </p>
        )
      ) : (
        <>
          <Chart account={account} />
          {account.approximate && (
            <p data-testid="equity-approximate" className="text-warn text-sm">
              Some figures are approximate: money moved on a day without a value from the broker, or
              was typed and the broker has not confirmed it yet.
            </p>
          )}
          <p data-testid="equity-deepest" className="text-sm">
            {deepest
              ? `Deepest drawdown: ${percent(deepest.drawdown)} from ${deepest.peak} to ${deepest.low}.`
              : 'No drawdown so far.'}
          </p>
          {account.brokenOn && (
            <p data-testid="equity-broken" className="text-warn text-sm">
              From {account.brokenOn} the account's figures stop fitting together, so the curve ends
              there. Check the money put in and taken out around that day.
            </p>
          )}
          <p className="text-muted-foreground text-xs">
            Drawdown is measured on the return, so money put in is never a gain and money taken out
            never a loss. Dots mark money in (green) and out (red).
          </p>
          <AgainstSp account={account} />
          <Points account={account} />
        </>
      )}
    </section>
  );
}

export function EquityView() {
  const { data, error } = useLoad<Equity>('/api/statistics/equity');
  return (
    <div className="space-y-6">
      {error && (
        <p data-testid="statistics-error" role="alert" className="text-loss">
          {error}
        </p>
      )}
      <Provisional state={data?.provisional} />
      {data && data.accounts.length === 0 && (
        <p data-testid="equity-empty" className="text-muted-foreground">
          No account has values from the broker yet.
        </p>
      )}
      {data?.accounts.map((account) => (
        <AccountCurve key={nameOf(account)} account={account} />
      ))}
    </div>
  );
}
