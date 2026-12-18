/** The Statistics tables as CSV (PERF-P1-003, D10dc-1): the figures the screen shows, made from the
 * same rows, with nothing worked out here. Numbers are written plain (no thousands commas, a percent
 * as its figure) so a spreadsheet reads them as numbers; a missing figure is an empty cell. */
import { DIRECTIONS, percent } from '@/format';
import type { ExitFigure, ExitTrade, GroupRow, MonthRow, WeekRow } from './types';

export type Cell = string | number | null;

const NUMBER = /^-?\d+(\.\d+)?$/;
// a spreadsheet may run a cell starting with one of these as a formula, after spaces too, and
// some read the full-width signs the same way
const FORMULA = /^[\s\u3000]*[=+\-@\uFF1D\uFF0B\uFF0D\uFF20]|^[\t\r]/;

function cell(value: Cell) {
  if (value === null) return '';
  let text = String(value);
  if (FORMULA.test(text) && !NUMBER.test(text)) text = `'${text}`;
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** UTF-8 text with a byte order mark (so a spreadsheet reads it as UTF-8), CRLF lines. */
export function toCsv(head: string[], rows: Cell[][]) {
  return '﻿' + [head, ...rows].map((row) => row.map(cell).join(',') + '\r\n').join('');
}

/** A ratio's percent figure, the same digits the screen shows before its "%". */
export const percentNumber = (ratio: string | null) =>
  ratio === null ? null : percent(ratio).slice(0, -1);

const TRADES = ['Trades', 'Wins', 'Losses', 'Break-even', 'Net P&L', 'Win rate (%)'];
const R = ['Average R', 'R counted', 'Trades for R'];
const BALANCES = ['Start', 'Deposits', 'Withdrawals', 'Trade net', 'Other', 'End'];

const trades = (row: WeekRow | MonthRow): Cell[] => [
  row.trades,
  row.wins,
  row.losses,
  row.breakEven,
  row.net,
  percentNumber(row.winRate),
];

const r = (row: MonthRow | GroupRow): Cell[] => [
  row.averageR.average,
  row.averageR.counted,
  row.averageR.of,
];

export const weekCsv = (rows: WeekRow[]) =>
  toCsv(
    ['Week of', ...TRADES],
    rows.map((row) => [row.week, ...trades(row)]),
  );

export function monthCsv(rows: MonthRow[], balances: boolean) {
  const balance = (row: MonthRow): Cell[] => {
    const b = row.balance;
    if (!b) return BALANCES.map(() => null);
    // an amount taken out, without the minus the server keeps, as on the screen
    return [b.start, b.deposits, b.withdrawals.replace(/^-/, ''), b.tradeNet, b.other, b.end];
  };
  return toCsv(
    ['Month', ...TRADES, ...R, ...(balances ? BALANCES : [])],
    rows.map((row) => [row.month, ...trades(row), ...r(row), ...(balances ? balance(row) : [])]),
  );
}

export const groupCsv = (rows: GroupRow[], name: (row: GroupRow) => string) =>
  toCsv(
    ['Group', 'Trades', 'Wins', 'Losses', 'Win rate (%)', 'Net P&L', 'Expectancy', ...R,
      'Small sample'], // prettier-ignore
    rows.map((row) => [
      name(row),
      row.trades,
      row.wins,
      row.losses,
      percentNumber(row.winRate),
      row.net,
      row.expectancy,
      ...r(row),
      row.small ? 'yes' : 'no',
    ]),
  );

const figure = (f: ExitFigure): Cell[] =>
  f.state === 'ok' ? [f.price, percentNumber(f.percent), f.r] : [null, null, null];

const STATES = { no_data: 'no data', not_yet: 'not yet' } as const;

export const exitCsv = (rows: ExitTrade[]) =>
  toCsv(
    // the entry date too, which the screen leaves out, so a trade can be found again
    ['Symbol', 'Direction', 'Entry', 'Exit', 'Best price', 'Best (%)', 'Best R', 'Worst price',
      'Worst (%)', 'Worst R', 'After 10 days to', 'After price', 'After (%)', 'After R',
      'Note'], // prettier-ignore
    rows.map((row) => {
      const notes = (
        [
          ['Best', row.best],
          ['Worst', row.worst],
          ['After 10 days', row.after],
        ] as const
      ).flatMap(([name, f]) => (f.state === 'ok' ? [] : [`${name}: ${STATES[f.state]}`]));
      if (row.splitCheck) notes.push('Check: split?');
      return [
        row.symbol,
        DIRECTIONS[row.direction],
        row.entryDate,
        row.exitDate,
        ...figure(row.best),
        ...figure(row.worst),
        row.afterDate,
        ...figure(row.after),
        notes.join('; ') || null,
      ];
    }),
  );

/** Today on this computer, for a file name. */
function today() {
  const now = new Date();
  const two = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

/** Saves the text as name-YYYY-MM-DD.csv. */
export function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `${name}-${today()}.csv`;
  // in the page while clicked, and the address kept a moment: some browsers fail otherwise
  document.body.append(link);
  link.click();
  link.remove();
  const revoke = URL.revokeObjectURL.bind(URL);
  setTimeout(() => revoke(url), 1000);
}
