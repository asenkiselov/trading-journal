/** Weeks or months as the server sends them (PERF-P0-005, 006); nothing is worked out here. */
import { Amount } from '@/Amount';
import { percent } from '@/format';
import { money } from '@/money';
import type { MonthRow, WeekRow } from './types';

const NA = 'n/a';
const plain = (value: string | null) => (value === null ? NA : money(value));
const rate = (value: string | null) => (value === null ? NA : percent(value));

const TRADE_HEADS = ['Trades', 'Wins', 'Losses', 'Break-even', 'Net P&L', 'Win rate'];
const BALANCE_HEADS = ['Start', 'Deposits', 'Withdrawals', 'Trade net', 'Other', 'End'];

function Head({ names }: { names: string[] }) {
  return (
    <thead>
      <tr className="text-muted-foreground border-b text-left">
        {names.map((name) => (
          <th key={name} scope="col" className="px-2 py-1 font-medium whitespace-nowrap">
            {name}
          </th>
        ))}
      </tr>
    </thead>
  );
}

function TradeCells({ row }: { row: WeekRow | MonthRow }) {
  return (
    <>
      <td className="px-2 py-1">{row.trades}</td>
      <td className="px-2 py-1">{row.wins}</td>
      <td className="px-2 py-1">{row.losses}</td>
      <td className="px-2 py-1">{row.breakEven}</td>
      <td className="px-2 py-1">
        <Amount value={row.net} />
      </td>
      <td className="px-2 py-1">{rate(row.winRate)}</td>
    </>
  );
}

const Box = ({ label, children }: { label: string; children: React.ReactNode }) => (
  // a wide table scrolls inside its box, so the page itself never does
  <div
    className="bg-card overflow-x-auto rounded-md border"
    role="region"
    aria-label={label}
    tabIndex={0}
  >
    <table className="w-full text-sm tabular-nums [&_td:not(:first-child)]:text-right [&_th:not(:first-child)]:text-right">
      {children}
    </table>
  </div>
);

export function WeekTable({ rows }: { rows: WeekRow[] }) {
  return (
    <Box label="Weeks">
      <caption className="sr-only">Trades closed each week, newest first</caption>
      <Head names={['Week of', ...TRADE_HEADS]} />
      <tbody>
        {rows.map((row) => (
          <tr key={row.week} data-testid="period-row" className="border-b last:border-0">
            <td className="px-2 py-1 whitespace-nowrap">{row.week}</td>
            <TradeCells row={row} />
          </tr>
        ))}
      </tbody>
    </Box>
  );
}

export function MonthTable({ rows, balances }: { rows: MonthRow[]; balances: boolean }) {
  return (
    <Box label="Months">
      <caption className="sr-only">Trades closed each month, newest first, with balances</caption>
      <Head names={['Month', ...TRADE_HEADS, 'Average R', ...(balances ? BALANCE_HEADS : [])]} />
      <tbody>
        {rows.map((row) => (
          <tr key={row.month} data-testid="period-row" className="border-b last:border-0">
            <td className="px-2 py-1 whitespace-nowrap">{row.month}</td>
            <TradeCells row={row} />
            <td className="px-2 py-1 whitespace-nowrap">
              {`${row.averageR.average ?? NA} (${row.averageR.counted} of ${row.averageR.of})`}
            </td>
            {balances && row.balance && (
              <>
                <td className="px-2 py-1">{plain(row.balance.start)}</td>
                <td className="px-2 py-1">{money(row.balance.deposits)}</td>
                {/* an amount taken out, shown without the minus the server keeps */}
                <td className="px-2 py-1">{money(row.balance.withdrawals.replace(/^-/, ''))}</td>
                <td className="px-2 py-1">
                  <Amount value={row.balance.tradeNet} />
                </td>
                <td className="px-2 py-1">
                  {row.balance.other === null ? NA : <Amount value={row.balance.other} />}
                </td>
                <td className="px-2 py-1">{plain(row.balance.end)}</td>
              </>
            )}
          </tr>
        ))}
      </tbody>
    </Box>
  );
}
